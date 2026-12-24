import json,unittest,time
from dataclasses import replace
from datetime import datetime,timedelta,timezone
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.request import build_opener,HTTPCookieProcessor,Request,ProxyHandler
from urllib.error import HTTPError
from http.cookiejar import CookieJar
from monstera.ledger import ActualLedger,ManualFill,PaperArchive,actual_snapshot
from monstera.alerts import Outbox,from_run,telegram_preview
from monstera.dashboard import Workspace,DashboardServer,scoreboard,read_json
from monstera.contracts import Horizon,Quote
from monstera.agents_demo import inputs,conf
from monstera.agents import run_profile
from monstera.state import ProfileState
from monstera.access import Rights,Use
from test_validation import bar,simulate

T=datetime(2020,1,6,10,0,tzinfo=timezone.utc)
def fill(ref="a",side="BUY",qty=10,price="100",at=T,h=Horizon.SWING,fees="2"):
    return ManualFill(ref,"INE000A01001","FICTIONAL","NSE",h,side,at,qty,D(price),D(fees))

class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.ledger=ActualLedger(Path(self.tmp.name)/"actual.sqlite3")
    def tearDown(self):self.tmp.cleanup()
    def test_empty_unknown_cash(self):
        s=self.ledger.snapshot();self.assertIsNone(s["nav"]);self.assertIsNone(s["cash"]);self.assertEqual(s["holdings"],[])
    def test_fifo(self):
        self.ledger.record(fill());self.ledger.record(fill("b",qty=5,price="120",at=T+timedelta(days=1)))
        self.ledger.record(fill("c","SELL",12,"150",T+timedelta(days=2)))
        s=self.ledger.snapshot();self.assertEqual(s["holdings"][0]["quantity"],3)
        self.assertEqual(s["holdings"][0]["cost_basis"],D("361.2"))
        self.assertEqual(s["realized_before_tax"],D("555.2"))
    def test_manual_cost(self):
        self.ledger.record(fill());self.assertEqual(self.ledger.snapshot()["holdings"][0]["average_cost"],D("100.2"))
    def test_horizon_split(self):
        self.ledger.record(fill());self.assertEqual(self.ledger.snapshot()["horizon_cost_basis"]["swing"],D(1002))
    def test_duplicate(self):
        self.ledger.record(fill())
        with self.assertRaises(ValueError):self.ledger.record(fill())
    def test_short_prohibited(self):
        with self.assertRaises(ValueError):self.ledger.record(fill(side="SELL"))
    def test_oversell(self):
        self.ledger.record(fill())
        with self.assertRaises(ValueError):self.ledger.record(fill("b","SELL",11,at=T+timedelta(days=1)))
    def test_no_migration(self):
        self.ledger.record(fill())
        with self.assertRaises(ValueError):self.ledger.record(fill("b",h=Horizon.LONG))
    def test_horizon_after_flat(self):
        self.ledger.record(fill());self.ledger.record(fill("b","SELL",10,at=T+timedelta(days=1)))
        self.ledger.record(fill("c",h=Horizon.LONG,at=T+timedelta(days=2)))
        self.assertEqual(self.ledger.snapshot()["holdings"][0]["horizon"],Horizon.LONG)
    def test_void_never_deletes(self):
        self.ledger.record(fill());self.ledger.void("a","wrong record")
        s=self.ledger.snapshot();self.assertFalse(s["holdings"]);self.assertEqual(len(s["history"]),2)
        with self.assertRaises(ValueError):self.ledger.record(fill())
    def test_void_would_oversell(self):
        self.ledger.record(fill());self.ledger.record(fill("b","SELL",10,at=T+timedelta(days=1)))
        with self.assertRaises(ValueError):self.ledger.void("a","bad")
    def test_future_reject(self):
        with self.assertRaises(ValueError):fill(at=datetime.now(timezone.utc)+timedelta(days=1))
    def test_invalid_qty(self):
        with self.assertRaises(ValueError):fill(qty=True)
    def test_invalid_schema(self):
        with self.assertRaises(ValueError):ManualFill.parse({"reference":"abc"})
    def test_append_historical_purchase(self):
        self.ledger.record(fill("b",qty=5,at=T+timedelta(days=1)))
        self.ledger.record(fill("a"))
        self.assertEqual(self.ledger.snapshot()["holdings"][0]["quantity"],15)
    def test_paper_archive_separate(self):
        r=simulate([bar(0),bar(1),bar(2)])
        ar=PaperArchive(self.tmp.name,"bheema")
        self.assertEqual(ar.append_result(r),ar.append_result(r));self.assertEqual(len(ar.history()),1)
        with self.assertRaises(ValueError):PaperArchive(self.tmp.name,"arjuna").append_result(r)
        self.assertEqual(self.ledger.snapshot()["history"],[])

class AlertTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as d:
            st=ProfileState(d,conf(),"bheema")
            try:cls.agent_run=run_profile(st,inputs(Horizon.SHORT))
            finally:st.close()
        cls.alert=from_run(cls.agent_run)
    def setUp(self):
        self.tmp=TemporaryDirectory();self.box=Outbox(self.tmp.name,"bheema")
    def tearDown(self):self.tmp.cleanup()
    def test_alert_fields(self):
        a=self.alert;self.assertIsNotNone(a);self.assertIsNone(a.probability);self.assertGreater(a.quantity,0);self.assertTrue(a.sources)
    def test_rejected_no_alert(self):
        self.assertIsNone(from_run(replace(self.agent_run,result=None)))
    def test_missing_gate(self):
        with self.assertRaises(ValueError):from_run(replace(self.agent_run,events=()))
    def test_expiry_and_dedupe(self):
        aid=self.box.enqueue(self.alert);self.assertEqual(aid,self.box.enqueue(self.alert))
        self.box.expire(self.alert.expires_at);self.box.expire(self.alert.expires_at+timedelta(seconds=1))
        a=self.box.list()[0];self.assertEqual(a["status"],"EXPIRED");self.assertEqual(len(a["followups"]),1)
    def test_cross_profile(self):
        with self.assertRaises(ValueError):Outbox(self.tmp.name,"arjuna").enqueue(self.alert)
    def test_no_delivery(self):
        with self.assertRaises(PermissionError):self.box.deliver()
    def test_preview(self):
        self.box.enqueue(self.alert);v=telegram_preview(self.box.list()[0])
        self.assertIn("NOT READY",v);self.assertIn("probability unavailable",v);self.assertIn("AGAINST",v)
    def test_followup_quote(self):
        aid=self.box.enqueue(self.alert);at=self.alert.generated_at+timedelta(seconds=30);p=self.alert.stop
        from monstera.agents_demo import ev
        e=ev(at,at,"quote")
        q=Quote(self.alert.isin,"NSE",p,p,p,at,e);rights={"fixture":Rights("fixture","synthetic",frozenset(Use),True)}
        self.assertEqual(self.box.observe_quote(aid,q,at,rights),"stop_touched")
        self.box.observe_quote(aid,q,at,rights)
        self.assertEqual(len(self.box.list()[0]["followups"]),1)
        with self.assertRaises(ValueError):self.box.observe_quote(aid,q,at+timedelta(seconds=121),rights)
    def test_unverified_quote(self):
        aid=self.box.enqueue(self.alert);at=self.alert.generated_at;from monstera.agents_demo import ev
        q=Quote(self.alert.isin,"NSE",self.alert.stop,self.alert.stop,self.alert.stop,at,ev(at,at,"quote"))
        with self.assertRaises(PermissionError):self.box.observe_quote(aid,q,at,{})

class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.w=Workspace(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
    def test_defaults_safety(self):
        s=self.w.state();self.assertFalse(s["real_data"]);self.assertTrue(s["controls"]["real_kill_switch"])
        self.assertEqual(s["controls"]["real_horizons"],[])
    def test_pause_persists(self):
        self.w.change_control({"paused":True})
        self.assertTrue(Workspace(self.tmp.name).control()["demo_paused"])
        with self.assertRaises(PermissionError):self.w.start("bheema","short_term")
    def test_actual_horizon_never_enabled(self):
        with self.assertRaises(ValueError):self.w.change_control({"real_horizons":["intraday"]})
    def test_horizon_block(self):
        self.w.change_control({"horizon":"intraday","enabled":False})
        with self.assertRaises(PermissionError):self.w.start("bheema","intraday")
    def test_benchmark_no_agents(self):
        with self.assertRaises(ValueError):self.w.start("vidura","swing")
    def test_comparable_scores(self):
        for h in Horizon:
            b=self.w.get_score(h.value,2);self.assertEqual(len(b["profiles"]),5);self.assertEqual(len({p["initial"] for p in b["profiles"]}),1)
            self.assertTrue(all(p["series"] for p in b["profiles"]))
    def test_bad_scoreboard(self):
        data=read_json(self.w.fixture);x=next(c for c in data["cases"] if c["horizon"]=="swing")
        x["folds"][1]["initial"]="10"
        with self.assertRaises(ValueError):scoreboard(data,"swing",2)
    def test_job_archive(self):
        j=self.w.start("bheema","short_term");deadline=time.monotonic()+10
        while self.w.job(j["id"])["status"] in ("queued","running") and time.monotonic()<deadline:time.sleep(.02)
        info=self.w.job(j["id"]);self.assertEqual(info["status"],"complete")
        events=self.w.events(j["id"]);self.assertEqual(len(events),17);self.assertEqual([e["seq"] for e in events],list(range(1,18)))
        self.assertEqual(events[-1]["agent"],"committee");self.assertEqual(self.w.alerts()[0]["status"],"EXPIRED")
        other=Workspace(self.tmp.name);self.assertEqual(other.events(j["id"]),events)
    def test_replay_archives_all_profiles(self):
        j=self.w.start("bheema","swing","replay");deadline=time.monotonic()+30
        while self.w.job(j["id"])["status"] in ("queued","running") and time.monotonic()<deadline:time.sleep(.05)
        job=self.w.job(j["id"]);self.assertEqual(job["status"],"complete",job.get("error"))
        for p in ("bheema","arjuna","bhisma","yudhishtir"):
            self.assertEqual(len(PaperArchive(self.w.root/"profiles",p).history()),2)
        self.assertEqual(len(self.w.get_score("swing",2)["profiles"]),5)
        self.assertFalse(self.w.actual.snapshot()["history"])
    def test_invalid_job_id(self):
        with self.assertRaises(ValueError):self.w.job("../actual")

class HttpTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.server=DashboardServer(Workspace(self.tmp.name),0)
        self.th=Thread(target=self.server.serve_forever,daemon=True);self.th.start()
        self.op=build_opener(ProxyHandler({}),HTTPCookieProcessor(CookieJar()))
        self.base=self.server.origin
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.tmp.cleanup()
    def login(self):
        with self.op.open(self.server.launch_url,timeout=4) as r:self.assertIn(b"Competitor arena",r.read())
        self.csrf=json.load(self.op.open(self.base+"/api/state"))["csrf"]
    def post(self,path,body,csrf=True,origin=None):
        return self.op.open(Request(self.base+path,data=json.dumps(body).encode(),headers={"Content-Type":"application/json","X-Monstera-CSRF":self.csrf if csrf else "bad","Origin":origin or self.base},method="POST"),timeout=10)
    def test_requires_auth(self):
        with self.assertRaises(HTTPError) as ctx:self.op.open(self.base+"/api/state")
        self.assertEqual(ctx.exception.code,403)
    def test_host_rebinding_rejected(self):
        with self.assertRaises(HTTPError) as ctx:self.op.open(Request(self.server.launch_url,headers={"Host":"evil.test"}))
        self.assertEqual(ctx.exception.code,403)
    def test_static_and_headers(self):
        self.login()
        for path in ("/app.js","/style.css"):
            with self.op.open(self.base+path) as r:
                self.assertEqual(r.status,200);self.assertIn("script-src 'self'",r.headers["Content-Security-Policy"]);self.assertGreater(len(r.read()),1000)
    def test_csrf_origin(self):
        self.login()
        for options in ({"csrf":False},{"origin":"https://evil.test"}):
            with self.assertRaises(HTTPError) as ctx:self.post("/api/control",{"paused":True},**options)
            self.assertEqual(ctx.exception.code,403)
    def test_manual_record_http(self):
        self.login();body=json.loads(__import__("monstera.contracts",fromlist=["canonical"]).canonical(fill()))
        with self.post("/api/actual/record",body) as r:self.assertEqual(json.load(r)["holdings"][0]["quantity"],10)
    def test_real_delivery_path_absent(self):
        self.login()
        with self.assertRaises(HTTPError) as ctx:self.post("/api/orders",{})
        self.assertEqual(ctx.exception.code,404)
    def test_stream_real_events(self):
        self.login()
        with self.post("/api/run",{"profile":"bheema","horizon":"short_term","kind":"agents"}) as r:j=json.load(r)
        with self.op.open(self.base+"/api/events?id="+j["id"],timeout=10) as r:
            s=r.read().decode();self.assertEqual(s.count("event: workflow"),17);self.assertIn("event: done",s)
        with self.op.open(self.base+"/api/events?id="+j["id"]+"&after=16",timeout=10) as r:self.assertEqual(r.read().decode().count("event: workflow"),1)

    def test_strategy_lab_http_auth_isolation_and_pause(self):
        path="/api/strategy-lab?profile=bheema&horizon=swing"
        with self.assertRaises(HTTPError) as ctx:self.op.open(self.base+path)
        self.assertEqual(ctx.exception.code,403)
        self.login()
        r=json.load(self.op.open(self.base+path));self.assertFalse(r["completed"]);self.assertFalse(r["actual_data"])
        body={"profile":"bheema","horizon":"swing","kind":"strategy"}
        with self.assertRaises(HTTPError) as ctx:self.post("/api/run",body,csrf=False)
        self.assertEqual(ctx.exception.code,403)
        with self.post("/api/run",body) as res:
            self.assertEqual(res.status,202);j=json.load(res)
        deadline=time.monotonic()+15
        while time.monotonic()<deadline:
            job=json.load(self.op.open(self.base+"/api/job?id="+j["id"]))
            if job["status"] in ("error","complete"):break
            time.sleep(.1)
        self.assertEqual(job["status"],"complete",job)
        s=json.load(self.op.open(self.base+path));self.assertEqual(len(s["completed"]),1)
        self.assertTrue(s["graveyard"])
        self.assertFalse(s["completed"][0]["selection"]["operational_model_replaced"])
        other=json.load(self.op.open(self.base+"/api/strategy-lab?profile=arjuna&horizon=swing"))
        self.assertFalse(other["completed"])
        with self.assertRaises(HTTPError) as ctx:self.op.open(self.base+"/api/strategy-lab?profile=vidura&horizon=swing")
        self.assertEqual(ctx.exception.code,400)
        with self.post("/api/control",{"paused":True}):pass
        with self.assertRaises(HTTPError) as ctx:self.post("/api/run",body)
        self.assertEqual(ctx.exception.code,403)

    def test_funnel_and_mis_http_verified_and_private(self):
        for path in ("/api/funnel?profile=bheema","/api/mis?profile=bheema","/api/mis?profile=bheema&format=csv"):
            with self.assertRaises(HTTPError) as ctx:self.op.open(self.base+path)
            self.assertEqual(ctx.exception.code,403)
        self.login()
        path="/api/mis?profile=bheema"
        empty=json.load(self.op.open(self.base+path));self.assertFalse(empty["reconciled"])
        for _ in range(2):
            with self.post("/api/league/tick",{}) as r:self.assertEqual(r.status,200)
        f=json.load(self.op.open(self.base+"/api/funnel?profile=bheema&cycle=2"))
        self.assertTrue(f["committed"]);self.assertEqual(f["gates"][0]["unique_stock_count"],4)
        m=json.load(self.op.open(self.base+path));self.assertTrue(m["reconciled"]);self.assertFalse(m["actual_market"])
        self.assertEqual(len(m["daily"]),2);self.assertTrue(m["trades"])
        with self.op.open(self.base+path+"&format=csv&report=trades") as r:
            self.assertIn("attachment",r.headers["Content-Disposition"]);self.assertIn(b"FICTIONAL_NOT_READY",r.read())
        with self.assertRaises(HTTPError) as ctx:self.op.open(self.base+path+"&end=3")
        self.assertEqual(ctx.exception.code,404)
        with self.assertRaises(HTTPError) as ctx:self.op.open(self.base+"/api/funnel?profile=vidura")
        self.assertEqual(ctx.exception.code,400)
