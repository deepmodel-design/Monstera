import tempfile
import unittest
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal as D
from pathlib import Path
from monstera.historical_feasibility import (calendar,candidates,disjoint,report_plan,validate_samples,
    audit,run,Cohort,Sample,START,END,AUDIT_CUTOFF,EMBARGO,MINIMUM)
from monstera.contracts import Horizon,digest
from monstera.forecast_research import DURATIONS
from monstera.journal import Journal
from monstera.experiment_registry import fixture_manifest

class HistoricalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cal=calendar();cls.r=audit()
    def test_long_sample_mathematical_ceiling_and_actual_plan(self):
        plans={x["horizon"]:x for x in self.r["plans"]}
        long=plans["long_term"]
        self.assertEqual(long["elapsed_duration_upper_bound"],10)
        self.assertEqual(long["minimum_folds"],list(MINIMUM))
        self.assertEqual(long["nonoverlap_with_embargo"],8)
        self.assertEqual(long["shortfall"],34)
        self.assertFalse(long["time_feasible_only"])
        self.assertGreater(long["raw_matured_grid"],42)
        self.assertTrue(all(not p["production_ready"] and not p["statistically_independent_proven"] for p in plans.values()))
        self.assertTrue(all(plans[h]["time_feasible_only"] for h in ("intraday","swing","short_term")))
        self.assertTrue(all(plans[h]["conditional_rolling_source_grid"]==0 for h in ("intraday","swing","short_term")))
        self.assertEqual(long["conditional_rolling_nonoverlap"],8)
        self.assertEqual(long["daily_full_ten_year_context_grid"],0)
        self.assertEqual(self.r["fitted_models"],0)
        self.assertEqual(len(self.r["cases"]),80)
        self.assertEqual(sum(c["reason"]=="insufficient_nonoverlap" for c in self.r["cases"]),5)

    def test_exact_maturity_grid_and_missing_calendar(self):
        candidates_,skips=candidates(self.cal,Horizon.SWING,AUDIT_CUTOFF)
        date_map={x.day:x for x in self.cal}
        self.assertGreater(skips["closed_or_outside_exact_maturity"],0)
        for c in candidates_[:50]:
            self.assertEqual(c.maturity-c.issued,DURATIONS[c.horizon])
            t=date_map[c.maturity.date()]
            self.assertTrue(t.opens<=c.maturity<=t.closes)
        with self.assertRaises(ValueError):candidates(self.cal[:-1],Horizon.SWING,AUDIT_CUTOFF)

    def test_disjoint_versus_overlap_no_statistical_claim(self):
        t=AUDIT_CUTOFF-timedelta(days=20)
        a=Cohort(Horizon.SWING,t,t+DURATIONS[Horizon.SWING])
        b=Cohort(Horizon.SWING,t+timedelta(days=1),t+timedelta(days=11))
        self.assertEqual(disjoint((a,b)),(a,))
        with self.assertRaises(ValueError):disjoint((a,a))
        with self.assertRaises(ValueError):disjoint((a,b),-timedelta(days=1))
        with self.assertRaises(ValueError):validate_samples("FIXTURE_X",(a,b),(),AUDIT_CUTOFF)

    def _sample(self,c,target="FIXTURE_X",label_delay=timedelta(0)):
        return Sample(target,c,c.issued,c.maturity+label_delay,digest("f"),digest("l"),digest("s"))

    def test_exact_roster_receipt_and_lookahead_veto(self):
        t=AUDIT_CUTOFF-timedelta(days=10)
        a=Cohort(Horizon.INTRADAY,t,t+timedelta(minutes=30))
        b=Cohort(Horizon.INTRADAY,a.maturity+EMBARGO,a.maturity+EMBARGO+timedelta(minutes=30))
        s=self._sample(a)
        out=validate_samples("FIXTURE_X",(a,b),(s,),AUDIT_CUTOFF)
        self.assertEqual(out["received"],1);self.assertEqual(out["missing"],[b.key]);self.assertFalse(out["complete"])
        with self.assertRaises(ValueError):validate_samples("FIXTURE_X",(a,b),(replace(s,target="FIXTURE_Y"),),AUDIT_CUTOFF)
        with self.assertRaises(ValueError):validate_samples("FIXTURE_X",(a,b),(s,s),AUDIT_CUTOFF)
        with self.assertRaises(ValueError):validate_samples("FIXTURE_X",(a,b),(self._sample(a,label_delay=timedelta(seconds=1)),),AUDIT_CUTOFF)
        with self.assertRaises(ValueError):replace(s,feature_receipt=a.issued+timedelta(seconds=1))
        with self.assertRaises(ValueError):replace(s,label_receipt=a.maturity-timedelta(seconds=1))
        with self.assertRaises(ValueError):validate_samples("FIXTURE_X",(a,),(replace(s,label_receipt=AUDIT_CUTOFF),),AUDIT_CUTOFF)

    def test_three_actual_historical_native_labels_and_late_context(self):
        r=self.r;target="FIXTURE_INE000A01001"
        slice_=r["historical_source_slices"][target];self.assertEqual(len(slice_),3)
        self.assertEqual(len({x["snapshot"] for x in slice_}),3)
        for x in slice_:
            self.assertEqual(D(x["realized_return"]),D(x["maturity_price"])/D(x["issue_price"])-D(1))
            self.assertNotEqual(x["feature_cutoff_source"],x["maturity_source"])
            self.assertEqual(len(x["window_proofs"]),4)
        self.assertEqual(D(slice_[0]["context_proof"]["inputs"]["global_policy_rate"]["value"]),D("3.25"))
        self.assertEqual(D(slice_[-1]["context_proof"]["inputs"]["global_policy_rate"]["value"]),D(9))
        g=r["historical_evidence_gates"][target]
        self.assertEqual(g["historical_slice_count"],3);self.assertEqual(g["slice_with_embargo_count"],1)
        self.assertFalse(g["slice_gate"]["complete"])
        self.assertTrue(all(x["received"]==0 and not x["complete"] for x in g["precommitted_fold_coverage"].values()))
        self.assertEqual(r["source_manifest"],digest(fixture_manifest("context-complete")))

    def test_plan_sealed_before_slice_and_resume(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            with patch("monstera.historical_feasibility.historical_slice",side_effect=RuntimeError("interrupt before labels")):
                with self.assertRaises(RuntimeError):run(p)
            j=Journal(p/"historical.sqlite3")
            try:self.assertEqual(j.db.execute("SELECT kind FROM journal").fetchall(),[("historical-plan",)])
            finally:j.close()
            with self.assertRaises(ValueError):run(p,"status")
            self.assertEqual(run(p),self.r)

    def test_prior_experiments_unchanged_and_audit_immutable(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            with self.assertRaises(ValueError):run(p,"status")
            a=run(p);self.assertEqual(a,run(p,"status"));self.assertEqual(a,run(p))
            j=Journal(p/"historical.sqlite3")
            try:j.append("foreign",{"fake":True});self.assertTrue(j.verify())
            finally:j.close()
            with self.assertRaises(ValueError):run(p,"status")
        for v,schema in (("complete","fixture-integrated-experiment-v1"),("native-complete","fixture-native-current-v2"),("context-complete","fixture-current-context-v3")):
            self.assertEqual(fixture_manifest(v)["schema"],schema)

if __name__=="__main__":unittest.main()
