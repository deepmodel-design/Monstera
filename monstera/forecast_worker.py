"""Private forecast-only offline worker and viewer, separate from paper fixtures.

Deterministic fictional forecasts/observations test the transport and matching
arithmetic; they are not trained models or actual market evidence.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D, InvalidOperation
from pathlib import Path
from http.server import ThreadingHTTPServer
from urllib.request import Request
from html import escape
import json, secrets, sqlite3, webbrowser
from .contracts import Horizon, Evidence, digest, canonical
from .forecast import Forecast, ForecastJournal, Scenario, fixture_rights
from .journal import Journal
from .runner import lease
from .dashboard import write_json, read_json
from .private_worker import (JSONHandler, SnapshotHandler, SnapshotClient, ViewerServer,
    ViewerHandler, checked_token, env_token, MAX_BODY, STALE_SECONDS, age, now)

PROFILES=("bheema","arjuna","bhisma","yudhishtir","vidura")
ACTIVE=PROFILES[:-1]
MODE="FICTIONAL_FORECAST"
NOTICE="Fictional arithmetic test only. No market data, execution validation or strategy promotion."
HORIZONS=tuple(h.value for h in Horizon)
START=datetime(2026,1,5,9,tzinfo=timezone.utc)
DURATIONS=(timedelta(minutes=30),timedelta(days=5),timedelta(days=30),timedelta(days=365))
PROBS=((D(".2"),D(".4"),D(".4")),(D(".3"),D(".4"),D(".3")),
       (D(".4"),D(".4"),D(".2")),(D(".3"),D(".6"),D(".1")),(D(".25"),D(".5"),D(".25")))
RESULTS=(D(".01"),D("-.02"),D(".03"),D("0"))

def evidence(at,tag):
    return Evidence("Fictional test data","fixture:forecast-worker/"+tag,at,at,at,
        digest((tag,at)),fixture_rights().id,True)

def plan(profile):
    """Independent fixed fixture profile coefficients, passive comparator is fictional."""
    idx=PROFILES.index(profile)
    for n,h in enumerate(Horizon):
        target="FIXTURE_"+h.value.upper()
        yield Forecast(profile,target,h,START,START+DURATIONS[n],"fixture-v2",
            tuple(Scenario(p,r) for p,r in zip(PROBS[idx],(D("-.04"),D("0"),D(".04")))))

def _state(root,profile):
    j=ForecastJournal.__new__(ForecastJournal)
    j.profile=profile
    path=root/profile/"forecast.sqlite3"
    if not path.is_file():return {},{}
    # Read-only transaction gives a consistent individual journal view without writes.
    db=Journal.__new__(Journal)
    db.db=sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)
    try:
        db.db.execute("BEGIN")
        _,f,o=j._load(db)
        return f,o
    finally:db.close()

def _cohort(f):
    return (f["target"],f["horizon"],f["issued"],f["maturity"])

def _metrics(f,o):
    y=D(o["realized_return"])
    expected=sum(D(s["probability"])*D(s["expected_return"]) for s in f["scenarios"])
    up=sum(D(s["probability"]) for s in f["scenarios"] if D(s["expected_return"])>0)
    return (abs(y-expected),(up-D(y>0))**2)

def comparison(root):
    """Only equal, matured cohorts with identical outcome observations count.

    No peer receives another's forecast. The independent evaluator reads sealed
    journals and emits aggregate metrics, not prices, models or raw observations.
    """
    profile_maps={};counts={}
    for p in PROFILES:
        forecasts,outcomes=_state(root,p)
        lookup={}
        for k,f in forecasts.items():
            key=_cohort(f)
            if key in lookup:raise ValueError("ambiguous model versions in same cohort")
            lookup[key]=(f,outcomes.get(k))
        profile_maps[p]=lookup
        counts[p]=(len(forecasts),len(outcomes))
    union=set().union(*(m.keys() for m in profile_maps.values()))
    matched=[]
    for key in sorted(union):
        group=[profile_maps[p].get(key) for p in PROFILES]
        # Incomplete or pending case remains visible via counts, never scored.
        if any(x is None or x[1] is None for x in group):continue
        refs={(x[1]["observed_at"],x[1]["evidence_hash"],D(x[1]["realized_return"])) for x in group}
        if len(refs)!=1:raise ValueError("outcome reference mismatch across profiles")
        matched.append((key,[_metrics(*x) for x in group]))
    summaries=[]
    for h in HORIZONS:
        subset=[metrics for key,metrics in matched if key[1]==h]
        universe=sum(key[1]==h for key in union)
        rows=[]
        for i,p in enumerate(PROFILES):
            v=[x[i] for x in subset]
            ma=sum((x[0] for x in v),D(0))/len(v) if v else None
            br=sum((x[1] for x in v),D(0))/len(v) if v else None
            rows.append({"profile":p,"mae":ma,"brier":br})
        summaries.append({"horizon":h,"matched":len(subset),"unmatched":universe-len(subset),"profiles":rows})
    return {"counts":[{"profile":p,"frozen":counts[p][0],"matured":counts[p][1],
        "pending":counts[p][0]-counts[p][1]} for p in PROFILES],"horizons":summaries}

def validate_snapshot(data):
    if not isinstance(data,dict) or set(data)!={"schema","mode","actual_data","readiness","promotion_allowed","generated_at","phase","counts","horizons","notice"}:
        raise ValueError("invalid forecast-only projection schema")
    if (type(data["schema"]) is not int or data["schema"]!=1 or data["mode"]!=MODE or data["actual_data"] is not False
        or data["readiness"]!="NOT_READY" or data["promotion_allowed"] is not False or data["notice"]!=NOTICE
        or data["phase"] not in ("not_started","frozen","matured")):raise ValueError("invalid forecast boundary")
    t=datetime.fromisoformat(data["generated_at"])
    if t.utcoffset() is None or t>now()+timedelta(seconds=5):raise ValueError("invalid snapshot timestamp")
    def count(n):return type(n) is int and 0<=n<=100_000
    if [r["profile"] for r in data["counts"]]!=list(PROFILES):raise ValueError("profile mismatch")
    for r in data["counts"]:
        if set(r)!={"profile","frozen","matured","pending"} or not all(count(r[k]) for k in ("frozen","matured","pending")) or r["frozen"]!=r["matured"]+r["pending"]:
            raise ValueError("invalid forecast counts")
    if [r["horizon"] for r in data["horizons"]]!=list(HORIZONS):raise ValueError("horizon mismatch")
    for r in data["horizons"]:
        if set(r)!={"horizon","matched","unmatched","profiles"} or not count(r["matched"]) or not count(r["unmatched"]) or [v["profile"] for v in r["profiles"]]!=list(PROFILES):
            raise ValueError("invalid cohort")
        for v in r["profiles"]:
            if set(v)!={"profile","mae","brier"}:raise ValueError("foreign score field")
            for k in ("mae","brier"):
                x=v[k]
                if r["matched"]==0:
                    if x is not None:raise ValueError("score without matured match")
                else:
                    try:
                        if not isinstance(x,str) or len(x)>80 or not D(x).is_finite() or D(x)<0 or (k=="brier" and D(x)>1):
                            raise ValueError("invalid score")
                    except InvalidOperation as exc:raise ValueError("invalid score") from exc
    matched=sum(r["matched"] for r in data["horizons"])
    if any(matched>r["matured"] for r in data["counts"]):raise ValueError("score count exceeds matured records")
    if data["phase"]=="frozen" and any(r["matured"] for r in data["counts"]):raise ValueError("frozen phase has outcomes")
    if data["phase"]=="matured" and (any(r["pending"] for r in data["counts"]) or any(r["unmatched"] for r in data["horizons"])):
        raise ValueError("matured phase not fully matched")
    return data

class Worker:
    def __init__(self,root):
        self.root=Path(root).resolve()
        self.path=self.root/"forecast-projection.json"
    def _publish(self,phase):
        scores=comparison(self.root)
        data=json.loads(canonical({"schema":1,"mode":MODE,"actual_data":False,"readiness":"NOT_READY",
            "promotion_allowed":False,"generated_at":now().isoformat(),"phase":phase,"notice":NOTICE,**scores}))
        validate_snapshot(data)
        write_json(self.path,data)
        return data
    def run(self,phase):
        if phase not in ("freeze","mature"):raise ValueError("bounded fixture phase required")
        self.root.mkdir(parents=True,exist_ok=True)
        # Do not use archived paper or arbitrary existing state as a forecast workspace.
        if any(p.name not in (*PROFILES,"forecast-projection.json","forecast-worker.lock") for p in self.root.iterdir()):
            raise PermissionError("separate forecast workspace required")
        for profile in PROFILES:
            folder=self.root/profile
            if folder.exists() and (not folder.is_dir() or any(p.name!="forecast.sqlite3" for p in folder.iterdir())):
                raise PermissionError("foreign journal in forecast workspace")
        with lease(self.root/"forecast-worker.lock"):
            for p in PROFILES:
                f,o=_state(self.root,p);expected={x.key:x for x in plan(p)}
                if not set(f)<=set(expected):raise ValueError("foreign forecast experiment")
                if phase=="mature" and set(f)!=set(expected):raise ValueError("freeze full planned cohort first")
                for k,record in f.items():
                    x=expected[k]
                    if record["scenarios"]!=json.loads(canonical(x.scenarios)) or record["evidence_hash"]!=evidence(START,"inputs-"+x.target).content_sha256:
                        raise ValueError("frozen fixture plan changed")
                if phase=="freeze" and o:raise ValueError("cannot reset matured fixture phase")
            for p in PROFILES:
                j=ForecastJournal(self.root,p,fixture_rights())
                f,o=_state(self.root,p)
                for n,x in enumerate(plan(p)):
                    if phase=="freeze" and x.key not in f:
                        j.freeze(x,evidence(START,"inputs-"+x.target),START)
                    elif phase=="mature" and x.key not in o:
                        j.observe(x.key,x.target,x.horizon,x.maturity,RESULTS[n],evidence(x.maturity,"outcome-"+x.target),x.maturity)
                    elif phase=="mature":
                        row=o[x.key]
                        if D(row["realized_return"])!=RESULTS[n] or row["evidence_hash"]!=evidence(x.maturity,"outcome-"+x.target).content_sha256:
                            raise ValueError("existing outcome conflicts with fixture reference")
            return self._publish("frozen" if phase=="freeze" else "matured")
    def snapshot(self,reference=None):
        # GET is read-only, including before first run.
        if not self.path.is_file():
            return {"schema":1,"mode":MODE,"actual_data":False,"readiness":"NOT_READY",
                "promotion_allowed":False,"availability":"not_started","phase":"not_started","notice":NOTICE}
        if self.path.stat().st_size>MAX_BODY:raise ValueError("oversized projection")
        data=validate_snapshot(read_json(self.path))
        data["age_seconds"]=round(age(data["generated_at"],reference),1)
        data["availability"]="stale" if data["age_seconds"]>STALE_SECONDS else "available"
        return data

class ForecastSnapshotServer(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,root,token,port=8776):
        self.worker=Worker(root)
        self.token=checked_token(token)
        super().__init__(("127.0.0.1",port),ForecastSnapshotHandler)
        self.expected_host=f"127.0.0.1:{self.server_port}"

class ForecastSnapshotHandler(JSONHandler):
    def do_GET(self):
        if self.headers.get("Host")!=self.server.expected_host:
            return self.send(403,{"error":"Loopback endpoint required."})
        if not secrets.compare_digest(self.headers.get("Authorization","").encode(),("Bearer "+self.server.token).encode()):
            return self.send(401,{"error":"Authentication required."})
        if self.path not in ("/v1/snapshot","/v1/health"):
            return self.send(404,{"error":"Unknown read-only endpoint."})
        try:
            data=self.server.worker.snapshot()
            if self.path=="/v1/health":
                data={k:data.get(k) for k in ("schema","mode","actual_data","readiness","promotion_allowed","phase","availability","age_seconds","generated_at")}
            return self.send(200,data)
        except (OSError,ValueError,KeyError,TypeError,ArithmeticError,sqlite3.Error):
            return self.send(503,{"error":"Verified forecast snapshot unavailable."})

class ForecastClient(SnapshotClient):
    def fetch(self):
        r=Request(self.origin+"/v1/snapshot",headers={"Authorization":"Bearer "+self.token})
        with self.opener.open(r,timeout=5) as response:raw=response.read(MAX_BODY+1)
        if len(raw)>MAX_BODY:raise ValueError("oversized projection")
        data=json.loads(raw);status=data.pop("availability",None)
        if status=="not_started":
            if data!={"schema":1,"mode":MODE,"actual_data":False,"readiness":"NOT_READY","promotion_allowed":False,"phase":"not_started","notice":NOTICE}:
                raise ValueError("invalid empty projection")
        else:
            seconds=data.pop("age_seconds",None)
            validate_snapshot(data)
            if status not in ("available","stale") or type(seconds) not in (int,float) or not 0<=seconds<10**10:
                raise ValueError("invalid freshness status")
            data["age_seconds"]=seconds
        data["availability"]=status
        return data

def render(data=None):
    def e(x):return escape(str(x if x is not None else "—"))
    if data is None:
        detail='<p role="alert">Offline / unavailable. No new results.</p>'
    else:
        detail=f'<p>Availability: <strong>{e(data["availability"])}</strong> · Phase: {e(data["phase"])}</p>'
        if data["availability"]=="stale":detail+='<p role="alert">Stale fixture snapshot; not current.</p>'
        detail+='<h2>Independent profile counts</h2><table><tr><th>Profile</th><th>Frozen</th><th>Matured</th><th>Pending</th></tr>'
        for r in data.get("counts",[]):
            detail+="<tr>"+"".join("<td>"+e(r[k])+"</td>" for k in ("profile","frozen","matured","pending"))+"</tr>"
        detail+="</table><h2>Matched forecast cohorts</h2><p>Lower mean absolute error and Brier loss are better. Vidura is a fictional passive reference, not a real index. Incomplete cohorts are excluded.</p>"
        for h in data.get("horizons",[]):
            detail+=f'<h3>{e(h["horizon"])}</h3><p>Matched: {e(h["matched"])} · Unmatched: {e(h["unmatched"])}</p><table><tr><th>Profile</th><th>Mean absolute error</th><th>Brier loss</th></tr>'
            for r in h["profiles"]:detail+="<tr>"+"".join("<td>"+e(r[k])+"</td>" for k in ("profile","mae","brier"))+"</tr>"
            detail+="</table>"
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Monstera Forecast Lab</title>'
        '<style>body{font:16px system-ui;background:#f7faf7;color:#16372b;max-width:900px;margin:24px auto;padding:0 14px}table{border-collapse:collapse;width:100%;margin-bottom:18px}th,td{border:1px solid #cadbd1;padding:7px;text-align:left}th{background:#e3efe5}@media(max-width:600px){table{display:block;overflow-x:auto;max-width:100%}}</style>'
        '<h1>Monstera Forecast Lab</h1><p><strong>FICTIONAL FORECAST · NOT READY · READ ONLY</strong></p><p>'+NOTICE+'</p>'+detail+'</html>')

class ForecastViewerHandler(ViewerHandler):
    # Same private-cookie handoff as existing viewer, but separate render and mode.
    def do_GET(self):
        if self.headers.get("Host")!=self.server.expected_host:
            return self.send(403,{"error":"Loopback endpoint required."})
        if secrets.compare_digest(self.path.encode(),("/?key="+self.server.session).encode()):
            return self.send(303,"","text/plain",{"Location":"/","Set-Cookie":"monstera_view="+self.server.session+"; HttpOnly; SameSite=Strict; Path=/"})
        if self.path!="/":return self.send(404,{"error":"Unknown read-only endpoint."})
        from http.cookies import SimpleCookie
        try:
            c=SimpleCookie(self.headers.get("Cookie",""))
            authorized="monstera_view" in c and secrets.compare_digest(c["monstera_view"].value,self.server.session)
        except Exception:authorized=False
        if not authorized:return self.send(401,{"error":"Open the private local viewer URL."})
        renderer=getattr(self.server,"renderer",render)
        try:html=renderer(self.server.client.fetch())
        except Exception:html=renderer()
        return self.send(200,html,"text/html; charset=utf-8")

class ForecastViewerServer(ViewerServer):
    def __init__(self,client,port=8777):
        self.client=client;self.session=secrets.token_urlsafe(32)
        ThreadingHTTPServer.__init__(self,("127.0.0.1",port),ForecastViewerHandler)
        self.expected_host=f"127.0.0.1:{self.server_port}"

def serve_snapshot(root,port):
    with ForecastSnapshotServer(root,env_token(),port) as server:
        print(f"Forecast fixture snapshot on http://{server.expected_host} (read-only, loopback)",flush=True)
        server.serve_forever()

def serve_viewer(origin,port,open_browser=False):
    with ForecastViewerServer(ForecastClient(origin,env_token()),port) as server:
        if open_browser:webbrowser.open(server.launch_url)
        else:print(server.launch_url,flush=True)
        server.serve_forever()
