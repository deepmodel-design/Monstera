"""Regression for full-lot profitable exits in isolated fictional Trader."""
from dataclasses import replace
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from monstera.contracts import Horizon,digest,canonical
from monstera.trader_risk import ProfileRegistry,proposal,fixture_answers
from monstera.central_risk import Intent,Observation,FIXTURE_VERSIONS,evaluate
from monstera.reconciliation import Ledger,Fill,quoted_reduction_capacity
from monstera.strategy_catalog import run_fixture
from monstera.trader_viewer import TraderProjection
from monstera.allocation import Policy

class QuoteAwareReductionTests(unittest.TestCase):
    def setUp(self):
        d=TemporaryDirectory();self.addCleanup(d.cleanup)
        self.root=Path(d.name)
        self.r=ProfileRegistry(self.root/"profiles")
        self.key=self.r.submit(proposal(fixture_answers(),"very_high"))
        self.r.select_fixture(self.key,1,"FIXTURE_SELECTED")
        self.l=Ledger(self.root);self.l.init(D(10000))
        obs=self.obs(100)
        i=self.intent(obs,"FIXTURE_OPEN","increase",D(309),None)
        a,=self.l.batch(self.r,obs,101,(i,),{"FIXTURE_X":D(103)})
        self.f=Fill("FIXTURE_OPEN_FILL",a.ref,"FIXTURE_X","FIXTURE_A",1,Horizon.SWING,"increase",3,D(103),D(".25"),102)
        self.assertTrue(self.l.import_fill(self.f,103))

    def obs(self,at,stress=False):
        return Observation(at,digest(self.l.state().snapshot()["pool"]),True,True,D(".12") if stress else D(".01"),D(1),D(".95"))

    def intent(self,obs,ref,direction,value,lot,protective=False):
        return Intent(ref,"FIXTURE_A",1,Horizon.SWING,"FIXTURE_X","FIXTURE_SEC","FIXTURE_GROUP",D(50000000),
            direction,value,D(5) if direction=="increase" else D(0),self.key,FIXTURE_VERSIONS["FIXTURE_A",1,Horizon.SWING],digest(obs),obs.at+40,lot,protective)

    def close(self,quote,quantity,protective=False,stress=False,allocation=False):
        obs=self.obs(110,stress)
        i=self.intent(obs,"FIXTURE_REDUCE","reduce",quote*quantity,self.f.ref,protective)
        if allocation:
            p=Policy("equal_weight")
            a,=self.l.allocate_batch(self.r,obs,111,(),(i,),p,p.sha256,{"FIXTURE_X":quote})
        else:a,=self.l.batch(self.r,obs,111,(i,),{"FIXTURE_X":quote})
        self.assertEqual(a.quantity,quantity)
        f=Fill("FIXTURE_CLOSE_FILL",a.ref,i.symbol,i.strategy,1,i.horizon,"reduce",quantity,quote,D(".35"),112)
        self.assertTrue(self.l.import_fill(f,113))
        self.assertFalse(self.l.import_fill(f,114))
        return Ledger(self.root).status()

    def test_profitable_full_exit_and_verified_view(self):
        s=self.close(D(104),3)
        self.assertEqual(s["accounting"]["cash"],D("10002.40"))
        self.assertEqual(s["accounting"]["holdings"],[])
        run_fixture(self.root/"catalog")
        self.assertEqual(TraderProjection(self.root).snapshot()["availability"],"verified")
        self.assertFalse(s["live_approved"]);self.assertEqual(s["orders"],[])

    def test_full_exit_below_purchase_mark(self):
        s=self.close(D(101),3)
        self.assertEqual(s["accounting"]["cash"],D("9993.40"))
        self.assertEqual(s["accounting"]["holdings"],[])

    def test_profitable_partial_exit(self):
        s=self.close(D(104),2)
        self.assertEqual(s["accounting"]["holdings"][0]["quantity"],1)

    def test_protective_exit_during_market_crash(self):
        s=self.close(D(104),3,protective=True,stress=True)
        self.assertEqual(s["crisis"].phase,"paused")
        self.assertEqual(s["accounting"]["holdings"],[])

    def test_allocation_keeps_quote_binding(self):
        s=self.close(D(104),3,allocation=True)
        self.assertEqual(s["accounting"]["holdings"],[])

    def test_oversell_above_or_below_purchase_mark_rejected(self):
        for quote in (D(104),D(75)):
            obs=self.obs(110)
            i=self.intent(obs,"FIXTURE_OVER","reduce",4*quote,self.f.ref)
            with self.assertRaises(ValueError):self.l.batch(self.r,obs,111,(i,),{"FIXTURE_X":quote})
        self.assertEqual(self.l.state().snapshot()["holdings"][0]["quantity"],3)

    def test_wrong_lot_and_aggregate_oversell_rejected(self):
        obs=self.obs(110)
        i=self.intent(obs,"FIXTURE_REDUCE","reduce",D(208),self.f.ref)
        j=replace(i,ref="FIXTURE_SECOND")
        with self.assertRaises(ValueError):self.l.batch(self.r,obs,111,(i,j),{"FIXTURE_X":D(104)})
        with self.assertRaises(ValueError):self.l.batch(self.r,obs,111,(replace(i,lot_id="FIXTURE_UNKNOWN"),),{"FIXTURE_X":D(104)})

    def test_replay_rejects_forged_capacity(self):
        import json
        from monstera.reconciliation import State
        obs=self.obs(110);i=self.intent(obs,"FIXTURE_REDUCE","reduce",D(312),self.f.ref)
        self.l.batch(self.r,obs,111,(i,),{"FIXTURE_X":D(104)})
        events,_=self.l.inspect();state=State()
        for _,kind,p,_ in events[:-1]:state.apply(kind,p)
        kind,body=events[-1][1:3]
        body["source"]["reduction_capacity"][self.f.ref]["quantity"]=4
        body["source_sha256"]=digest(body["source"])
        with self.assertRaisesRegex(ValueError,"reduction capacity differs"):state.apply(kind,body)

if __name__=="__main__":unittest.main()
