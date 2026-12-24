from dataclasses import replace
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
import json, subprocess, sys, unittest
from monstera.contracts import digest,Horizon
from monstera.trader_risk import ProfileRegistry,Pool,Lot
from monstera.central_risk import demo_inputs,CrisisState,evaluate,FIXTURE_VERSIONS
from monstera.allocation import Policy,Candidate,MODES,allocation,run_fixture
from monstera.scaling import Plan,State,Conditions,preview,confirm_fixture,TEMPLATES


class AllocationScaling(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.reg=ProfileRegistry(self.root/"registry")
        self.pool,self.obs,(self.b,self.s)=demo_inputs(self.reg)
        self.a=replace(self.b,ref="FIXTURE_A_INCREASE",strategy="FIXTURE_A",horizon=Horizon.SWING,
            strategy_sha256=FIXTURE_VERSIONS[("FIXTURE_A",1,Horizon.SWING)],value=D(80),risk=D(6))
        self.b2=replace(self.b,value=D(100),risk=D(10),symbol="FIXTURE_Y")
        self.candidates=(Candidate(self.a,digest(self.obs),80,30),Candidate(self.b2,digest(self.obs),40,90))

    def alloc(self,mode="equal_weight",candidates=None,reductions=None,obs=None,pool=None,now=101,state=None):
        p=Policy(mode)
        return allocation(self.reg,pool or self.pool,obs or self.obs,now,state or CrisisState(),
            self.candidates if candidates is None else candidates,(self.s,) if reductions is None else reductions,p,p.sha256)

    def test_four_policies_different_and_conserve(self):
        out=run_fixture(self.root/"cli")
        self.assertEqual(set(out),set(MODES))
        self.assertEqual(len({tuple(x["allocated_fixture"] for x in v["candidates"]) for v in out.values()}),4)
        for r in out.values():
            self.assertLessEqual(r["gross_increase"]+r["conservative_fee_reserve"],D("100.04"))
            self.assertFalse(r["live_approved"]);self.assertFalse(r["actual_allocation_created"])
            self.assertEqual(r["orders"],[]);self.assertEqual(r["fills"],[])
            for c in r["candidates"]:self.assertEqual(c["requested"],c["allocated_fixture"]+c["unallocated"])
            self.assertEqual(r["gross_increase"],sum(x["allocated_fixture"] for x in r["candidates"]))

    def test_permutation_is_identical(self):
        self.assertEqual(self.alloc(),self.alloc(candidates=tuple(reversed(self.candidates))))

    def test_partial_capacity_cannot_bypass_risk(self):
        high=replace(self.candidates[0],intent=replace(self.a,value=D(120),risk=D(120)))
        r=self.alloc(candidates=(high,),reductions=())
        self.assertGreater(r["gross_increase"],0)
        self.assertLess(r["gross_increase"],D(12))
        self.assertLessEqual(r["candidates"][0]["risk"],D(12))
        self.assertTrue(r["central"]["accepted_fixture_intents"])

    def test_no_sell_financing(self):
        one=Pool(D(120),D(1000),tuple(Lot(f"FIXTURE_L_{n}",f"FIXTURE_S_{n}",f"FIXTURE_SEC_{n}",
            f"FIXTURE_G_{n}",f"FIXTURE_ST_{n}",1,Horizon.INTRADAY if n%2 else Horizon.SWING,D(88),D(1),D(50000))
            for n in range(10)))
        obs=replace(self.obs,pool_sha256=digest(one))
        c=replace(self.candidates[0],observation_sha256=digest(obs),intent=replace(self.a,observation_sha256=digest(obs)))
        r=self.alloc(candidates=(c,),reductions=(),obs=obs,pool=one)
        self.assertEqual(r["gross_increase"],0)

    def test_crisis_and_bad_data_veto_all_increases(self):
        for obs in (replace(self.obs,broad_loss=D(".08")),replace(self.obs,reconciled=False)):
            c=tuple(replace(x,observation_sha256=digest(obs),intent=replace(x.intent,observation_sha256=digest(obs))) for x in self.candidates)
            r=self.alloc(candidates=c,reductions=(),obs=obs)
            self.assertEqual(r["gross_increase"],0)
            self.assertEqual(len(r["candidates"]),2)

    def test_recovery_restricts_budget(self):
        r=self.alloc(state=CrisisState(98,"restricted"))
        self.assertLessEqual(r["gross_increase"],D(50))
        self.assertEqual(r["central"]["crisis"].phase,"restricted")

    def test_duplicate_sleeve_and_policy_mismatch(self):
        p=Policy("equal_weight")
        with self.assertRaises(ValueError):allocation(self.reg,self.pool,self.obs,101,CrisisState(),self.candidates,(),p,"0"*64)
        with self.assertRaises(ValueError):self.alloc(candidates=(self.candidates[0],replace(self.candidates[0],intent=replace(self.a,ref="FIXTURE_DUP"))))
        with self.assertRaises(ValueError):Policy("equal_weight",version=2)
        with self.assertRaises(ValueError):Candidate(self.a,"0"*64,50,50)

    def test_protection_and_wrong_versions_preserved(self):
        r=self.alloc(reductions=(replace(self.s,protective=True),))
        self.assertEqual(r["candidates"][0]["allocated_fixture"],0)
        self.assertIn("protective_reduction_priority",r["candidates"][0]["reasons"])
        bad=replace(self.candidates[0],intent=replace(self.a,version=2))
        r=self.alloc(candidates=(bad,),reductions=())
        self.assertEqual(r["gross_increase"],0)
        self.assertIn("unknown_fixture_strategy_version",r["candidates"][0]["reasons"])

    def plan(self,template="conditional",intent=None,total=D(60)):
        i=intent or self.b
        return Plan("FIXTURE_PLAN",i.strategy,i.version,i.horizon,i.strategy_sha256,
            i.profile_sha256,i.symbol,template,total,i.lot_id)

    def cond(self,obs=None,**kw):
        args=dict(thesis_valid=True,market_ok=True,trigger_met=True,price_relation="flat",profit_positive=True)
        args.update(kw)
        return Conditions(digest(obs or self.obs),**args)

    def test_plan_caps_sum_and_no_averaging_down_template(self):
        for template in TEMPLATES:
            p=self.plan(template,self.s if template in ("staged_exit","profit_booking","trailing_exit") else self.b,D("50.03"))
            self.assertEqual(sum(p.caps()),p.total)
        with self.assertRaises(ValueError):self.plan("average_down")
        with self.assertRaises(ValueError):self.plan(total=D(".03"))

    def test_partial_confirmation_no_implied_fill_and_replay(self):
        p=self.plan();state=State(p.sha256)
        q=preview(p,state,self.b,self.pool,self.obs,101,self.cond())
        self.assertEqual(q["proposed"].value,D(24));self.assertEqual(q["fills"],[])
        central=evaluate(self.reg,self.pool,self.obs,101,CrisisState(),(q["proposed"],))
        s=confirm_fixture(p,state,q,central,"FIXTURE_RECEIPT",D(12))
        self.assertEqual((s.stage,s.consumed),(0,D(12)));self.assertEqual(state.consumed,0)
        with self.assertRaises(ValueError):confirm_fixture(p,s,q,central,"FIXTURE_RECEIPT",D(1))
        with self.assertRaises(ValueError):confirm_fixture(p,state,q,central,"FIXTURE_TOO_MUCH",D(25))
        self.assertIn("replayed_observation",preview(p,s,self.b,self.pool,self.obs,101,self.cond())["reasons"])

    def test_no_confirmation_of_netted_amount(self):
        p=self.plan();state=State(p.sha256)
        q=preview(p,state,self.b,self.pool,self.obs,101,self.cond())
        central=evaluate(self.reg,self.pool,self.obs,101,CrisisState(),(q["proposed"],self.s))
        self.assertEqual(central["conflicts"][0]["offset"],D(20))
        with self.assertRaises(ValueError):confirm_fixture(p,state,q,central,"FIXTURE_NETTED",D(5))
        s=confirm_fixture(p,state,q,central,"FIXTURE_VALID",D(4))
        self.assertEqual(s.consumed,4)

    def test_entry_conditions_stale_and_loss_recovery(self):
        p=self.plan();st=State(p.sha256)
        for cond,reason in ((self.cond(loss_recovery=True),"loss_recovery_forbidden"),(self.cond(thesis_valid=False),"entry_conditions_failed")):
            x=preview(p,st,self.b,self.pool,self.obs,101,cond)
            self.assertIn(reason,x["reasons"]);self.assertIsNone(x["proposed"])
        self.assertIsNone(preview(p,st,self.b,self.pool,self.obs,170,self.cond())["proposed"])

    def test_add_requires_prior_holding_and_no_down(self):
        p=self.plan();st=State(p.sha256,1,D(0),90,("FIXTURE_FIRST",))
        x=preview(p,st,self.b,self.pool,self.obs,101,self.cond(price_relation="down"))
        self.assertIn("averaging_down_unvalidated",x["reasons"]);self.assertIn("no_prior_attributed_holding",x["reasons"])
        holding=Lot("FIXTURE_B_HELD",self.b.symbol,self.b.sector,self.b.group,self.b.strategy,self.b.version,self.b.horizon,D(24),D(1),self.b.adv)
        pool=Pool(self.pool.cash-D(24),self.pool.peak_nav,self.pool.lots+(holding,))
        obs=replace(self.obs,pool_sha256=digest(pool))
        i=replace(self.b,observation_sha256=digest(obs))
        x=preview(p,st,i,pool,obs,101,self.cond(obs,price_relation="flat"))
        self.assertEqual(x["proposed"].value,D(18))
        st=replace(st,stage=2)
        self.assertIn("average_up_requires_rising_price",preview(p,st,i,pool,obs,101,self.cond(obs))["reasons"])
        self.assertIsNotNone(preview(p,st,i,pool,obs,101,self.cond(obs,price_relation="up"))["proposed"])

    def test_profit_and_trailing_exit_checks(self):
        p=self.plan("profit_booking",self.s,D(50))
        st=State(p.sha256)
        self.assertIn("profit_not_established",preview(p,st,self.s,self.pool,self.obs,101,self.cond(profit_positive=False))["reasons"])
        self.assertEqual(preview(p,st,self.s,self.pool,self.obs,101,self.cond())["proposed"].value,D(20))
        p=self.plan("trailing_exit",self.s,D(50));st=State(p.sha256)
        self.assertIn("trailing_exit_requires_protection",preview(p,st,self.s,self.pool,self.obs,101,self.cond())["reasons"])
        self.assertIsNotNone(preview(p,st,replace(self.s,protective=True),self.pool,self.obs,101,self.cond())["proposed"])

    def test_tamper_or_changed_policy_snapshot_rejected(self):
        p=self.plan();state=State(p.sha256)
        q=preview(p,state,self.b,self.pool,self.obs,101,self.cond())
        central=evaluate(self.reg,self.pool,self.obs,101,CrisisState(),(q["proposed"],))
        broken=dict(q,stage=1)
        with self.assertRaises(ValueError):confirm_fixture(p,state,broken,central,"FIXTURE_TAMPER",D(2))
        with self.assertRaises(ValueError):confirm_fixture(p,state,q,dict(central,profile_sha256="0"*64),"FIXTURE_WRONG",D(2))

    def test_completed_tranche_moves_once(self):
        p=self.plan();st=State(p.sha256)
        q=preview(p,st,self.b,self.pool,self.obs,101,self.cond())
        central=evaluate(self.reg,self.pool,self.obs,101,CrisisState(),(q["proposed"],))
        s=confirm_fixture(p,st,q,central,"FIXTURE_FULL",D(24))
        self.assertEqual((s.stage,s.consumed),(1,D(0)))
        self.assertIsNone(preview(p,s,self.b,self.pool,self.obs,101,self.cond())["proposed"])

    def test_cli_both_entry_points(self):
        for cmd in ("allocation-fixture","scaling-fixture"):
            out=subprocess.check_output([sys.executable,"-m","monstera.cli",cmd,"--state-dir",str(self.root/cmd)])
            self.assertIsInstance(json.loads(out),dict)
