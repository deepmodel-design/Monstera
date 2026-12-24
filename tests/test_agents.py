import unittest,tempfile,json,subprocess,sys
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal as D
from monstera.agents_demo import inputs,history,conf,NOW,ev,run
from monstera.agents import *
from monstera.models import *
from monstera.state import ProfileState
from monstera.evidence import Document,Kind
from monstera.evidence_demo import s,I
from monstera.contracts import Decision,Stage

class AgentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inp=inputs(Horizon.SHORT)
        cls.daily=inputs(Horizon.SWING)
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.states=[]
    def tearDown(self):
        for s in self.states:
            try:s.close()
            except Exception:pass
        self.tmp.cleanup()
    def st(self,p="bheema",cfg=None):
        x=ProfileState(self.tmp.name,cfg or conf(),p);self.states.append(x);return x
    def model(self,p="bheema",inp=None,**kw):
        i=inp or self.inp;args=dict(profile=conf().profile(p),horizon=i.horizon,stock=i.stock,market=i.market,cutoff=i.cutoff,rights=i.rights);args.update(kw)
        return fit(**args)
    def test_all_horizons(self):
        r=run()["runs"];self.assertEqual(len(r),16)
        self.assertEqual({x.horizon for x in r},set(Horizon))
        self.assertTrue(all(x.readiness==Stage.NOT_READY and x.probability is None for x in r))
    def test_four_regimes(self):
        for p,expected in (("up",Regime.UP),("down",Regime.DOWN),("side",Regime.SIDE),("volatile",Regime.VOLATILE)):
            # Use intraday bands to separate the fixture trends.
            a=history(Horizon.INTRADAY,True,p).candles
            self.assertEqual(regime(a,5),expected,p)
    def test_distinct_model_states(self):
        ms=[self.model(p) for p in ("bheema","arjuna","bhisma","yudhishtir")]
        self.assertEqual(len({m.model_id for m in ms}),4);self.assertEqual(len({m.data_hash for m in ms}),4)
        fs=features(self.inp.stock.candles,self.inp.market.candles)
        self.assertGreater(len({m.predict(conf().profile(m.profile),Horizon.SHORT,fs) for m in ms}),1)
    def test_different_profile_scores(self):
        f=features(self.inp.stock.candles,self.inp.market.candles)
        self.assertEqual(len({score(p,f) for p in ("bheema","arjuna","bhisma","yudhishtir")}),4)
    def test_no_forecast_before_training_cutoff(self):
        m=self.model();f=features(self.inp.stock.candles,self.inp.market.candles)
        with self.assertRaises(ValueError):m.predict(conf().profile("bheema"),Horizon.SHORT,replace(f,at=m.trained_until))
    def test_no_model_cross_profile(self):
        m=self.model();f=features(self.inp.stock.candles,self.inp.market.candles)
        with self.assertRaises(ValueError):m.predict(conf().profile("arjuna"),Horizon.SHORT,f)
    def test_no_model_cross_horizon(self):
        m=self.model();f=features(self.inp.stock.candles,self.inp.market.candles)
        with self.assertRaises(ValueError):m.predict(conf().profile("bheema"),Horizon.LONG,f)
    def test_labels_strictly_mature(self):
        m=self.model();self.assertLess(m.trained_until,self.inp.stock.candles[-1].at)
        self.assertEqual(len(m.label_ends),m.samples)
        self.assertEqual(sorted(set(m.label_ends)),list(m.label_ends))
    def test_lookahead_future_suffix_ignored(self):
        a=self.inp.stock;b=self.inp.market
        def append(hist):
            c=hist.candles[-1];at=NOW+timedelta(days=1)
            v=replace(c,at=at,close=c.close*10,high=c.high*20,evidence=ev(at,at+timedelta(hours=1),"future"))
            return replace(hist,candles=hist.candles+(v,),expected_times=hist.expected_times+(at,))
        self.assertEqual(self.model(),self.model(stock=append(a),market=append(b)))
    def test_missing_bar(self):
        h=self.inp.stock
        with self.assertRaises(ValueError):replace(h,candles=h.candles[:-1])
    def test_unverified_coverage(self):
        with self.assertRaises(ValueError):self.model(stock=replace(self.inp.stock,fixture_coverage_verified=False))
    def test_wrong_interval(self):
        with self.assertRaises(ValueError):self.model(horizon=Horizon.INTRADAY)
    def test_insufficient_labels(self):
        h=self.inp.stock;k=self.inp.market
        with self.assertRaises(ValueError):self.model(stock=replace(h,candles=h.candles[-25:],expected_times=h.expected_times[-25:]),market=replace(k,candles=k.candles[-25:],expected_times=k.expected_times[-25:]))
    def test_lower_minimum_blocked(self):
        with self.assertRaises(ValueError):self.model(min_samples=1)
    def test_vidura_no_training(self):
        with self.assertRaises(ValueError):self.model("vidura")
    def test_vidura_no_active_run(self):
        with self.assertRaises(ValueError):run_profile(self.st("vidura"),self.inp)
    def test_rights_fail_closed(self):
        with self.assertRaises(PermissionError):self.model(rights={})
    def test_real_evidence_rejected(self):
        h=self.inp.stock;c=h.candles[0]
        e=replace(c.evidence,synthetic=False,url="https://example.org")
        with self.assertRaises(PermissionError):self.model(stock=replace(h,candles=(replace(c,evidence=e),)+h.candles[1:]))
    def test_real_quote_rejected_before_workflow(self):
        q=self.inp.quote
        e=replace(q.evidence,synthetic=False,url="https://api.kite.trade/quote")
        st=self.st();before=st.head;seen=[]
        with self.assertRaises(PermissionError):
            run_profile(st,replace(self.inp,quote=replace(q,evidence=e)),event_sink=seen.append)
        self.assertEqual(st.head,before);self.assertFalse(seen)
    def test_workflow_all_nine(self):
        st=self.st();seen=[];r=run_profile(st,self.inp,event_sink=seen.append)
        self.assertEqual(list(r.events),seen)
        self.assertEqual({x.agent for x in seen},set(Agent))
        self.assertEqual([x.seq for x in seen],list(range(1,len(seen)+1)))
        self.assertTrue(all(x.profile=="bheema" and x.run_id==r.run_id for x in seen))
        self.assertEqual(len(r.opinions),7);self.assertIsNotNone(r.model)
        self.assertIsNone(r.probability)
    def test_research_only(self):
        r=run_profile(self.st(),self.inp)
        self.assertEqual(r.result.disposition,Decision.RESEARCH)
        self.assertEqual(r.result.readiness,Stage.NOT_READY)
        self.assertIsNone(r.idea.idea.probability)
    def test_kill_switch_veto(self):
        st=self.st(cfg=replace(conf(),kill_switch=True));r=run_profile(st,self.inp)
        self.assertEqual(r.result.disposition,Decision.REJECTED)
        self.assertTrue(any(x.agent==Agent.RISK and x.status==EventState.VETO for x in r.events))
    def test_profile_macro_filters_differ(self):
        from monstera.evidence import Macro,record_id,Unit
        i=self.inp
        m=next(x for x in i.store.records if isinstance(x,Macro) and x.series_id=="cpi_yoy")
        # New monthly observation, not a future or backdated revision.
        # Latest observation needs later period; use update of original before cutoff
        # but maintain its existing revision chain by replacing the future revision fixture.
        revised=replace(m,stamp=s("macro_domestic","cpi_oct","2026-11-20T04:00:00",revision=2,supersedes=record_id(m)),value=D(9))
        original=tuple(x for x in i.store.records if not(isinstance(x,Macro) and x.series_id=="cpi_yoy" and x.stamp.revision==2))
        st=EvidenceStore(tuple(i.store.sources.values()),tuple(i.store.rights.values()),original+(revised,))
        i=replace(i,store=st)
        a=run_profile(self.st("bheema"),i);b=run_profile(self.st("yudhishtir"),i)
        self.assertTrue(next(x for x in a.opinions if x.agent==Agent.MACRO).supports)
        self.assertFalse(next(x for x in b.opinions if x.agent==Agent.MACRO).supports)
        self.assertEqual(b.events[-1].status,EventState.REJECTED)
    def test_regime_haircuts_only_reduce(self):
        self.assertTrue(all(D(0)<x<=D(1) for x in REGIME_MULTIPLIER.values()))
        r=run_profile(self.st(),self.inp)
        self.assertEqual(r.idea.idea.target,r.idea.idea.entry_high*(1+r.forecast_return*REGIME_MULTIPLIER[r.regime]))
    def test_news_adverse_veto(self):
        bad=Document(s("filing_exchange","default","2026-11-23T04:00:00"),Kind.FILING,(I,),"default","fixture_default")
        i=replace(self.inp,store=self.inp.store.append(bad));r=run_profile(self.st(),i)
        self.assertFalse(next(x for x in r.opinions if x.agent==Agent.NEWS).supports)
        self.assertEqual(r.events[-1].status,EventState.REJECTED)
    def test_news_future_not_used(self):
        bad=Document(s("filing_exchange","future_default","2026-11-24T04:00:00"),Kind.FILING,(I,),"default","fixture_future")
        r=run_profile(self.st(),replace(self.inp,store=self.inp.store.append(bad)))
        self.assertTrue(next(x for x in r.opinions if x.agent==Agent.NEWS).supports)
    def test_missing_fundamental_no_idea(self):
        r=run_profile(self.st(),replace(self.inp,annual_start=date(2023,4,1),annual_end=date(2024,3,31)))
        self.assertIsNone(r.idea);self.assertEqual(r.events[-1].status,EventState.REJECTED)
    def test_lender_no_industrial_ratio_substitution(self):
        r=run_profile(self.st(),replace(self.inp,business_type="lender"))
        self.assertFalse(next(x for x in r.opinions if x.agent==Agent.FUNDAMENTAL).supports)
    def test_inadequate_reward_risk(self):
        r=run_profile(self.st(),self.daily)
        self.assertIn(r.events[-1].status,(EventState.REJECTED,));self.assertTrue(any(x.agent==Agent.RISK and x.status==EventState.VETO for x in r.events))
    def test_journal_replay_workflow(self):
        st=self.st();r=run_profile(st,self.inp);st.close();q=self.st()
        self.assertEqual(q.workflow_seq[r.run_id],len(r.events));self.assertTrue(q.journal.verify())
    def test_repeat_deduplicated(self):
        st=self.st();x=run_profile(st,self.inp);y=run_profile(st,self.inp)
        self.assertEqual(x.idea.id,y.idea.id);self.assertEqual(y.events[-1].reason,"duplicate idea")
    def test_foreign_event_rejected(self):
        st=self.st();q=self.st("arjuna");r=run_profile(st,self.inp)
        with self.assertRaises(ValueError):q.record_workflow(r.events[0])
    def test_quote_identity(self):
        with self.assertRaises(ValueError):replace(self.inp,quote=replace(self.inp.quote,isin="INE000A01002"))
    def test_stale_cov_blocks(self):
        e=replace(self.inp.coverage,available_at=NOW+timedelta(seconds=1),retrieved_at=NOW+timedelta(seconds=1))
        r=run_profile(self.st(),replace(self.inp,coverage=e))
        self.assertIsNone(r.idea)
    def test_data_errors_no_alert(self):
        r=run_profile(self.st(),replace(self.inp,stock=replace(self.inp.stock,fixture_coverage_verified=False)))
        self.assertIsNone(r.idea);self.assertEqual(r.events[-1].status,EventState.REJECTED)
    def test_no_same_benchmark(self):
        with self.assertRaises(ValueError):replace(self.inp,market=self.inp.stock)

if __name__=="__main__":unittest.main()
