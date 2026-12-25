from dataclasses import replace
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest,json,subprocess,sys

from monstera.contracts import digest,Horizon
from monstera.trader_risk import ProfileRegistry,proposal,fixture_answers
from monstera.central_risk import Intent,Observation,FIXTURE_VERSIONS
from monstera.scaling import Plan,Conditions
from monstera.allocation import Candidate,Policy
from monstera.reconciliation import Ledger,Fill
from monstera.journal import Journal

class DurableScaleAllocation(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.l=Ledger(self.root);self.l.init(D(1000))
        self.r=ProfileRegistry(self.root/"profiles")
        p=proposal(fixture_answers(),"very_high")
        self.key=self.r.submit(p);self.r.select_fixture(self.key,1,"FIXTURE_SELECTION")

    def obs(self,t=100,stress=False):
        return Observation(t,digest(self.l.state().snapshot()["pool"]),True,True,D(".08") if stress else D(".01"),D(1),D(".95"))

    def intent(self,obs,ref="FIXTURE_INTENT",strategy="FIXTURE_A",symbol="FIXTURE_X",value=D(40),risk=D(2),direction="increase",lot_id=None):
        h=Horizon.SWING if strategy=="FIXTURE_A" else Horizon.INTRADAY
        return Intent(ref,strategy,1,h,symbol,"FIXTURE_SEC","FIXTURE_GROUP",D(50000),direction,value,risk,self.key,
            FIXTURE_VERSIONS[(strategy,1,h)],digest(obs),obs.at+40,lot_id)

    def plan(self,i,template="conditional",total=D(60),ref="FIXTURE_PLAN"):
        p=Plan(ref,i.strategy,1,i.horizon,i.strategy_sha256,i.profile_sha256,i.symbol,template,total,i.lot_id)
        self.l.register_plan(self.r,p,1)
        return p

    def cond(self,obs,relation="flat"):
        return Conditions(digest(obs),True,True,True,relation,True)

    def fill(self,a,ref,n,at,fee=D(".10")):
        i=a.intent
        return Fill(ref,a.ref,i.symbol,i.strategy,i.version,i.horizon,i.direction,n,a.quote,fee,at)

    def scale(self,plan,i,obs,quote=D(2)):
        return self.l.scale_batch(self.r,plan.sha256,i,obs,obs.at+1,self.cond(obs),{i.symbol:quote})

    def test_confirmed_split_fills_and_restart_same_observation(self):
        obs=self.obs();i=self.intent(obs);p=self.plan(i)
        a,=self.scale(p,i,obs)
        self.assertEqual(a.quantity,12)
        s=self.l.status()["scale"]
        self.assertEqual(s["plans"][0]["state"].consumed,0)
        f=self.fill(a,"FIXTURE_FILL_1",5,102)
        self.l.import_fill(f,103)
        self.l=Ledger(self.root)
        self.assertFalse(self.l.import_fill(f,104))
        self.assertEqual(self.l.status()["scale"]["plans"][0]["state"].consumed,10)
        self.l.import_fill(self.fill(a,"FIXTURE_FILL_2",7,103),105)
        s=self.l.status()["scale"]
        self.assertEqual((s["plans"][0]["state"].stage,s["plans"][0]["state"].consumed),(1,D(0)))
        self.assertTrue(s["links"][a.ref]["closed"]);self.assertEqual(len(s["consumed_fills"]),2)
        self.assertEqual(Ledger(self.root).status(),self.l.status())

    def test_partial_expiry_requires_explicit_closure_and_freshness(self):
        obs=self.obs();i=self.intent(obs);p=self.plan(i)
        a,=self.scale(p,i,obs)
        self.l.import_fill(self.fill(a,"FIXTURE_FILL_1",5,102),103)
        self.l.advance_clock(150)
        obs2=self.obs(151);i2=self.intent(obs2,"FIXTURE_FRESH")
        self.assertIn("unclosed_scale_action",self.l.status()["fixture_gate_reasons"])
        with self.assertRaises(PermissionError):self.scale(p,i2,obs2)
        self.l.close_scale(a.ref,"FIXTURE_CLOSE","FIXTURE_REVIEWED_EXCEPTION",151)
        a2,=self.scale(p,i2,obs2)
        self.assertEqual(a2.quantity,7) # 14 remaining marked value
        self.l.import_fill(self.fill(a2,"FIXTURE_FILL_2",7,153),154)
        self.assertEqual(self.l.status()["scale"]["plans"][0]["state"].stage,1)
        self.l.import_fill(self.fill(a,"FIXTURE_LATE_OLD",1,108),155)
        self.assertIn("FIXTURE_LATE_OLD",self.l.status()["exceptions"])
        self.assertEqual(self.l.status()["scale"]["plans"][0]["state"].stage,1)

    def test_ordinary_batch_cannot_bypass_registered_plan(self):
        obs=self.obs();i=self.intent(obs);p=self.plan(i)
        with self.assertRaises(PermissionError):self.l.batch(self.r,obs,101,(i,),{"FIXTURE_X":D(2)})
        with self.assertRaises(ValueError):self.l.register_plan(self.r,replace(p,ref="FIXTURE_DUP"),2)
        self.assertEqual(self.l.status()["model_actions"],[])

    def test_void_marks_review_and_no_silent_rewind(self):
        obs=self.obs();i=self.intent(obs);p=self.plan(i)
        a,=self.scale(p,i,obs)
        self.l.import_fill(self.fill(a,"FIXTURE_FILL",12,102),103)
        self.l.void("FIXTURE_FILL","FIXTURE_VOID","FIXTURE_MANUAL_CORRECTION",104)
        s=self.l.status()
        self.assertEqual(s["scale"]["plans"][0]["state"].stage,1)
        self.assertTrue(s["scale"]["plans"][0]["review_required"])
        self.assertEqual(s["accounting"]["cash"],1000)
        self.assertIn("scale_plan_review_required",s["fixture_gate_reasons"])
        obs2=self.obs(110)
        with self.assertRaises(PermissionError):self.l.batch(self.r,obs2,111,(self.intent(obs2,"FIXTURE_OTHER",symbol="FIXTURE_Y"),),{"FIXTURE_Y":D(2)})
        self.l.retire_scale(p.sha256,"FIXTURE_RETIRE","FIXTURE_MANUAL_CORRECTION",112)
        self.assertTrue(self.l.status()["scale"]["plans"][0]["retired"])
        self.assertFalse(self.l.status()["scale"]["plans"][0]["review_required"])

    def test_crisis_veto_no_link(self):
        o=self.obs();i=self.intent(o);p=self.plan(i)
        shock=self.obs(100,True);j=self.intent(shock)
        # Scaling itself rejects a fresh shock; empty central cycle persists shock independently.
        with self.assertRaises(PermissionError):self.scale(p,j,shock)
        self.l.batch(self.r,shock,101,(),{})
        self.assertEqual(self.l.status()["crisis"].phase,"paused")
        self.assertEqual(self.l.status()["scale"]["links"],{})

    def test_allocation_batch_recomputed_and_persisted(self):
        obs=self.obs();a=self.intent(obs,value=D(80),risk=D(4))
        b=self.intent(obs,"FIXTURE_OTHER","FIXTURE_B","FIXTURE_Y",D(90),D(5))
        p=Policy("opportunity_based")
        actions=self.l.allocate_batch(self.r,obs,101,(Candidate(a,digest(obs),80,50),Candidate(b,digest(obs),40,50)),(),p,p.sha256,{"FIXTURE_X":D(2),"FIXTURE_Y":D(2)})
        s=self.l.status()
        self.assertEqual(len(actions),2)
        self.assertEqual(len(s["allocation_reports"]),1);self.assertEqual(s["confirmed_fictional_fills"],[])
        self.assertEqual(s["accounting"]["cash"],1000)
        self.assertEqual(Ledger(self.root).status(),s)
        self.assertLessEqual(sum(x.quantity*x.quote for x in actions),D(100))

    def test_scaled_allocation_batch_two_plans_and_whole_units(self):
        obs=self.obs();a=self.intent(obs,value=D(90),risk=D(4))
        b=self.intent(obs,"FIXTURE_OTHER","FIXTURE_B","FIXTURE_Y",D(90),D(5))
        pa=self.plan(a,"single",D(90));pb=self.plan(b,"single",D(90),"FIXTURE_PLAN_B")
        p=Policy("opportunity_based")
        acts=self.l.allocate_scaled_batch(self.r,obs,101,((pa.sha256,a,self.cond(obs),80,50),(pb.sha256,b,self.cond(obs),40,50)),(),p,p.sha256,{"FIXTURE_X":D(2),"FIXTURE_Y":D(2)})
        self.assertEqual(len(acts),2)
        s=self.l.status()
        self.assertEqual(len(s["scale"]["links"]),2)
        self.assertEqual(len(s["allocation_reports"]),1)
        self.assertEqual(s["confirmed_fictional_fills"],[])
        for n,x in enumerate(acts):
            self.l.import_fill(self.fill(x,f"FIXTURE_FILL_{n}",x.quantity,103),104+n)
        s=self.l.status()
        for x in s["scale"]["plans"]:
            self.assertGreater(x["state"].consumed,0)
            self.assertEqual(x["state"].stage,0)
        self.assertEqual(len(s["scale"]["consumed_fills"]),2)
        self.assertEqual(s,Ledger(self.root).status())

    def test_unallocated_original_is_not_reusable(self):
        obs=self.obs();a=self.intent(obs,strategy="FIXTURE_A",value=D(".01"),risk=D(".01"))
        p=Policy("equal_weight")
        # accepted by central but too tiny for price 2; original reference remains consumed.
        acts=self.l.allocate_batch(self.r,obs,101,(Candidate(a,digest(obs),80,50),),(),p,p.sha256,{"FIXTURE_X":D(2)})
        self.assertEqual(acts,())
        o=self.obs(105);new=replace(a,observation_sha256=digest(o),expires=145)
        with self.assertRaises(ValueError):self.l.allocate_batch(self.r,o,106,(Candidate(new,digest(o),80,50),),(),p,p.sha256,{"FIXTURE_X":D(2)})

    def test_late_historical_unlinked_fill_flags_registered_plan(self):
        o=self.obs();i=self.intent(o)
        a,=self.l.batch(self.r,o,101,(i,),{"FIXTURE_X":D(2)})
        self.l.advance_clock(150)
        plan=Plan("FIXTURE_LATE_PLAN",i.strategy,1,i.horizon,i.strategy_sha256,i.profile_sha256,i.symbol,"single",D(60))
        self.l.register_plan(self.r,plan,151)
        self.l.import_fill(self.fill(a,"FIXTURE_HISTORICAL",1,103),152)
        s=self.l.status()
        self.assertTrue(s["scale"]["plans"][0]["review_required"])
        self.assertEqual(s["scale"]["plans"][0]["state"].consumed,0)
        self.assertEqual(len(s["confirmed_fictional_fills"]),1)

    def test_failed_append_does_not_consume_then_retry(self):
        from unittest.mock import patch
        obs=self.obs();i=self.intent(obs);p=self.plan(i)
        a,=self.scale(p,i,obs)
        f=self.fill(a,"FIXTURE_ATOMIC",3,102)
        before=self.l.status()
        with patch("monstera.reconciliation.append",side_effect=RuntimeError("fixture interruption")):
            with self.assertRaises(RuntimeError):self.l.import_fill(f,103)
        self.assertEqual(Ledger(self.root).status(),before)
        self.l.import_fill(f,104)
        s=self.l.status()
        self.assertEqual(s["scale"]["plans"][0]["state"].consumed,6)
        self.assertEqual(len(s["scale"]["consumed_fills"]),1)

    def test_cli_integrated_reopen(self):
        root=self.root/"integrated"
        a=subprocess.check_output([sys.executable,"-m","monstera.cli","integrated-fixture","--state-dir",str(root)])
        b=subprocess.check_output([sys.executable,"-m","monstera.cli","reconciliation-status","--state-dir",str(root)])
        self.assertEqual(a,b)
        s=json.loads(a)
        self.assertEqual(len(s["scale"]["plans"]),2)
        self.assertEqual(len(s["scale"]["consumed_fills"]),2)
        self.assertEqual(len(s["allocation_reports"]),1)
        self.assertEqual(s["orders"],[])

    def test_wrong_policy_and_tampered_scale_metadata(self):
        o=self.obs();i=self.intent(o);p=self.plan(i)
        policy=Policy("equal_weight")
        with self.assertRaises(ValueError):self.l.allocate_batch(self.r,o,101,(Candidate(i,digest(o),80,50),),(),policy,"0"*64,{"FIXTURE_X":D(2)})
        a,=self.scale(p,i,o)
        # Rebuild on a copied store verifies full audit; direct tampered application is rejected.
        events,state=self.l.inspect()
        event=next(e[2] for e in events if e[1]=="fixture_batch")
        event=dict(event);event["integration"]=dict(event["integration"],preview_sha256="0"*64)
        from monstera.reconciliation import State
        fresh=State()
        for _,k,v,_ in events:
            if k=="fixture_batch":break
            fresh.apply(k,v)
        with self.assertRaises(ValueError):fresh.apply("fixture_batch",event)
