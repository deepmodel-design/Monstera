import unittest,tempfile,json
from dataclasses import replace
from pathlib import Path
from datetime import timedelta
from decimal import Decimal as D
from monstera.forecast_research import (dataset,fit_and_forecast,run_fixture,INTERVALS,
    ACTIVE,TRAIN,CAL,VALID,score,ev)
from monstera.contracts import Horizon,digest
from monstera.forecast_worker import _state
from monstera.journal import Journal
from monstera.ledger import rows

class ResearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.history,cls.current,cls.seed=dataset("FIXTURE_R000",Horizon.INTRADAY)
    def test_model_profile_isolation_and_chronology(self):
        results=[fit_and_forecast(p,self.history,self.current) for p in ACTIVE]
        self.assertEqual(len({f.model_version for f,_ in results}),4)
        self.assertGreater(len({tuple(s.expected_return for s in f.scenarios) for f,_ in results}),1)
        for f,m in results:
            self.assertEqual((m["training"],m["calibration"],m["holdout"]),(TRAIN,CAL,VALID))
            self.assertLess(m["training_end"],m["calibration_end"])
            self.assertLess(m["calibration_end"],m["holdout_end"])
            self.assertLess(m["holdout_end"],f.issued)
            self.assertFalse(m["promotion_allowed"])
            self.assertEqual(sum(s.probability for s in f.scenarios),1)
    def test_holdout_does_not_change_model_or_scenarios(self):
        f,m=fit_and_forecast("bheema",self.history,self.current)
        changed=[]
        for i,label in enumerate(self.history):
            if i>=TRAIN+CAL:
                y=-label.realized/2
                e=ev(label.observed,"outcome",digest((label.snapshot.target,label.snapshot.horizon,label.observed,y)))
                label=replace(label,realized=y,evidence=e)
            changed.append(label)
        g,n=fit_and_forecast("bheema",tuple(changed),self.current)
        self.assertEqual((f.model_version,f.scenarios),(g.model_version,g.scenarios))
        self.assertNotEqual(m["holdout_mae"],n["holdout_mae"])
    def test_unmatured_overlap_rejected(self):
        with self.assertRaises(ValueError):fit_and_forecast("bheema",self.history[:-1]+(self.history[-2],),self.current)
        label=self.history[-1];late=replace(label.evidence,retrieved_at=self.current.issued)
        with self.assertRaises(ValueError):fit_and_forecast("bheema",self.history[:-1]+(replace(label,evidence=late),),self.current)
    def test_missing_or_mismatched_intervals_and_context(self):
        with self.assertRaises(ValueError):replace(self.current,windows=self.current.windows[:-1])
        w=self.current.windows[0]
        with self.assertRaises(PermissionError):replace(w,evidence=replace(w.evidence,synthetic=False,url="https://api.kite.trade/quote"))
        with self.assertRaises(PermissionError):replace(self.current,context=replace(self.current.context,synthetic=False,url="https://example.org"))
        with self.assertRaises(ValueError):replace(w,closes=w.closes[:-1]+(w.closes[-1]+1,))
    def test_four_horizon_matrix(self):
        for h,intervals in INTERVALS.items():
            history,s,seed=dataset("FIXTURE_R001",h)
            self.assertEqual(tuple(w.interval for w in s.windows),intervals)
            f,_=fit_and_forecast("bheema",history,s);self.assertEqual(f.horizon,h)
    def test_run_frozen_before_mature_all_profiles(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            r=run_fixture(root,2)
            self.assertEqual(r["screened"],32)
            self.assertEqual(len(r["model_reports"]),32)
            self.assertTrue(all(x["matched"]==2 for x in r["cohort_comparison"]["horizons"]))
            self.assertTrue(all(x["frozen"]==x["matured"]==8 for x in r["cohort_comparison"]["counts"]))
            self.assertFalse(r["promotion_allowed"]);self.assertFalse(r["actual_data"])
            for profile in (*ACTIVE,"vidura"):
                j=Journal(root/profile/"forecast.sqlite3")
                try:self.assertEqual([k for _,k,_,_ in rows(j)],["forecast"]*8+["outcome"]*8)
                finally:j.close()
            self.assertFalse((root/"paper.sqlite3").exists())
            with self.assertRaises(ValueError):run_fixture(root,2)
    def test_fixed_passive_cannot_fit_active_model(self):
        with self.assertRaises(ValueError):fit_and_forecast("vidura",self.history,self.current)
