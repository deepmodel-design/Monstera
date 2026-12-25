import unittest,json
from datetime import datetime,timedelta,timezone
from decimal import Decimal as D
from tempfile import TemporaryDirectory
from dataclasses import replace
from monstera.runner import League,Book,CAPITAL,lease,PROFILES,ACTIVE,config
from monstera.scenario import frame,ISINS,ORIGIN,session_day
from monstera.contracts import Horizon
from monstera.provider import *
from monstera.access import Rights,Use
from monstera.dashboard import Workspace
from monstera.journal import Journal

class LeagueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=TemporaryDirectory();cls.league=League(cls.tmp.name,CAPITAL)
        cls.first=cls.league.tick();cls.second=cls.league.tick()
        cls.snapshot=cls.league.status()
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def test_equal_start_and_five_profiles(self):
        s=self.snapshot;self.assertEqual(s["completed"],2)
        self.assertEqual(tuple(x["profile"] for x in s["profiles"]),PROFILES)
        self.assertEqual({x["initial"] for x in s["profiles"]},{str(CAPITAL)})
        self.assertFalse(s["paper_requirement_met"]);self.assertFalse(s["actual_data"])
    def test_same_raw_hash(self):
        for p in PROFILES:self.assertEqual(self.league.history(p,2)["raw_hash"],self.second["raw_hash"])
    def test_one_session_only(self):
        self.assertEqual(self.first["fixture_day"],session_day(1));self.assertEqual(self.second["fixture_day"],session_day(2))
        self.assertLess(self.snapshot["wall_observed_days"],1)
    def test_independent_agent_runs(self):
        for p in ACTIVE:
            r=self.league.history(p,1)["result"]
            self.assertEqual(len(r["scans"]),4)
            for run in r["scans"]:
                self.assertEqual(run["profile"],p);self.assertTrue(all(e["profile"]==p for e in run["events"]))
    def test_persistent_fills(self):
        for p in ACTIVE:
            first=self.league.history(p,1)["result"];second=self.league.history(p,2)["result"]
            ids={e["idea_id"] for e in first["events"] if e["kind"]=="research_idea"}
            fills=[e for e in second["events"] if e["kind"]=="paper_entry"]
            self.assertTrue(fills)
            self.assertTrue(all(e["idea_id"] in ids for e in fills))
            self.assertTrue(all(datetime.fromisoformat(e["at"])>datetime.fromisoformat(first["fixture_end"]) for e in fills))
    def test_preserved_cash_and_exposure(self):
        for p in self.snapshot["profiles"][:-1]:
            self.assertGreaterEqual(D(p["cash"]),0);self.assertEqual(D(p["value"]),D(p["cash"])+sum(D(x["value"]) for x in p["open_positions"]))
            self.assertFalse(any(v["horizon"]=="intraday" for v in p["open_positions"]))
            self.assertEqual(sum(D(x) for x in p["horizon_exposure"].values()),sum(D(v["value"]) for v in p["open_positions"]))
    def test_vidura_passive(self):
        b=self.league.history("vidura",2)["result"];self.assertFalse(b["scans"]);self.assertFalse(b["events"])
        self.assertIn("proxy",b["notice"])
    def test_reopen(self):
        reopened=League(self.tmp.name).status()
        self.assertEqual(reopened["profiles"],self.snapshot["profiles"])
    def test_no_uncommitted_history(self):
        with self.assertRaises(LookupError):self.league.history("bheema",3)

class RecoveryTests(unittest.TestCase):
    def test_partial_resumes_no_duplicate(self):
        with TemporaryDirectory() as d:
            l=League(d)
            with self.assertRaises(RuntimeError):l.tick(fail_after=2)
            s=l.status();self.assertEqual(s["completed"],0);self.assertEqual(s["partial_cycle"],1)
            prior,_=l._profile_records("bheema");self.assertEqual(len(prior),1)
            p=League(d);p.tick();self.assertEqual(p.status()["completed"],1)
            after,_=p._profile_records("bheema");self.assertEqual(prior,after)
            for x in PROFILES:self.assertEqual(len(p._profile_records(x)[0]),1)
    def test_pause_and_resume(self):
        with TemporaryDirectory() as d:
            l=League(d);l.set_control({"paused":True});self.assertEqual(l.tick()["status"],"paused")
            self.assertEqual(League(d).status()["completed"],0)
            l.set_control({"paused":False});l.set_control({"horizon":"short_term","enabled":False});l.tick()
            r=l.history("bheema",1)["result"];self.assertTrue(any(e["kind"]=="scan_disabled" and e["horizon"]=="short_term" for e in r["events"]))
            self.assertFalse(any(s["horizon"]=="short_term" for s in r["scans"]))
    def test_no_live_enable(self):
        with TemporaryDirectory() as d:
            l=League(d)
            with self.assertRaises(ValueError):l.set_control({"real_kill_switch":False})
            self.assertTrue(l.control()["real_kill_switch"])
    def test_lease_reentry(self):
        with TemporaryDirectory() as d:
            path=d+"/lock"
            with lease(path):
                with self.assertRaises(RuntimeError):
                    with lease(path):pass
    def test_risk_lock(self):
        b=Book("yudhishtir");h=Horizon.LONG;i=ISINS[h]
        b.cash=D(900000);b.marks[i]="100";b.positions[i]={"qty":1000,"horizon":h.value,"sector":"fixture","stop":"90"}
        b.mark(ORIGIN,((i,D(100)),));b.mark(ORIGIN+timedelta(minutes=1),((i,D(1)),))
        # >9% loss, daily/weekly lock; a still larger loss triggers peak threshold.
        self.assertTrue(b.day_locked);self.assertTrue(b.week_locked)
        b.cash=D(800000);b.mark(ORIGIN+timedelta(minutes=2));self.assertTrue(b.drawdown_locked)
        b.cash=D(1000000);b.mark(ORIGIN+timedelta(days=1));self.assertTrue(b.drawdown_locked)
    def test_invalid_profile(self):
        with TemporaryDirectory() as d:
            l=League(d)
            with self.assertRaises(ValueError):l.history("actual",1)

class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.rights=Rights("fixture","synthetic",frozenset({Use.RESEARCH}),True)
        self.t=datetime(2026,1,1,tzinfo=timezone.utc)
        class Transport:
            def __init__(s):s.calls=[]
            def read(s,url):
                s.calls.append(url)
                if "/instruments/NSE" in url:return "text/csv",b"instrument_token,tradingsymbol\n1,FIXTURE\n"
                return "application/json",json.dumps({"status":"success","data":{"NSE:FIXTURE":{"last_price":100}}}).encode()
        self.transport=Transport();self.adapter=KiteReadAdapter(self.transport,self.rights,lambda:self.t)
    def test_raw_quote_coverage(self):
        q=self.adapter.quotes(("NSE:FIXTURE",));self.assertEqual(q.requested_at,self.t)
        self.assertEqual(len(q.sha256),64);self.assertEqual(len(self.transport.calls),1)
        with self.assertRaises(ValueError):self.adapter.quotes(("NSE:FIXTURE","NSE:MISSING"))
    def test_invalid_segments(self):
        with self.assertRaises(ValueError):self.adapter.instruments("NFO")
        with self.assertRaises(ValueError):self.adapter.quotes(("NFO:OPTION",))
        self.assertFalse(self.transport.calls)
    def test_instrument_csv(self):
        self.assertEqual(self.adapter.instruments("NSE").mime_type,"text/csv")
    def test_history_requires_verified_identity(self):
        with self.assertRaises(ValueError):self.adapter.history(123,"day",self.t,self.t+timedelta(days=1))
    def test_rights_gate(self):
        a=KiteReadAdapter(self.transport,replace(self.rights,verified=False),lambda:self.t)
        with self.assertRaises(PermissionError):a.quotes(("NSE:FIXTURE",))
        self.assertFalse(self.transport.calls)
    def test_real_adapter_rejected_before_transport(self):
        r=Rights("kite","kite",frozenset(Use),True)
        a=KiteReadAdapter(self.transport,r,lambda:self.t)
        with self.assertRaises(PermissionError):a.quotes(("NSE:FIXTURE",))
        self.assertFalse(self.transport.calls)
    def test_real_raw_disabled(self):
        grant=ProviderGrant(Rights("kite","kite",frozenset({Use.RESEARCH}),True),True,True,"fictional verification reference",self.t,self.t+timedelta(days=1))
        with self.assertRaises(PermissionError):KiteRawHTTP(grant,"fakekey123","faketoken123",clock=lambda:self.t)
        with self.assertRaises(PermissionError):KiteRawHTTP(replace(grant,automated_use_verified=False),"fakekey123","faketoken123",clock=lambda:self.t,explicit_enable=True)
        with self.assertRaises(PermissionError):grant.authorize(self.t+timedelta(days=2))
    def test_no_credential_repr(self):
        grant=ProviderGrant(Rights("kite","kite",frozenset({Use.RESEARCH}),True),True,True,"fictional verification reference",self.t,self.t+timedelta(days=1))
        with self.assertRaises(PermissionError) as error:KiteRawHTTP(grant,"fakekey123","faketoken123",clock=lambda:self.t,explicit_enable=True)
        self.assertNotIn("faketoken123",str(error.exception))
    def test_readiness_disabled(self):
        self.assertFalse(integration_readiness()["live_alerts"])

class DeliveryTests(unittest.TestCase):
    def test_offline_gate_cannot_be_overridden(self):
        from monstera.delivery import DeliveryGrant,authorize_private_delivery
        from monstera.contracts import Stage
        t=datetime(2026,1,1,tzinfo=timezone.utc)
        r=Rights("approved","vendor",frozenset({Use.DISPLAY,Use.TELEGRAM}),True)
        g=DeliveryGrant("fictional-private-recipient",True,True,(r,),t+timedelta(days=1))
        with self.assertRaises(PermissionError):authorize_private_delivery(g,Stage.NOT_READY,t)
        with self.assertRaises(PermissionError):authorize_private_delivery(g,Stage.VALIDATED,t,kill_switch=False,real_market_calibrated=True,owner_activation=True)
    def test_real_rights_not_implied_by_research(self):
        from monstera.delivery import DeliveryGrant,authorize_private_delivery
        from monstera.contracts import Stage
        t=datetime(2026,1,1,tzinfo=timezone.utc)
        g=DeliveryGrant("fixture",True,True,(Rights("fixture","synthetic",frozenset(Use),True),),t+timedelta(days=1))
        with self.assertRaises(PermissionError):authorize_private_delivery(g,Stage.VALIDATED,t,kill_switch=False,real_market_calibrated=True,owner_activation=True)
