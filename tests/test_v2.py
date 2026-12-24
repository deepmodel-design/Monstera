import unittest,tempfile,sqlite3,json,pathlib,subprocess,sys,shutil
from dataclasses import replace,FrozenInstanceError
from datetime import timedelta,datetime
from decimal import Decimal as D
from monstera.demo import config,sample,NOW,run
from monstera.contracts import *
from monstera.profiles import *
from monstera.state import ProfileState,Snapshot,Holding
from monstera.decision import *
from monstera.access import *

class LeagueTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.tmp.name);self.states=[]
        self.cfg=config()
    def tearDown(self):
        for s in self.states:
            try:s.close()
            except Exception:pass
        self.tmp.cleanup()
    def state(self,p="bheema",cfg=None,root=None):
        s=ProfileState(root or self.root,cfg or self.cfg,p);self.states.append(s); return s
    def case(self,st=None,**kw):
        st=st or self.state()
        args=dict(zip(("envelope","quote","liquidity","cost","now","rights","reports"),sample(st.profile.id,st.snapshot.at)))
        args.update(kw);args["state"]=st
        return evaluate(**args)
    def change_idea(self,st=None,**kw):
        st=st or self.state()
        i,q,l,c,n,r,rs=sample(st.profile.id,st.snapshot.at)
        i=replace(i,idea=replace(i.idea,**kw))
        return self.case(st,envelope=i,reports=tuple(replace(x,idea_id=i.id) for x in rs))
    def mark(self,s,cash,at=None,holdings=()):
        s.record(Snapshot(s.profile.id,at or s.snapshot.at+timedelta(seconds=1),D(cash),holdings,True))
    def holding(self,isin="INE000A01002",sector="Synthetic",horizon=Horizon.LONG,quantity=100,mark="100",risk="0"):
        return Holding(isin,sector,horizon,quantity,D(mark),D(risk))
    def test_equal_capital_start(self):
        ss=[self.state(p.id) for p in self.cfg.profiles]
        self.assertEqual({x.snapshot.nav for x in ss},{D("1000000")})
        self.assertEqual({x.snapshot.at for x in ss},{NOW})
    def test_exact_profiles(self):
        self.assertEqual([(p.id,p.limits.risk_trade,p.limits.drawdown,p.limits.stock_cap) for p in presets() if not p.passive],[
            ("bheema",D(".02"),D(".35"),D(".20")),("arjuna",D(".015"),D(".25"),D(".15")),("bhisma",D(".01"),D(".18"),D(".10")),("yudhishtir",D(".005"),D(".10"),D(".07"))])
    def test_distinct_strategy_ids(self):self.assertEqual(len({p.strategy for p in presets()}),5)
    def test_default_config(self):
        c=load_config("config/default.json")
        self.assertTrue(c.kill_switch);self.assertFalse(c.live_alerts);self.assertIsNone(c.actual_capital);self.assertIsNone(c.virtual_capital);self.assertFalse(c.limits_confirmed)
        self.assertEqual(c.liquidity_median_value,D("50000000"));self.assertEqual(c.liquidity_adv_fraction,D(".01"));self.assertEqual(c.liquidity_months,6)
    def test_live_or_order_config_rejected(self):
        p=self.root/"c.json"
        for k in ("live_alerts","allow_orders","leverage","fno"):
            p.write_text(json.dumps({k:True}))
            with self.assertRaises(ValueError):load_config(p)
    def test_add_profile(self):
        x=replace(presets()[0],id="nakula",strategy="new")
        c=replace(self.cfg,profiles=self.cfg.profiles+(x,))
        self.assertEqual(self.state("nakula",c).snapshot.nav,D("1000000"))
    def test_duplicate_profile(self):
        with self.assertRaises(ValueError):replace(self.cfg,profiles=self.cfg.profiles+(presets()[0],))
    def test_allocation_sum(self):
        with self.assertRaises(ValueError):replace(self.cfg,time_allocations=((Horizon.SWING,D(1)),))
    def test_disabled_zero_alloc(self):
        with self.assertRaises(ValueError):replace(self.cfg,enabled_paper_horizons=frozenset({Horizon.INTRADAY}))
    def test_no_initialization_without_start(self):
        with self.assertRaises(ValueError):replace(self.cfg,start=None)
    def test_limits_invalid(self):
        with self.assertRaises(ValueError):replace(presets()[0].limits,risk_trade=D(".8"))
    def test_different_size_research_only(self):
        sizes=[]
        for p in self.cfg.profiles[:-1]:
            r=self.case(self.state(p.id))
            self.assertEqual(r.disposition,Decision.RESEARCH);self.assertEqual(r.readiness,Stage.NOT_READY)
            self.assertLessEqual(r.modeled_risk,p.limits.risk_trade*D("1000000"));sizes.append(r.quantity)
        self.assertEqual(sizes,[1976,1482,988,531])
    def test_vidura_reject(self):self.assertEqual(self.case(self.state("vidura")).quantity,0)
    def test_no_profile_contamination(self):
        a=self.state();b=self.state("arjuna");self.mark(a,"640000")
        self.assertTrue(a.drawdown_locked);self.assertFalse(b.drawdown_locked);self.assertEqual(b.snapshot.cash,D("1000000"))
        self.assertEqual(self.case(a).quantity,0);self.assertGreater(self.case(b).quantity,0)
    def test_foreign_snapshot(self):
        s=self.state()
        with self.assertRaises(ValueError):s.record(Snapshot("arjuna",NOW+timedelta(seconds=1),D("900000"),(),True))
    def test_cross_profile_idea(self):
        s=self.state();i,*_=sample("arjuna")
        self.assertIn("foreign profile",self.case(s,envelope=i).reasons)
    def test_cross_profile_report(self):
        s=self.state();rs=sample()[-1]
        self.assertIn("cross-profile report or wrong idea",self.case(s,reports=(replace(rs[0],profile="arjuna"),)+rs[1:]).reasons)
    def test_cross_profile_model(self):
        self.assertIn("foreign or missing model namespace",self.change_idea(model_id="arjuna:baseline").reasons)
    def test_agent_missing(self):self.assertEqual(self.case(reports=sample()[-1][1:]).quantity,0)
    def test_agent_duplicate(self):
        rs=sample()[-1];self.assertEqual(self.case(reports=rs[:-1]+rs[:1]).quantity,0)
    def test_bear_veto(self):
        rs=tuple(replace(x,report=replace(x.report,supports=False)) if x.report.agent==Agent.BEAR else x for x in sample()[-1])
        self.assertEqual(self.case(reports=rs).quantity,0)
    def test_model_self_attestation(self):
        r=self.change_idea(model_stage=Stage.VALIDATED)
        self.assertEqual(r.readiness,Stage.NOT_READY);self.assertEqual(r.disposition,Decision.RESEARCH)
    def test_profile_locks_persist(self):
        s=self.state("yudhishtir");self.mark(s,"890000");self.mark(s,"970000")
        self.assertTrue(s.drawdown_locked);s.close()
        r=self.state("yudhishtir");self.assertTrue(r.drawdown_locked);self.assertEqual(r.peak,D("1000000"))
        r.review_drawdown("synthetic-review",at=r.snapshot.at);self.assertFalse(r.drawdown_locked);self.assertTrue(r.day_locked)
    def test_review_cannot_reset_ongoing_maxfall(self):
        s=self.state("yudhishtir");self.mark(s,"880000")
        s.review_drawdown("synthetic review",at=s.snapshot.at);self.assertTrue(s.drawdown_locked)
    def test_daily_reset_but_weekly_remains(self):
        s=self.state("yudhishtir");self.mark(s,"970000")
        self.assertTrue(s.day_locked);self.assertTrue(s.week_locked)
        self.mark(s,"970000",NOW+timedelta(days=1))
        self.assertFalse(s.day_locked);self.assertTrue(s.week_locked)
        self.mark(s,"970000",NOW+timedelta(days=4))
        self.assertFalse(s.week_locked)
    def test_intraday_recovery_does_not_clear_lock(self):
        s=self.state("yudhishtir");self.mark(s,"980000");self.mark(s,"1000000")
        self.assertTrue(s.day_locked)
    def test_kill_switch_default(self):
        s=self.state(cfg=replace(self.cfg,kill_switch=True))
        self.assertIn("alert kill switch engaged",self.case(s).reasons)
    def test_persist_halt(self):
        s=self.state();s.halt("operator emergency");s.close();r=self.state()
        self.assertIn("alert kill switch engaged",self.case(r).reasons)
    def test_limits_pending(self):
        s=self.state(cfg=replace(self.cfg,limits_confirmed=False));r=self.case(s)
        self.assertEqual(r.quantity,0);self.assertEqual(r.disposition,Decision.RESEARCH)
    def test_horizon_disabled(self):
        s=self.state(cfg=replace(self.cfg,enabled_paper_horizons=frozenset({Horizon.LONG})))
        self.assertEqual(self.case(s).quantity,0)
    def test_restrictions(self):
        s=self.state();i=sample()[0].idea
        for x in ("ASM","GSM","SME","T2T","ESM","SUSPENDED"):
            r=self.change_idea(s,instrument=replace(i.instrument,restrictions=frozenset({x})))
            self.assertEqual(r.quantity,0,x)
    def test_delisted_and_unknown(self):
        s=self.state();inst=sample()[0].idea.instrument
        for kw in ({"listed":False},{"mainboard":False},{"liquid":False},{"eligibility_verified":False},{"series":"BE"}):self.assertEqual(self.change_idea(s,instrument=replace(inst,**kw)).quantity,0)
    def test_liquidity_floor(self):
        self.assertEqual(self.case(liquidity=replace(sample()[2],median_value=D("49999999"))).quantity,0)
    def test_liquidity_exact_floor(self):
        self.assertGreater(self.case(liquidity=replace(sample()[2],median_value=D("50000000"))).quantity,0)
    def test_liquidity_wrong_window(self):
        self.assertEqual(self.case(liquidity=replace(sample()[2],months=5)).quantity,0)
    def test_liquidity_unverified(self):self.assertEqual(self.case(liquidity=replace(sample()[2],verified=False)).quantity,0)
    def test_adv_strict(self):
        # Exact boundary: 99 shares * 101.2 + 10 = 10028.8; 1% of 1002880.
        l=replace(sample()[2],mean_value=D("1002880"))
        r=self.case(liquidity=l)
        self.assertEqual(r.quantity,98);self.assertLess(D(r.quantity)*D("101.2")+10,l.mean_value*D(".01"))
    def test_stale_quote(self):self.assertEqual(self.case(now=NOW+timedelta(seconds=121)).quantity,0)
    def test_future_quote(self):self.assertEqual(self.case(now=NOW-timedelta(seconds=1)).quantity,0)
    def test_quote_wrong_identity(self):self.assertEqual(self.case(quote=replace(sample()[1],isin="INE999A01001")).quantity,0)
    def test_stale_portfolio(self):
        s=self.state();i,q,l,c,n,r,rs=sample(at=NOW+timedelta(seconds=121))
        self.assertIn("stale/unverified portfolio",self.case(s,envelope=i,quote=q,liquidity=l,cost=c,now=n,rights=r,reports=rs).reasons)
    def test_rights(self):self.assertEqual(self.case(rights={}).quantity,0)
    def test_future_evidence(self):
        s=self.state();i,q,l,c,n,r,rs=sample()
        e=replace(q.evidence,available_at=NOW+timedelta(seconds=1),retrieved_at=NOW+timedelta(seconds=1))
        ni=replace(i,idea=replace(i.idea,evidence=(e,)))
        rr=tuple(replace(x,idea_id=ni.id,report=replace(x.report,evidence=(e,))) for x in rs)
        self.assertIn("future evidence / unverified rights",self.case(s,envelope=ni,quote=replace(q,evidence=e),reports=rr).reasons)
    def test_unlinked_report_evidence(self):
        rs=sample()[-1]; r=rs[0]
        other=replace(r.report.evidence[0],content_sha256="b"*64)
        self.assertIn("report evidence missing/future",self.case(reports=(replace(r,report=replace(r.report,evidence=(other,))),)+rs[1:]).reasons)
    def test_expired_idea(self):
        self.assertIn("inactive idea",self.case(now=NOW+timedelta(hours=1)).reasons)
    def test_liquidity_stale(self):
        self.assertEqual(self.case(liquidity=replace(sample()[2],at=NOW-timedelta(days=2))).quantity,0)
    def test_unverified_snapshot(self):
        s=self.state()
        with self.assertRaises(ValueError):s.record(Snapshot("bheema",NOW+timedelta(seconds=1),D("1000000"),(),False))
    def test_held_entry(self):
        s=self.state();self.mark(s,"990000",holdings=(self.holding(isin="INE000A01001",horizon=Horizon.SWING),))
        self.assertIn("entry cannot silently average",self.case(s).reasons)
    def test_active_profile_cannot_change_to_passive(self):
        with self.assertRaises(ValueError):replace(self.cfg,profiles=(replace(presets()[0],passive=True,limits=None),)+presets()[1:])
    def test_no_real_evidence(self):
        s=self.state();i,q,l,c,n,r,rs=sample()
        e=replace(q.evidence,synthetic=False,url="https://example.org/data")
        ni=replace(i,idea=replace(i.idea,evidence=(e,)))
        rr=tuple(replace(x,idea_id=ni.id,report=replace(x.report,evidence=(e,))) for x in rs)
        self.assertIn("real data not enabled in Module 1",self.case(s,envelope=ni,quote=replace(q,evidence=e),reports=rr).reasons)
    def test_unverified_cost(self):self.assertEqual(self.case(cost=replace(sample()[3],verified=False)).quantity,0)
    def test_no_average_down(self):self.assertEqual(self.change_idea(action=Action.AVERAGE_DOWN).quantity,0)
    def test_no_average_up_without_basis(self):self.assertEqual(self.change_idea(action=Action.AVERAGE_UP).quantity,0)
    def test_no_exit_claim(self):self.assertEqual(self.change_idea(action=Action.EXIT).quantity,0)
    def test_no_position_migration(self):
        s=self.state();h=self.holding(horizon=Horizon.SWING);self.mark(s,"990000",holdings=(h,))
        with self.assertRaises(ValueError):self.mark(s,"990000",holdings=(replace(h,horizon=Horizon.LONG),))
    def test_sector_cap(self):
        s=self.state();self.mark(s,"650000",holdings=(self.holding(quantity=3500),))
        self.assertEqual(self.case(s).quantity,0)
    def test_open_risk_cap(self):
        s=self.state();self.mark(s,"990000",holdings=(self.holding(risk="60000"),))
        self.assertEqual(self.case(s).quantity,0)
    def test_position_count_cap(self):
        s=self.state();hs=tuple(self.holding(isin=f"INE000A{i:05d}",sector="Other",quantity=1) for i in range(8))
        self.mark(s,"999200",holdings=hs);self.assertIn("position count cap",self.case(s).reasons)
    def test_horizon_budget(self):
        s=self.state();self.mark(s,"800000",holdings=(self.holding(horizon=Horizon.SWING,quantity=2000,sector="Other"),))
        self.assertEqual(self.case(s).quantity,0)
    def test_cash_cap(self):
        s=self.state();self.mark(s,"100",holdings=(self.holding(quantity=9999,sector="Other"),))
        self.assertEqual(self.case(s).quantity,0)
    def test_duplicate_assessment(self):
        s=self.state();r=self.case(s);s.record_assessment(r.idea_id,r)
        with self.assertRaises(ValueError):s.record_assessment(r.idea_id,r)
    def test_foreign_assessment(self):
        s=self.state();b=self.state("arjuna");r=self.case(b)
        with self.assertRaises(ValueError):s.record_assessment(r.idea_id,r)
    def test_stale_writer(self):
        a=self.state();b=self.state();self.mark(a,"990000")
        with self.assertRaises(ValueError):self.mark(b,"980000")
        self.assertIn("stale or corrupt profile journal; reopen",self.case(b).reasons)
    def test_config_change_refused(self):
        self.state()
        with self.assertRaises(ValueError):self.state(cfg=replace(self.cfg,kill_switch=True))
    def test_tampered_history(self):
        s=self.state();j=s.journal
        with self.assertRaises(sqlite3.DatabaseError):j.db.execute("UPDATE journal SET payload='bad' WHERE seq=1")
        j.db.rollback();j.db.execute("DROP TRIGGER journal_no_update");j.db.execute("UPDATE journal SET payload='bad' WHERE seq=1");j.db.commit()
        self.assertFalse(j.verify())
        with self.assertRaises(ValueError):self.state()
    def test_no_cross_profile_db(self):
        self.state().close();shutil.copyfile(self.root/"bheema.sqlite3",self.root/"arjuna.sqlite3")
        with self.assertRaises(ValueError):self.state("arjuna")
    def test_immutable_idea(self):
        with self.assertRaises(FrozenInstanceError):sample()[0].profile="arjuna"
    def test_invalid_number(self):
        with self.assertRaises(ValueError):replace(sample()[1],last=D("NaN"))
    def test_naive_timestamp(self):
        with self.assertRaises(ValueError):replace(sample()[1],at=datetime(2026,12,24))
    def test_probability_contract(self):
        with self.assertRaises(ValueError):Probability(D("1.01"),10,"id",NOW)
    def test_readonly(self):
        a=Rights("t","mock",frozenset({Use.RESEARCH}),True)
        ReadOnlyPolicy.authorize("GET","https://api.kite.trade/instruments/NSE",a)
        for m,p in (("POST","/quote"),("GET","/orders"),("PUT","/orders/1"),("DELETE","/orders/1"),("GET","/portfolio/holdings"),("GET","/session/token"),("GET","/quote/../orders"),("GET","/%6frders"),("GET","/quote?api_key=secret")):
            with self.assertRaises(PermissionError):ReadOnlyPolicy.authorize(m,"https://api.kite.trade"+p,a)
        with self.assertRaises(PermissionError):ReadOnlyPolicy.authorize("GET","https://api.kite.trade@evil.org/quote",a)
        with self.assertRaises(PermissionError):ReadOnlyPolicy.authorize("GET","https://api.kite.trade/quote",a,Use.TELEGRAM)
    def test_cli(self):
        def cli(*args):return subprocess.run([sys.executable,"-m","monstera.cli",*args],capture_output=True,text=True,check=True).stdout
        self.assertFalse(json.loads(cli("check-config","config/default.json"))["live_alerts"])
        x=json.loads(cli("demo","--state-dir",str(self.root)))
        self.assertEqual(len(x["profiles"]),5);self.assertEqual(cli("verify-journal",str(self.root/"bheema.sqlite3")).strip(),"VALID")

if __name__=="__main__":unittest.main()
