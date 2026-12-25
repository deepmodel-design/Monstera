"""Verified funnel counts and independently reconciled fictional MIS."""
import unittest,io,csv
from decimal import Decimal as D
from tempfile import TemporaryDirectory
from threading import Thread,Event
from unittest.mock import patch
from monstera.runner import League,PROFILES,ACTIVE
from monstera.reporting import (get_funnel,summarize_funnel,mis_report,mis_csv,LiveFunnel,
                                 TOL,STAGES,candidate_key)

class ReportingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=TemporaryDirectory();cls.league=League(cls.tmp.name)
        for _ in range(4):cls.league.tick()
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def test_actual_funnel_counts_and_drilldown(self):
        for p in ACTIVE:
            f=get_funnel(self.league,p,2);self.assertTrue(f["committed"])
            self.assertEqual(f["gates"][0]["unique_stock_count"],4)
            self.assertEqual(len(f["candidates"]),4)
            counts=[s["candidate_count"] for s in f["gates"]]
            self.assertEqual(counts,sorted(counts,reverse=True))
            s=self.league.history(p,2)["result"]["scans"]
            self.assertEqual(sum(len(c["events"]) for c in f["candidates"]),sum(len(x["events"]) for x in s))
            self.assertLessEqual(f["gates"][-1]["candidate_count"],len(s))
            self.assertFalse(f["actual_market"])
    def test_veto_count_not_faked(self):
        f=get_funnel(self.league,"bheema",2)
        actual=sum(any(e["agent"]=="committee" and e["status"]=="complete" for e in c["events"]) for c in f["candidates"])
        self.assertEqual(f["gates"][-1]["candidate_count"],actual)
        self.assertTrue(any(c["first_nonpass"] for c in f["candidates"]))
    def test_daily_total_and_filtered_contribution(self):
        m=mis_report(self.league,"bheema",1,4)
        self.assertTrue(m["reconciled"]);self.assertFalse(m["actual_market"])
        self.assertLessEqual(abs(m["closing_nav"]-m["opening_nav"]-m["totals"]["net_pnl"]),TOL)
        for row in m["daily"]:
            self.assertLessEqual(abs(row["portfolio_nav_change"]-row["net_pnl"]),TOL)
            self.assertLessEqual(abs(row["reconciliation_residual"]),TOL)
        self.assertEqual(len(m["daily"]),4)
        self.assertTrue(m["trades"]);self.assertTrue(m["positions"])
        model=m["trades"][0]["model_id"];h=m["trades"][0]["horizon"]
        filt=mis_report(self.league,"bheema",1,4,horizon=h,model=model)
        self.assertEqual(filt["closing_nav"],m["closing_nav"])
        self.assertTrue(all(t["horizon"]==h and t["model_id"]==model for t in filt["trades"]))
        self.assertLessEqual(abs(sum(x["net_pnl"] for x in filt["breakdown"])-filt["selected_totals"]["net_pnl"]),TOL)
        mid=mis_report(self.league,"bheema",3,4)
        self.assertEqual(mid["opening_nav"],m["daily"][1]["closing_nav"])
    def test_fixture_date_range(self):
        m=mis_report(self.league,"bheema",1,4)
        a,b=m["daily"][1]["fixture_day"],m["daily"][2]["fixture_day"]
        date_range=mis_report(self.league,"bheema",from_date=a,to_date=b)
        self.assertEqual((date_range["start"],date_range["end"]),(2,3))
        self.assertEqual(date_range["daily"],mis_report(self.league,"bheema",2,3)["daily"])
        self.assertFalse(mis_report(self.league,"bheema",from_date="2090-01-01")["reconciled"])
        with self.assertRaises(ValueError):mis_report(self.league,"bheema",2,3,from_date=a)
    def test_passive_benchmark_only(self):
        m=mis_report(self.league,"vidura",1,4)
        self.assertTrue(m["reconciled"]);self.assertFalse(m["trades"]);self.assertFalse(m["positions"])
        self.assertEqual(m["totals"]["net_pnl"],m["closing_nav"]-m["opening_nav"])
        self.assertIsNone(m["daily"][0]["realized"])
        with self.assertRaises(ValueError):mis_report(self.league,"vidura",1,4,horizon="swing")
    def test_csv_fictional_and_numeric(self):
        m=mis_report(self.league,"bheema",1,4)
        for kind in ("daily","trades","breakdown","positions"):
            data=list(csv.DictReader(io.StringIO(mis_csv(m,kind))))
            self.assertEqual(len(data),len(m[kind]))
            self.assertTrue(all(r["data_mode"]=="FICTIONAL_NOT_READY" for r in data))
        self.assertIn("'=cmd",mis_csv({"actual_market":False,"trades":[{"symbol":"=cmd"}]},"trades"))
        with self.assertRaises(PermissionError):mis_csv({"actual_market":True},"daily")
    def test_invalid_range_and_passive_funnel(self):
        with self.assertRaises(LookupError):mis_report(self.league,"bheema",1,5)
        with self.assertRaises(ValueError):get_funnel(self.league,"vidura",1)
        with self.assertRaises(LookupError):get_funnel(self.league,"bheema",5)
    def test_disabled_horizon_retains_universe(self):
        with TemporaryDirectory() as d:
            l=League(d);l.set_control({"horizon":"swing","enabled":False});l.tick()
            f=get_funnel(l,"bheema",1)
            self.assertEqual(f["gates"][0]["candidate_count"],4)
            self.assertEqual(f["gates"][1]["candidate_count"],3)
            c=next(x for x in f["candidates"] if x["horizon"]=="swing")
            self.assertEqual(c["state"],"disabled");self.assertFalse(c["events"])
    def test_partial_never_appears_as_completed_mis(self):
        with TemporaryDirectory() as d:
            l=League(d)
            with self.assertRaises(RuntimeError):l.tick(fail_after=2)
            f=get_funnel(l,"bheema","live");self.assertFalse(f["committed"]);self.assertEqual(f["status"],"interrupted_or_stale")
            self.assertFalse(mis_report(l,"bheema")["reconciled"])
            self.assertEqual(l.tick()["completed"],1)
            self.assertTrue(get_funnel(l,"bheema","latest")["committed"])
            self.assertTrue(mis_report(l,"bheema")["reconciled"])
    def test_live_callback_with_real_partial_agent_event(self):
        with TemporaryDirectory() as d:
            l=League(d);observed=Event();release=Event();errors=[]
            old=LiveFunnel.observe
            def slow(self,p,h,kind,payload):
                old(self,p,h,kind,payload)
                if p=="bheema" and kind=="event" and not observed.is_set():
                    observed.set();release.wait(10)
            def run():
                try:l.tick()
                except BaseException as e:errors.append(e)
            with patch.object(LiveFunnel,"observe",slow):
                t=Thread(target=run);t.start()
                try:
                    self.assertTrue(observed.wait(10))
                    f=get_funnel(l,"bheema","live")
                    self.assertFalse(f["committed"]);self.assertEqual(f["status"],"processing")
                    self.assertEqual(sum(len(c["events"]) for c in f["candidates"]),1)
                    self.assertEqual(f["gates"][2]["evaluated"],0)
                finally:release.set();t.join(30)
            self.assertFalse(errors);self.assertFalse(t.is_alive())
            self.assertTrue(get_funnel(l,"bheema","live")["committed"])

class FunnelContractTests(unittest.TestCase):
    def test_unique_stock_and_candidate_counts_differ_when_horizons_overlap(self):
        m=[]
        for h in ("swing","long_term"):
            i="INE000F01001";m.append({"key":candidate_key(i,h),"isin":i,"symbol":"FIXTURE","sector":"Synthetic","horizon":h,"enabled":True,"source":"synthetic"})
        tr={x["key"]:{"state":"pending","events":[]} for x in m}
        f=summarize_funnel(m,tr,"bheema")
        self.assertEqual(f["gates"][0]["unique_stock_count"],1);self.assertEqual(f["gates"][0]["candidate_count"],2)
        self.assertEqual(f["gates"][2]["candidate_count"],0)
        with self.assertRaises(ValueError):summarize_funnel(m,{m[0]["key"]:tr[m[0]["key"]]},"bheema")
if __name__=="__main__":unittest.main()
