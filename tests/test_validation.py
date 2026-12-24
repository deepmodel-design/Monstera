import unittest
from dataclasses import replace
from datetime import datetime,date,timedelta
from decimal import Decimal as D
from monstera.contracts import Horizon,Stage
from monstera.profiles import presets
from monstera.feed import Candle
from monstera.replay import *
from monstera.validation import *
from monstera.validation_demo import evidence,schedules,histories,make_folds

P=presets()[0];H=Horizon.SWING
I="INE000A01001"
START=datetime(2020,1,6,9,15,tzinfo=IST)
def bar(i,o=100,hi=102,lo=99,c=101,isin=I):
    t=START+timedelta(days=i);end=t.replace(hour=15,minute=30)
    return Candle(isin,"NSE",t,*map(D,map(str,(o,hi,lo,c))),1000000,evidence(t,end,isin))
def tape(bars,actions=()):
    return Tape(tuple(bars),tuple(b.at for b in bars),tuple(actions),True)
def signal(b,profile=P.id,elig=True,adv=80000000,stop=95,target=110,entry=105):
    at=b.evidence.available_at
    return Signal(profile,b.isin,H,at,at+timedelta(days=4),D(entry),D(stop),D(target),D(".01"),profile+":fixture",(b.evidence,),
     Eligibility(b.isin,at,elig,D(70000000),D(adv),"test",b.evidence))
def simulate(bars,signals=None,actions=(),profile=P,delay=timedelta(seconds=30),costs=None):
    t=tape(bars,actions)
    if signals is None:signals=(signal(bars[0],profile.id),)
    return replay(profile,H,(t,),tuple(signals),D(1000000),bars[0].at,bars[-1].at,costs or schedules(),delay)

class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.b=[bar(0),bar(1,101,111,94,105),bar(2,105,106,104,105)]
    def test_stop_first(self):
        f=simulate(self.b).fills[0];self.assertEqual(f.reason,Exit.STOP);self.assertLess(f.exit,D(95))
    def test_strict_next_open(self):
        f=simulate(self.b).fills[0];self.assertGreater(f.entered,f.signal_at);self.assertEqual(f.entered,self.b[1].at)
    def test_target_only(self):
        self.b[1]=bar(1,101,111,100,105)
        self.assertEqual(simulate(self.b).fills[0].reason,Exit.TARGET)
    def test_gap_stop(self):
        self.b=[bar(0),bar(1),bar(2,88,93,87,90),bar(3,91,92,90,91)]
        f=simulate(self.b).fills[0];self.assertEqual(f.reason,Exit.STOP);self.assertLess(f.exit,D(88))
    def test_gap_target(self):
        self.b=[bar(0),bar(1),bar(2,120,123,119,120),bar(3,120,120,119,120)]
        f=simulate(self.b).fills[0];self.assertEqual(f.reason,Exit.TARGET);self.assertLess(f.exit,D(110))
    def test_gap_entry_rejected(self):
        self.b[1]=bar(1,120,121,119,120)
        self.assertFalse(simulate(self.b).fills)
    def test_ineligible(self):
        self.assertFalse(simulate(self.b,(signal(self.b[0],elig=False),)).fills)
    def test_advcap_strict(self):
        f=simulate(self.b,(signal(self.b[0],adv=10000),)).fills
        self.assertFalse(f)
    def test_size_stock_cap(self):
        f=simulate(self.b).fills[0];self.assertLessEqual(f.entry*f.original_qty,D(1000000)*P.limits.stock_cap)
    def test_cash_accounting(self):
        r=simulate(self.b);self.assertEqual(r.terminal-r.initial,sum(f.pnl for f in r.fills));self.assertGreater(r.cost,0);self.assertTrue(all(m.cash>=0 for m in r.marks))
    def test_delay(self):
        b=[bar(0),bar(1),bar(2),bar(3)]
        f=simulate(b,delay=timedelta(days=1)).fills[0];self.assertEqual(f.entered,b[2].at)
    def test_foreign_profile(self):
        with self.assertRaises(ValueError):simulate(self.b,(signal(self.b[0],"arjuna"),))
    def test_duplicate_signals(self):
        with self.assertRaises(ValueError):simulate(self.b,(signal(self.b[0]),)*2)
    def test_future_input(self):
        with self.assertRaises(ValueError):replace(signal(self.b[0]),evidence=(self.b[-1].evidence,))
    def test_missing_coverage(self):
        with self.assertRaises(ValueError):Tape(tuple(self.b),tuple(b.at for b in self.b),(),False)
    def test_missing_bar(self):
        with self.assertRaises(ValueError):Tape((self.b[0],self.b[2]),tuple(b.at for b in self.b),(),True)
    def test_non_synthetic(self):
        with self.assertRaises(ValueError):tape([replace(self.b[0],evidence=replace(self.b[0].evidence,synthetic=False,url="https://example.com"))])
    def test_missing_cost(self):
        with self.assertRaises(ValueError):simulate(self.b,costs=(replace(schedules()[0],start=date(2022,1,1)),))
    def test_overlapping_cost(self):
        with self.assertRaises(ValueError):simulate(self.b,costs=schedules()*2)
    def test_positive_tax(self):
        self.b[1]=bar(1,101,111,100,105)
        r=simulate(self.b);self.assertGreater(r.tax,0);self.assertGreater(r.terminal,r.initial)
    def test_loss_not_taxed(self):
        self.assertEqual(simulate(self.b).tax,0)
    def test_zero_bars_reject(self):
        with self.assertRaises(ValueError):tape([replace(self.b[0],volume=0)])
    def test_no_final_entry(self):
        self.assertFalse(simulate(self.b,(signal(self.b[1]),)).fills)
    def test_split(self):
        b=[bar(0),bar(1),bar(2,50,51,49,50),bar(3,50,51,49,50)]
        a=CorporateAction(I,b[2].at,"split",D(2),evidence(b[2].at,b[2].at,"split"))
        f=simulate(b,actions=(a,)).fills[0];self.assertEqual(f.exit_qty,2*f.original_qty);self.assertEqual(f.reason,Exit.END)
    def test_fractional_split(self):
        b=[bar(0),bar(1),bar(2,100,101,99,100),bar(3)]
        # Force indivisible entitlement (factor not representable in integer shares).
        a=CorporateAction(I,b[2].at,"bonus",D("1.00000001"),evidence(b[2].at,b[2].at,"bonus"))
        with self.assertRaises(ValueError):simulate(b,actions=(a,))
    def test_dividend(self):
        b=[bar(0),bar(1),bar(2),bar(3)]
        a=CorporateAction(I,b[2].at,"dividend",D(2),evidence(b[2].at,b[2].at,"div"))
        r=simulate(b,actions=(a,));f=r.fills[0];self.assertEqual(f.dividends,2*f.exit_qty);self.assertEqual(r.terminal-r.initial,f.pnl)
    def test_delisting_terminal(self):
        b=[bar(0),bar(1),bar(2)]
        a=CorporateAction(I,b[2].at,"delist",D(0),evidence(b[2].at,b[2].at,"delist"))
        f=simulate(b,actions=(a,)).fills[0];self.assertEqual(f.reason,Exit.DELIST);self.assertEqual(f.exit,0)
    def test_unresolved_terminal(self):
        t=tape(self.b[:2])
        with self.assertRaises(ValueError):replay(P,H,(t,),(),D(100),self.b[0].at,self.b[-1].at,schedules(),timedelta())
    def test_empty_replay_cash(self):
        r=simulate(self.b,());self.assertEqual(r.terminal,r.initial);self.assertFalse(r.fills)
    def test_benchmark_matched(self):
        r=simulate(self.b);ben=benchmark(tape(self.b),r.initial,r.start,r.end,schedules())
        m=metrics(r,ben,D("1.01"));self.assertIsNone(m["real_cagr"]);self.assertLess(m["real_return"],m["net_return"])
    def test_benchmark_mismatch(self):
        r=simulate(self.b);ben=benchmark(tape(self.b),D(100),r.start,r.end,schedules())
        with self.assertRaises(ValueError):metrics(r,ben,D(1))

class CalibrationTests(unittest.TestCase):
    def rows(self,n=30,start=0,hit=True):
        return tuple(Observation("bheema",H,"bheema:model",D(".03"),START+timedelta(days=2*i+start),START+timedelta(days=2*i+start+1),hit) for i in range(n))
    def cal(self):
        return calibrate("bheema",H,"bheema:model",self.rows(),START+timedelta(days=61))
    def test_probability(self):
        p,n=self.cal().predict(D(".03"),START+timedelta(days=62));self.assertEqual(p,D(31)/D(32));self.assertEqual(n,30)
    def test_missing_bin(self):
        self.assertIsNone(self.cal().predict(D(".08"),START+timedelta(days=62))[0])
    def test_future_outcome(self):
        with self.assertRaises(ValueError):calibrate("bheema",H,"bheema:model",self.rows(),START+timedelta(days=15))
    def test_dependent(self):
        a=self.rows()
        with self.assertRaises(ValueError):calibrate("bheema",H,"bheema:model",(a[0],replace(a[1],called=a[0].called)),START+timedelta(days=61))
    def test_holdout_overlap(self):
        with self.assertRaises(ValueError):calibration_report(self.cal(),self.rows())
    def test_brier(self):
        r=calibration_report(self.cal(),self.rows(start=62,hit=False));self.assertEqual(r["count"],30);self.assertGreater(r["brier"],D(".9"))
    def test_censor(self):
        b=[bar(0),bar(1),bar(2)];r=simulate(b)
        self.assertFalse(observations(r,"bheema:fixture"))
    def test_folds(self):
        a=Fold(START,START+timedelta(days=1),START+timedelta(days=10))
        with self.assertRaises(ValueError):check_folds((a,replace(a,train_cutoff=START+timedelta(days=8),test_start=START+timedelta(days=9))))
    def test_readiness_always_off(self):
        r=ReadinessEvidence(True,True,True,True,True,True,D(15),D(".2"),D(".1"),200,D(".1"),D(".2"),D(".01"),START,START+timedelta(days=100),True,True)
        stage,reasons=readiness(P,Horizon.LONG,r);self.assertEqual(stage,Stage.NOT_READY);self.assertIn("synthetic data",reasons)
    def test_long_history(self):
        r=ReadinessEvidence(False,True,True,True,True,True,D(9),D(".2"),D(".1"),200,D(".1"),D(".2"),D(".01"),START,START+timedelta(days=100),True,True)
        self.assertIn("less than ten years",readiness(P,Horizon.LONG,r)[1])
    def test_paired(self):
        base=dict(evaluation_hash="fixture",profile="bheema",horizon=H,start=START,end=START+timedelta(days=10),capital=D(100),unseen=True,net_return=D(".1"),drawdown=D(".1"))
        self.assertTrue(paired_comparison(base,dict(base,net_return=D(".2")))["candidate_better"])
        with self.assertRaises(ValueError):paired_comparison(base,dict(base,evaluation_hash="different"))
        with self.assertRaises(ValueError):ablation("risk",base,base)
    def test_paper_gate(self):
        r=ReadinessEvidence(False,True,True,True,True,True,D(10),D(".1"),D(".1"),100,D(".1"),D(".2"),D(".01"),START,START+timedelta(days=10),True,True)
        self.assertIn("prospective paper period incomplete",readiness(P,H,r)[1])

class IntegrationTests(unittest.TestCase):
    def test_agent_bridge(self):
        from tempfile import TemporaryDirectory
        from monstera.agents_demo import inputs,conf
        from monstera.agents import run_profile
        from monstera.state import ProfileState
        inp=inputs(Horizon.SHORT)
        with TemporaryDirectory() as d:
            st=ProfileState(d,conf(),P.id)
            try:r=run_profile(st,inp)
            finally:st.close()
        e=Eligibility(inp.instrument.isin,inp.cutoff,True,inp.liquidity.median_value,inp.liquidity.mean_value,inp.instrument.sector,inp.coverage)
        s=signal_from_agent_run(r,e)
        self.assertIsNotNone(s)
        self.assertEqual(s.quantity_cap,r.result.quantity)
        self.assertEqual(s.entry_max,r.idea.idea.entry_high)
        self.assertIsNone(signal_from_agent_run(replace(r,result=None),e))
        with self.assertRaises(ValueError):signal_from_agent_run(replace(r,events=()),e)
    def test_multi_stock_sector_cap(self):
        a=[bar(i) for i in range(3)];b=[bar(i,isin="INE000B01001") for i in range(3)]
        r=replay(P,H,(tape(a),tape(b)),(signal(a[0]),signal(b[0])),D(1000000),a[0].at,a[-1].at,schedules(),timedelta())
        self.assertEqual(len(r.fills),2)
        self.assertLessEqual(sum(f.entry*f.original_qty for f in r.fills),D(1000000)*P.limits.sector_cap)
    def test_quantity_cap(self):
        b=[bar(i) for i in range(3)]
        r=simulate(b,(replace(signal(b[0]),quantity_cap=5),))
        self.assertEqual(r.fills[0].original_qty,5)
    def test_price_floor(self):
        b=[bar(i) for i in range(3)]
        self.assertFalse(simulate(b,(replace(signal(b[0]),entry_min=D(104)),)).fills)
    def test_ten_year_fixture(self):
        a,b=histories(Horizon.LONG);folds=make_folds(Horizon.LONG,a)
        self.assertGreater((folds[-1].test_end-folds[0].test_start).days,3653)
    def test_drawdown_veto_persists(self):
        b=[bar(0),bar(1,100,102,94,98),bar(2,100,101,99,100),bar(3),bar(4)]
        profile=replace(P,limits=replace(P.limits,drawdown=D(".005"),daily_loss=D(".003"),weekly_loss=D(".004")))
        r=simulate(b,(signal(b[0]),signal(b[2])),profile=profile)
        self.assertEqual(len(r.fills),1)
        self.assertTrue(any("veto" in why for _,why in r.rejections))
    def test_walk_forward_mature_labels(self):
        from monstera.access import Rights,Use
        a,b=histories(Horizon.SWING);folds=make_folds(Horizon.SWING,a)
        t=tape(a.candles)
        e={(c.isin,c.evidence.available_at):Eligibility(c.isin,c.evidence.available_at,True,D(70000000),D(80000000),"fixture",c.evidence) for c in a.candles}
        r=walk_forward(P,Horizon.SWING,a,b,t,folds,{"fixture":Rights("fixture","synthetic",frozenset(Use),True)},e,D(1000000),schedules(),timedelta(seconds=30))
        self.assertEqual(len(r),2)
        for (model,result),fold in zip(r,folds):
            self.assertLess(model.trained_until,fold.train_cutoff)
            self.assertTrue(all(f.entered>f.signal_at for f in result.fills))
            self.assertEqual(result.start,fold.test_start)
