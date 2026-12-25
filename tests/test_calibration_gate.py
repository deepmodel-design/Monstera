import tempfile,unittest,copy
from datetime import timedelta
from decimal import Decimal as D
from pathlib import Path
from unittest.mock import patch
from monstera.calibration_gate import *
from monstera.journal import Journal

class CalibrationGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan=precommit("complete");cls.frozen=freeze(cls.plan)
        cls.observed=observe(cls.plan,cls.frozen)
        cls.assessment=assess(cls.plan,cls.frozen,cls.observed)
    def test_proper_crps_and_strict_positive(self):
        d=Distribution((Scenario(D(".25"),D(-1)),Scenario(D(".5"),D(0)),Scenario(D(".25"),D(1))))
        x=scores(d,D(0))
        self.assertEqual(x["crps"],D(".125"));self.assertEqual(x["brier"],D(".0625"))
        self.assertEqual(x["absolute_error_of_mean"],0)
        self.assertEqual(x["observed_positive"],0)
        q=Distribution((Scenario(D(1),D(0)),))
        self.assertEqual(scores(q,D(".2"))["crps"],D(".2"))
        self.assertEqual(scores(q,D(".2"))["brier"],1)
        with self.assertRaises(ValueError):Distribution((Scenario(D(".9"),D(0)),))
    def test_exact_holdout_and_family(self):
        f=self.frozen;a=self.assessment
        self.assertFalse(f["heldout_labels_opened"]);self.assertEqual(len(f["training_evidence"]),30)
        self.assertEqual(len(f["models"]),4)
        self.assertEqual(len(f["holdouts"]),12)
        self.assertEqual(sum(len(x["forecasts"]) for x in f["holdouts"]),72)
        self.assertEqual(a["matched"],12)
        self.assertEqual(len(a["comparisons"]),64)
        self.assertEqual(sum(x["matched"]==0 for x in a["comparisons"]),48)
        self.assertEqual(a["readiness"],"NOT_READY")
        self.assertFalse(a["minimum_matched_met"])
        self.assertFalse(a["statistical_independence_proven"])
        self.assertEqual(a["tested_hypotheses"],0)
        self.assertEqual(D(a["bonferroni_alpha"]),D(".05")/64)
        self.assertTrue(all(x["p_value"] is None and not x["promotion_allowed"] for x in a["comparisons"]))
        for m in a["models"].values():
            self.assertEqual(sum(x["count"] for x in m["reliability"]),12)
            self.assertEqual(len(m["per_cohort"]),12)
            self.assertEqual([x["key"] for x in m["per_cohort"]],self.plan["evaluation_roster"])
            self.assertTrue(all(x["block_frequency_sensitivity"] is None or not x["block_frequency_sensitivity"]["confidence_interval"] for x in m["reliability"]))
        self.assertTrue(all(x["block_sensitivity"]["blocks"]==4 for x in a["comparisons"] if x["matched"]))
    def test_holdout_labels_not_called_before_freeze(self):
        original=PriceSource.label_bar;calls=[]
        def spy(px,maturity,prefix):
            calls.append(maturity)
            return original(px,maturity,prefix)
        with patch.object(PriceSource,"label_bar",spy):
            f=freeze(self.plan)
        self.assertEqual(f,self.frozen)
        self.assertEqual(len(calls),TRAIN+CAL)
        self.assertTrue(all(a.isoformat()!=b["cohort"]["maturity"] for a in calls for b in f["holdouts"]))
        self.assertLess(max(calls),datetime.fromisoformat(f["holdouts"][0]["cohort"]["issued"]))
    def test_last_maturity_price_mutation_cannot_change_frozen_predictions(self):
        original=PriceSource.raw
        from monstera.universe import IST
        t=datetime.fromisoformat(self.frozen["holdouts"][-1]["cohort"]["issued"]).astimezone(IST).date()
        def amended(px,d):
            rows_=original(px,d)
            if d!=t:return rows_
            index=44;v=rows_[index]
            return rows_[:index]+((v[0],"200","201","199","200",v[-1]),)+rows_[index+1:]
        with patch.object(PriceSource,"raw",amended):
            f=freeze(self.plan)
            self.assertEqual(f,self.frozen)
            o=observe(self.plan,f);a=assess(self.plan,f,o)
        self.assertEqual(o["outcomes"][:-1],self.observed["outcomes"][:-1])
        self.assertNotEqual(o["outcomes"][-1],self.observed["outcomes"][-1])
        self.assertNotEqual(a["models"]["bheema"]["mean"],self.assessment["models"]["bheema"]["mean"])
        self.assertEqual(a["readiness"],"NOT_READY")
    def test_missing_late_foreign_outcomes_no_reselection(self):
        for variant in ("missing-label","late-label","foreign-label"):
            p=precommit(variant);f=freeze(p);o=observe(p,f);a=assess(p,f,o)
            self.assertEqual(f["holdouts"],self.frozen["holdouts"])
            self.assertEqual(a["matched"],11);self.assertEqual(len(a["excluded"]),1)
            self.assertEqual(a["excluded"][0]["key"],p["evaluation_roster"][0])
            self.assertEqual(len(o["outcomes"]),12)
            self.assertIsNone(o["outcomes"][0]["label"])
            self.assertFalse(a["all_precommitted_matched"])
            self.assertTrue(all(c.get("block_sensitivity") is None for c in a["comparisons"]))
    def test_missing_issue_context_and_native_gap(self):
        for variant,n in (("missing-context",11),("missing-minute",9)):
            p=precommit(variant);f=freeze(p);o=observe(p,f);a=assess(p,f,o)
            self.assertEqual(len(f["holdouts"]),12);self.assertEqual(len(f["models"]),4)
            self.assertEqual(a["matched"],n);self.assertEqual(a["readiness"],"NOT_READY")
            self.assertEqual(len(a["excluded"]),12-n)
    def test_changed_frozen_or_observation_rejected(self):
        f=copy.deepcopy(self.frozen);f["holdouts"][0]["forecasts"][0]["points"][0]["expected_return"]="-.99"
        with self.assertRaises(ValueError):observe(self.plan,f)
        o=copy.deepcopy(self.observed);o["outcomes"][0]["label"]["realized_return"]=".99"
        with self.assertRaises(ValueError):assess(self.plan,self.frozen,o)
        o=copy.deepcopy(self.observed);o["outcomes"].pop()
        with self.assertRaises(ValueError):assess(self.plan,self.frozen,o)
    def test_freeze_seal_before_observe_and_replay(self):
        with tempfile.TemporaryDirectory() as root:
            with patch("monstera.calibration_gate.observe",side_effect=RuntimeError("interrupted")):
                with self.assertRaises(RuntimeError):run(root)
            j=Journal(Path(root)/"calibration-gate.sqlite3")
            try:self.assertEqual([r[1] for r in rows(j)],["plan","frozen"])
            finally:j.close()
            with self.assertRaises(ValueError):run(root,"status")
            a=run(root);self.assertEqual(a,run(root,"status"))
            with self.assertRaises(ValueError):run(root,variant="late-label")
    def test_reliability_bin_boundaries(self):
        a=reliability([{"probability_positive":D(i)/5,"observed_positive":i%2} for i in range(6)])
        self.assertEqual([x["count"] for x in a],[1,1,1,1,2])
        self.assertEqual(a[-1]["observed_frequency"],D(".5"))

if __name__=="__main__":unittest.main()
