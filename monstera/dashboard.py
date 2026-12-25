"""Owner-local control room: Python HTTP, authenticated loopback, no remote server.
Only synthetic research runs and explicit manual completed-fill records.
"""
from datetime import datetime,timezone
from pathlib import Path
from decimal import Decimal as D
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from http.cookies import SimpleCookie
from urllib.parse import urlsplit,parse_qs
from threading import Thread,RLock
from uuid import uuid4
import json,secrets,time,re,os
from .contracts import Horizon,canonical
from .profiles import presets
from .journal import Journal
from .ledger import ActualLedger,ManualFill,rows,append,PaperArchive
from .alerts import Outbox,from_run,telegram_preview

ROOT=Path(__file__).resolve().parent
ACTIVE=tuple(p.id for p in presets() if not p.passive)
PROFILES=tuple(p.id for p in presets())
def now():return datetime.now(timezone.utc)
def write_json(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(".tmp-"+uuid4().hex)
    tmp.write_text(canonical(value),encoding="utf-8")
    os.replace(tmp,path)
def read_json(path):return json.loads(path.read_text(encoding="utf-8"))
def safe_id(v):return isinstance(v,str) and bool(re.fullmatch("[0-9a-f]{32}",v))

def scoreboard(report,horizon,fold):
    """Only same-date, same-capital fixture comparisons. Missing data stays missing."""
    if horizon not in tuple(h.value for h in Horizon) or fold not in (1,2):raise ValueError("invalid scoreboard selection")
    cases=[c for c in report["cases"] if c["horizon"]==horizon]
    if {c["profile"] for c in cases}!=set(ACTIVE) or len(cases)!=len(ACTIVE):raise ValueError("incomplete comparative fixture")
    base=cases[0]["folds"][fold-1];b=base["benchmark"];common=(base["start"],base["end"],base["initial"])
    out=[]
    for c in cases:
        f=c["folds"][fold-1];m=f["result"]
        if (f["start"],f["end"],f["initial"])!=common or f["benchmark"]!=b:raise ValueError("incomparable benchmark/date/capital")
        out.append({"profile":c["profile"],"initial":f["initial"],"value":f["terminal"],"start":f["start"],"end":f["end"],
            "metrics":m,"series":f["series"],"calibration":f["calibration"],"reasons":c["reasons"],"training_samples":f["training_samples"],
            "stage":"NOT_READY","open_positions":f["open_positions"],"horizon":horizon,"fold":fold,"data_hash":f["ledger_digest"]})
    out.append({"profile":"vidura","initial":b["initial"],"value":b["terminal"],"start":b["start"],"end":b["end"],"metrics":{
        "net_return":str(D(b["terminal"])/D(b["initial"])-1),"max_drawdown":b["max_drawdown"],"cost":b["cost"],"tax":b["tax"],
        "trades":None,"win_rate":None,"average_win":None,"average_loss":None,"zero_rf_sharpe":b["zero_rf_sharpe"],"real_cagr":base["result"]["benchmark_real_cagr"]},
        "series":b["series"],"calibration":None,"reasons":[b["notice"]],"stage":"BENCHMARK_PROXY","open_positions":[],"horizon":horizon,"fold":fold,"data_hash":b["source_hash"]})
    # Rank only profiles with measurable risk-adjusted session-close score.
    rank=sorted([x for x in out if x["metrics"]["zero_rf_sharpe"] is not None],key=lambda x:(-D(x["metrics"]["zero_rf_sharpe"]),x["profile"]))
    for x in out:x["risk_adjusted_rank"]=next((i+1 for i,y in enumerate(rank) if y["profile"]==x["profile"]),None)
    return {"profiles":out,"start":common[0],"end":common[1],"capital":common[2],"notice":"Fictional archived walk-forward fold; not live NAV, returns or a combined portfolio. Per-horizon sleeves reset separately."}

class Workspace:
    def __init__(self,root,fixture=None):
        self.root=Path(root).resolve();self.root.mkdir(parents=True,exist_ok=True)
        self.jobs=self.root/"jobs";self.jobs.mkdir(exist_ok=True)
        self.fixture=Path(fixture) if fixture else ROOT.parent/"evidence"/"validation_demo.json"
        self.lock=RLock();self.actual=ActualLedger(self.root/"actual"/"manual.sqlite3")
        self.controls_path=self.root/"controls.sqlite3"
    def control(self):
        j=Journal(self.controls_path)
        try:
            c={"demo_paused":False,"demo_horizons":[h.value for h in Horizon],"real_kill_switch":True,"real_horizons":[],"telegram_delivery":False}
            for _,k,p,_ in rows(j):
                if k=="demo_pause":c["demo_paused"]=p["paused"]
                elif k=="demo_horizon": 
                    if p["enabled"] and p["horizon"] not in c["demo_horizons"]:c["demo_horizons"].append(p["horizon"])
                    elif not p["enabled"] and p["horizon"] in c["demo_horizons"]:c["demo_horizons"].remove(p["horizon"])
                else:raise ValueError("unknown control")
            return c
        finally:j.close()
    def change_control(self,body):
        with self.lock:
            j=Journal(self.controls_path)
            try:
                old=rows(j)
                if set(body)=={"paused"} and type(body["paused"]) is bool:append(j,"demo_pause",body,old)
                elif set(body)=={"horizon","enabled"} and body["horizon"] in [h.value for h in Horizon] and type(body["enabled"]) is bool:append(j,"demo_horizon",body,old)
                else:raise ValueError("only demo controls allowed; real kill switch permanently on")
            finally:j.close()
        return self.control()
    def _path(self,id):
        if not safe_id(id):raise ValueError("invalid run ID")
        return self.jobs/id
    def job(self,id):
        p=self._path(id)/"job.json"
        if not p.is_file():raise LookupError("run not found")
        return read_json(p)
    def list_jobs(self):
        return sorted([read_json(p) for p in self.jobs.glob("*/job.json")],key=lambda x:x["created_at"],reverse=True)
    def events(self,id):
        info=self.job(id);p=self._path(id)/"engine"/(info["profile"]+".sqlite3")
        if not p.is_file():return []
        j=Journal(p)
        try:
            return [dict(v,job_id=id) for _,k,v,_ in rows(j) if k=="workflow"]
        finally:j.close()
    def get_score(self,h,fold):
        p=self.root/"scoreboard"/(h+".json")
        if h not in tuple(x.value for x in Horizon):raise ValueError("invalid horizon")
        return scoreboard(read_json(p if p.is_file() else self.fixture),h,fold)
    def alerts(self):
        with self.lock:
            for p in ACTIVE:Outbox(self.root/"profiles",p).expire(now())
            return [{**a,"telegram_preview":telegram_preview(a)} for p in ACTIVE for a in Outbox(self.root/"profiles",p).list()]
    def _permitted(self,h):
        c=self.control()
        return not c["demo_paused"] and h in c["demo_horizons"]
    def start(self,profile,horizon,kind="agents"):
        if profile not in ACTIVE or horizon not in tuple(h.value for h in Horizon) or kind not in ("agents","replay","strategy"):raise ValueError("invalid fixture selection")
        with self.lock:
            if not self._permitted(horizon):raise PermissionError("fixture work paused or horizon disabled")
            if any(j["status"] in ("queued","running") for j in self.list_jobs()):raise ValueError("another fixture job is running")
            id=uuid4().hex;item={"id":id,"profile":profile,"horizon":horizon,"kind":kind,"status":"queued","created_at":now(),"symbol":"FICTIONAL","notice":"Synthetic fixture only"}
            write_json(self._path(id)/"job.json",item)
            Thread(target=self._work,args=(id,),daemon=True).start()
            return item
    def recover(self):
        # New process cannot resume a computation that died; preserve all partial events.
        for job in self.list_jobs():
            if job["status"] in ("running","queued"):
                write_json(self._path(job["id"])/"job.json",{**job,"status":"interrupted","finished_at":now(),"error":"Previous dashboard process stopped; start a new fixture run."})
    def _work(self,id):
        path=self._path(id);job=self.job(id)
        def update(**kw):
            nonlocal job
            job={**job,**kw};write_json(path/"job.json",job)
        try:
            update(status="running",started_at=now())
            h=Horizon(job["horizon"])
            if not self._permitted(h.value):raise PermissionError("fixture paused")
            if job["kind"]=="agents":
                from .agents_demo import inputs,conf
                from .agents import run_profile
                from .state import ProfileState
                inp=inputs(h)
                update(data_cutoff=inp.cutoff)
                state=ProfileState(path/"engine",conf(),job["profile"])
                try:
                    def sink(event):
                        # Genuine events are already persisted by the engine. A pause aborts future processing.
                        if not self._permitted(h.value):raise PermissionError("fixture stopped by local pause")
                    r=run_profile(state,inp,event_sink=sink)
                finally:state.close()
                if not self._permitted(h.value):raise PermissionError("fixture paused before outbox")
                alert=from_run(r);aid=None
                if alert:
                    with self.lock:
                        box=Outbox(self.root/"profiles",job["profile"]);aid=box.enqueue(alert);box.expire(now())
                write_json(path/"result.json",r)
                update(status="complete",finished_at=now(),run_id=r.run_id,alert_id=aid,decision=str(r.result.disposition) if r.result else "REJECTED")
            elif job["kind"]=="replay":
                from .validation_demo import run
                r=run((h,),self.root/"profiles")
                if not self._permitted(h.value):raise PermissionError("fixture paused; archived computation remains, scoreboard not replaced")
                write_json(self.root/"scoreboard"/(h.value+".json"),r)
                update(status="complete",finished_at=now(),decision="SYNTHETIC_REPLAY_ARCHIVED")
            else:
                from .strategy_lab import run_fixture_lab
                lab=self.lab_status(job["profile"],h.value)
                generation=lab["next_generation"]
                if generation>5:raise ValueError("synthetic strategy generations exhausted")
                update(generation=generation)
                r=run_fixture_lab(self.root/"strategy-lab",job["profile"],h,generation)
                write_json(path/"result.json",{"batch_id":r["batch_id"],"stage":"NOT_READY","synthetic":True})
                if not self._permitted(h.value):raise PermissionError("fixture paused; completed shadow evaluation remains archived")
                update(status="complete",finished_at=now(),decision="SHADOW_TRIAL_ARCHIVED",batch_id=r["batch_id"])
        except Exception as e:
            # No sensitive traceback or OS path in the public UI; local journal remains auditable.
            update(status="error",finished_at=now(),error=str(e)[:240])
    def lab_status(self,profile,horizon):
        from .strategy_lab import ProfileLab
        if profile not in ACTIVE or horizon not in tuple(h.value for h in Horizon):raise ValueError("active lab profile and horizon required")
        st=ProfileLab(self.root/"strategy-lab",profile).state()
        complete=[r for r in st["completed"].values() if r["horizon"]==horizon]
        generations={r["trial_plan"].get("fixture_generation") for r in complete if r["trial_plan"].get("fixture_generation") is not None}
        if generations!=set(range(1,len(generations)+1)):raise ValueError("nonconsecutive fixture generations")
        pending=sum(v["horizon"]==horizon and k not in st["completed"] for k,v in st["plans"].items())
        jobs=self.list_jobs()
        recent=next((r for r in jobs if r["kind"]=="strategy" and r["profile"]==profile and r["horizon"]==horizon),None)
        return {"profile":profile,"horizon":horizon,"completed":complete,"pending":pending,
                "graveyard":[v for v in st["graveyard"] if st["plans"][v["batch_id"]]["horizon"]==horizon],
                "next_generation":len(generations)+1,"job":recent,"busy":any(j["status"] in ("queued","running") for j in jobs),
                "paused":not self._permitted(horizon),"stage":"NOT_READY","actual_data":False}
    def league(self):
        from .runner import League
        return League(self.root/"league")
    def state(self):
        return {"version":"2.8.0-dev","mode":"OFFLINE_FIXTURE","real_data":False,"live_alerts":False,"controls":self.control(),
            "profiles":presets(),"jobs":self.list_jobs(),"actual":self.actual.snapshot(),"alerts":self.alerts(),
            "notice":"No market/broker connection. All strategy decisions NOT READY. Real manual fills remain on this device."}

class DashboardServer(ThreadingHTTPServer):
    daemon_threads=True
    allow_reuse_address=False
    def __init__(self,workspace,port=8765):
        self.workspace=workspace;self.token=secrets.token_urlsafe(32);self.csrf=secrets.token_urlsafe(24)
        super().__init__(("127.0.0.1",port),Handler)
        self.origin="http://127.0.0.1:"+str(self.server_port)
    @property
    def launch_url(self):return self.origin+"/?key="+self.token

class Handler(BaseHTTPRequestHandler):
    protocol_version="HTTP/1.0"
    def log_message(self,*args):pass  # avoid logging bootstrap secret or personal records
    def respond(self,status,ctype,body=None,extra=None):
        self.send_response(status);self.send_header("Content-Type",ctype);self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff");self.send_header("Referrer-Policy","no-referrer")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if body is not None:self.send_header("Content-Length",str(len(body)))
        for k,v in (extra or {}).items():self.send_header(k,v)
        self.end_headers()
        if body is not None:self.wfile.write(body)
    def send_json(self,obj,status=200):self.respond(status,"application/json; charset=utf-8",canonical(obj).encode())
    def authorized(self):
        if self.headers_in_host()!=self.server.origin.split("://")[1]:return False
        try:
            c=SimpleCookie(self.headers.get("Cookie",""));return "monstera_session" in c and secrets.compare_digest(c["monstera_session"].value,self.server.token)
        except Exception:return False
    def headers_in_host(self):return self.headers.get("Host","")
    def _bad(self,e):
        status=403 if isinstance(e,PermissionError) else 404 if isinstance(e,LookupError) else 400 if isinstance(e,(ValueError,KeyError,TypeError,ArithmeticError)) else 500
        self.send_json({"error":str(e)[:240] if status!=500 else "Local service error; verify journal and restart."},status)
    def do_GET(self):
        p=urlsplit(self.path);q=parse_qs(p.query)
        try:
            if self.headers_in_host()!=self.server.origin.split("://")[1]:raise PermissionError("loopback host required")
            if p.path=="/" and "key" in q and secrets.compare_digest(q["key"][0],self.server.token):
                self.respond(303,"text/plain",b"",{"Location":"/","Set-Cookie":"monstera_session="+self.server.token+"; HttpOnly; SameSite=Strict; Path=/"})
                return
            if not self.authorized():raise PermissionError("Open the private URL printed by Monstera.")
            w=self.server.workspace
            if p.path in ("/","/app.js","/style.css"):
                file,ctype={"/":("index.html","text/html"),"/app.js":("app.js","text/javascript"),"/style.css":("style.css","text/css")}[p.path]
                self.respond(200,ctype+"; charset=utf-8",(ROOT/"web"/file).read_bytes())
            elif p.path=="/api/state":self.send_json({**w.state(),"csrf":self.server.csrf})
            elif p.path=="/api/scoreboard":self.send_json(w.get_score(q.get("horizon",["short_term"])[0],int(q.get("fold",["2"])[0])))
            elif p.path=="/api/job":self.send_json(w.job(q["id"][0]))
            elif p.path=="/api/league":self.send_json(w.league().status())
            elif p.path=="/api/funnel":
                from .reporting import get_funnel
                cycle=q.get("cycle",["latest"])[0]
                self.send_json(get_funnel(w.league(),q["profile"][0],cycle if cycle in ("latest","live") else int(cycle)))
            elif p.path=="/api/mis":
                from .reporting import mis_report,mis_csv
                profile=q["profile"][0];start=int(q.get("start",["1"])[0]);end=q.get("end",[None])[0]
                report=mis_report(w.league(),profile,start,int(end) if end is not None else None,q.get("horizon",["all"])[0],q.get("sector",["all"])[0],q.get("model",["all"])[0],q.get("from_date",[None])[0],q.get("to_date",[None])[0])
                if q.get("format",["json"])[0]=="csv":
                    kind=q.get("report",["daily"])[0];encoded=mis_csv(report,kind).encode("utf-8")
                    self.respond(200,"text/csv; charset=utf-8",encoded,{"Content-Disposition":'attachment; filename="monstera-fictional-'+kind+'.csv"'})
                else:self.send_json(report)
            elif p.path=="/api/strategy-lab":self.send_json(w.lab_status(q["profile"][0],q["horizon"][0]))
            elif p.path=="/api/league/history":self.send_json(w.league().history(q["profile"][0],int(q["cycle"][0])))
            elif p.path=="/api/events":self.stream(q["id"][0],int(q.get("after",["0"])[0]))
            elif p.path=="/api/paper":
                name=q["profile"][0]
                if name not in ACTIVE:raise ValueError("active profile required")
                self.send_json({"profile":name,"results":PaperArchive(w.root/"profiles",name).history()})
            else:raise LookupError("not found")
        except (BrokenPipeError,ConnectionResetError):pass
        except Exception as e:self._bad(e)
    def stream(self,id,after):
        if after<0:raise ValueError("invalid cursor")
        w=self.server.workspace;w.job(id)
        self.respond(200,"text/event-stream; charset=utf-8")
        def send(event,obj):
            self.wfile.write(("event: "+event+"\ndata: "+canonical(obj)+"\n\n").encode());self.wfile.flush()
        for _ in range(240):  # reconnect after ~60 seconds
            for e in w.events(id):
                if e["seq"]>after:send("workflow",e);after=e["seq"]
            job=w.job(id)
            if job["status"] not in ("queued","running"):
                # final read after terminal state to avoid a lost terminal event
                for e in w.events(id):
                    if e["seq"]>after:send("workflow",e);after=e["seq"]
                send("done",job);return
            self.wfile.write(b": heartbeat\n\n");self.wfile.flush();time.sleep(.25)
        send("reconnect",{"after":after})
    def do_POST(self):
        try:
            if not self.authorized() or self.headers.get("Origin")!=self.server.origin or not secrets.compare_digest(self.headers.get("X-Monstera-CSRF",""),self.server.csrf):raise PermissionError("private session / CSRF check failed")
            if self.headers.get_content_type()!="application/json":raise ValueError("JSON required")
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=16384:raise ValueError("invalid request length")
            body=json.loads(self.rfile.read(n))
            if not isinstance(body,dict):raise ValueError("object required")
            p=urlsplit(self.path).path;w=self.server.workspace
            if p=="/api/run" and set(body)=={"profile","horizon","kind"}:self.send_json(w.start(**body),202)
            elif p=="/api/control":self.send_json(w.change_control(body))
            elif p=="/api/league/tick" and not body:self.send_json(w.league().tick())
            elif p=="/api/league/control":self.send_json(w.league().set_control(body))
            elif p=="/api/actual/record":w.actual.record(ManualFill.parse(body));self.send_json(w.actual.snapshot(),201)
            elif p=="/api/actual/void" and set(body)=={"reference","reason"}:w.actual.void(**body);self.send_json(w.actual.snapshot())
            else:raise LookupError("not found")
        except (BrokenPipeError,ConnectionResetError):pass
        except Exception as e:self._bad(e)

def serve(root,port=8765,open_browser=False):
    w=Workspace(root);w.recover();server=DashboardServer(w,port)
    print("Monstera private local dashboard (fictional data; real delivery disabled).",flush=True)
    print("Open this private URL on this computer only:",server.launch_url,flush=True)
    if open_browser:
        import webbrowser
        webbrowser.open(server.launch_url)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
