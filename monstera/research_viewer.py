"""Separate private projection of completed *fictional* fitted model research.

Each screened row is sealed into the independent forecast journal before the
fixture outcome. Export only allow-listed derived metrics; no raw candles,
model coefficients, external context, execution state or real-data support.
"""
from datetime import datetime,timedelta
from decimal import Decimal as D
from pathlib import Path
from http.server import ThreadingHTTPServer
from urllib.request import Request
from html import escape
import json,re,webbrowser

from .contracts import digest,canonical
from .dashboard import read_json
from .forecast_research import ACTIVE,TRAIN,CAL,VALID,NOTICE,PASSIVE
from .forecast_worker import (PROFILES,HORIZONS,MODE as STATIC_MODE,NOTICE as STATIC_NOTICE,
    _state,comparison,validate_snapshot as validate_static,render as render_static,
    ForecastSnapshotHandler,ForecastViewerServer)
from .private_worker import (SnapshotClient,checked_token,env_token,MAX_BODY,
    STALE_SECONDS,now,age)

MODE="FICTIONAL_MODEL_RESEARCH"
REPORT_FIELDS={"profile","target","horizon","training","calibration","holdout",
    "model_version","input_digest","training_end","calibration_end","holdout_end",
    "holdout_mae","holdout_brier","passive_mae","passive_brier","expected_return",
    "shortlisted","promotion_allowed"}
LIMITATIONS=["small isolated synthetic price windows, no verified exchange calendars or live OHLCV",
    "toy fixed nonoverlapping historical chronology, not licensed ten-year data",
    "fixed fictional context, not actual filings/news/economics",
    "no full 4000-symbol real research SLA or external AI validation"]
BASE={"schema":1,"mode":MODE,"actual_data":False,"readiness":"NOT_READY",
    "promotion_allowed":False,"notice":NOTICE}
HEX=re.compile(r"[a-f0-9]{64}")
MODEL=re.compile(r"ridge-[a-f0-9]{32}")

def number(x):
    if not isinstance(x,str) or len(x)>80 or not re.fullmatch(r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d{1,3})?",x):
        raise ValueError("invalid research metric")
    n=D(x)
    if not n.is_finite() or abs(n)>100:raise ValueError("invalid research metric")
    return n

def failures(r):
    reasons=[]
    if number(r["holdout_mae"])>=number(r["passive_mae"]):reasons.append("MAE not better")
    if number(r["holdout_brier"])>number(r["passive_brier"]):reasons.append("Brier worse")
    if number(r["expected_return"])<=0:reasons.append("Nonpositive forecast")
    return reasons

def check_row(r):
    if not isinstance(r,dict) or set(r)!=REPORT_FIELDS:raise ValueError("invalid research row schema")
    if (r["profile"] not in ACTIVE or r["horizon"] not in HORIZONS
        or not isinstance(r["target"],str) or not re.fullmatch(r"FIXTURE_R\d{3}",r["target"])
        or any(type(r[k]) is not int or r[k]!=v for k,v in (("training",TRAIN),("calibration",CAL),("holdout",VALID)))
        or not isinstance(r["model_version"],str) or not MODEL.fullmatch(r["model_version"])
        or not isinstance(r["input_digest"],str) or not HEX.fullmatch(r["input_digest"])
        or r["promotion_allowed"] is not False):raise ValueError("invalid research row boundary")
    dates=[datetime.fromisoformat(r[k]) for k in ("training_end","calibration_end","holdout_end")]
    if any(t.utcoffset() is None for t in dates) or not dates[0]<dates[1]<dates[2]:
        raise ValueError("invalid fold chronology")
    for k in ("holdout_mae","holdout_brier","passive_mae","passive_brier"):
        n=number(r[k])
        if n<0 or ("brier" in k and n>1):raise ValueError("invalid holdout loss")
    if number(r["expected_return"])<-1 or r["shortlisted"] is not (not failures(r)):
        raise ValueError("inconsistent screening decision")

def validate(data):
    expected=set(BASE)|{"generated_at","phase","counts","horizons","universe","screened","shortlisted","model_reports","limitations"}
    if not isinstance(data,dict) or set(data)!=expected or any(data[k]!=v for k,v in BASE.items()):
        raise ValueError("invalid research projection")
    if type(data["schema"]) is not int or data["actual_data"] is not False or data["promotion_allowed"] is not False:
        raise ValueError("invalid research boundary")
    if data["phase"]!="matured" or data["limitations"]!=LIMITATIONS:raise ValueError("invalid research phase")
    n=data["universe"]
    if type(n) is not int or not 1<=n<=20:raise ValueError("invalid fictional universe")
    # Actual cohort score validation is shared with the static transport.
    static={k:data[k] for k in ("schema","actual_data","readiness","promotion_allowed","generated_at","phase","counts","horizons")}
    validate_static({**static,"mode":STATIC_MODE,"notice":STATIC_NOTICE})
    rows=data["model_reports"]
    if not isinstance(rows,list) or len(rows)!=n*len(ACTIVE)*len(HORIZONS):raise ValueError("incomplete model rows")
    for r in rows:check_row(r)
    wanted={(p,f"FIXTURE_R{i:03d}",h) for p in ACTIVE for i in range(n) for h in HORIZONS}
    if {(r["profile"],r["target"],r["horizon"]) for r in rows}!=wanted:
        raise ValueError("duplicate or missing screen")
    if (type(data["screened"]) is not int or data["screened"]!=len(rows)
        or type(data["shortlisted"]) is not int or data["shortlisted"]!=sum(r["shortlisted"] for r in rows)
        or any(r["frozen"]!=n*len(HORIZONS) or r["matured"]!=r["frozen"] for r in data["counts"])
        or any(h["matched"]!=n for h in data["horizons"])):
        raise ValueError("funnel or cohort count mismatch")
    return data

class ResearchWorker:
    def __init__(self,root):
        self.root=Path(root).resolve()
        self.path=self.root/"research-summary.json"
    def snapshot(self,reference=None):
        if not self.path.is_file():
            if self.root.exists() and any(self.root.iterdir()):
                raise ValueError("incomplete or foreign research experiment")
            return {**BASE,"phase":"not_started","availability":"not_started"}
        if self.path.stat().st_size>MAX_BODY:raise ValueError("oversized research summary")
        s=read_json(self.path)
        if set(s)!={"generated_at","notice","mode","actual_data","promotion_allowed","universe","screened","shortlisted","model_reports","cohort_comparison","limitations"}:
            raise ValueError("foreign research summary")
        if s["mode"]!=MODE or s["notice"]!=NOTICE or s["actual_data"] is not False or s["promotion_allowed"] is not False:
            raise ValueError("foreign research boundary")
        scored=json.loads(canonical(comparison(self.root)))
        if s["cohort_comparison"]!=scored:raise ValueError("summary differs from journal cohorts")
        data=validate({**BASE,**{k:s[k] for k in ("generated_at","universe","screened","shortlisted","model_reports","limitations")},
            "phase":"matured",**scored})
        reports={(r["profile"],r["target"],r["horizon"]):r for r in data["model_reports"]}
        input_hashes={}
        for r in data["model_reports"]:
            key=(r["target"],r["horizon"])
            previous=input_hashes.setdefault(key,r["input_digest"])
            if previous!=r["input_digest"]:raise ValueError("inconsistent cohort input evidence")
        # Verify every active row against its pre-outcome sealed digest and forecast.
        for p in PROFILES:
            f,o=_state(self.root,p)
            if set(f)!=set(o) or len(f)!=data["universe"]*len(HORIZONS):
                raise ValueError("incomplete matured journal")
            for x in f.values():
                if p=="vidura":
                    if (x["model_version"]!="fictional-passive-v1"
                        or x["scenarios"]!=json.loads(canonical(PASSIVE))
                        or x["evidence_hash"]!=input_hashes[(x["target"],x["horizon"])]):
                        raise ValueError("foreign passive reference")
                    continue
                r=reports.pop((p,x["target"],x["horizon"]))
                if (x["model_version"]!=r["model_version"] or x["evidence_hash"]!=digest(r)
                    or datetime.fromisoformat(r["holdout_end"])>=datetime.fromisoformat(x["issued"])
                    or sum(D(z["probability"])*D(z["expected_return"]) for z in x["scenarios"])!=number(r["expected_return"])):
                    raise ValueError("screening report differs from frozen evidence")
        if reports:raise ValueError("unsealed screening reports")
        seconds=round(age(data["generated_at"],reference),1)
        return {**data,"age_seconds":seconds,"availability":"stale" if seconds>STALE_SECONDS else "available"}

class ResearchServer(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,root,token,port=8786):
        self.worker=ResearchWorker(root);self.token=checked_token(token)
        super().__init__(("127.0.0.1",port),ForecastSnapshotHandler)
        self.expected_host=f"127.0.0.1:{self.server_port}"

class ResearchClient(SnapshotClient):
    def fetch(self):
        req=Request(self.origin+"/v1/snapshot",headers={"Authorization":"Bearer "+self.token})
        with self.opener.open(req,timeout=5) as response:raw=response.read(MAX_BODY+1)
        if len(raw)>MAX_BODY:raise ValueError("oversized research projection")
        data=json.loads(raw);status=data.pop("availability",None)
        if status=="not_started":
            if data!={**BASE,"phase":"not_started"}:raise ValueError("invalid empty research projection")
        else:
            seconds=data.pop("age_seconds",None)
            validate(data)
            if status not in ("available","stale") or type(seconds) not in (int,float) or not 0<=seconds<10**10:
                raise ValueError("invalid research freshness")
            data["age_seconds"]=seconds
        return {**data,"availability":status}

def render(data=None):
    def e(x):return escape(str(x))
    html=render_static(data).replace("FICTIONAL FORECAST · NOT READY","FICTIONAL MODEL RESEARCH · NOT READY").replace(STATIC_NOTICE,NOTICE)
    if not data or data["availability"]=="not_started":return html
    extra=f'<h2>Model screening</h2><p>{data["universe"]} fictional symbols · {data["screened"]} actual screen decisions · {data["shortlisted"]} shortlisted · {data["screened"]-data["shortlisted"]} rejected. No promotions.</p>'
    extra+='<p>Holdout and matured forecast losses are different samples. All rejects were frozen and scored alongside the shortlist.</p>'
    for h in HORIZONS:
        rows=[r for r in data["model_reports"] if r["horizon"]==h]
        extra+=f'<h3>{e(h)}: {sum(r["shortlisted"] for r in rows)} / {len(rows)} shortlisted</h3>'
        extra+='<table><tr><th>Profile</th><th>Symbol</th><th>Model MAE</th><th>Passive MAE</th><th>Model Brier</th><th>Passive Brier</th><th>Screen result</th></tr>'
        for r in rows:
            cells=[r["profile"],r["target"],*(f"{number(r[k]):.5f}" for k in ("holdout_mae","passive_mae","holdout_brier","passive_brier")),
                "; ".join(failures(r)) or "Shortlisted (fixture only)"]
            extra+="<tr>"+"".join("<td>"+e(v)+"</td>" for v in cells)+"</tr>"
        extra+="</table>"
    extra+="<h2>Limitations</h2><ul>"+"".join("<li>"+e(x)+"</li>" for x in data["limitations"])+"</ul>"
    return html.replace("</html>",extra+"</html>")

class ResearchViewer(ForecastViewerServer):
    renderer=staticmethod(render)

def serve_snapshot(root,port):
    with ResearchServer(root,env_token(),port) as server:
        print(f"Fictional model research snapshot on http://{server.expected_host} (read-only, loopback)",flush=True)
        server.serve_forever()

def serve_viewer(origin,port,open_browser=False):
    with ResearchViewer(ResearchClient(origin,env_token()),port) as server:
        if open_browser:webbrowser.open(server.launch_url)
        else:print(server.launch_url,flush=True)
        server.serve_forever()
