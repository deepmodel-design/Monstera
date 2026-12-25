from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from monstera import bound_evidence as b
from monstera import path_stress as p
from monstera.calibration_gate import MIN_MATCHED
from monstera.contracts import digest
from monstera.journal import Journal
from monstera.ledger import rows

class BoundEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = b.precommit("complete")
        cls.frozen = p.freeze(cls.plan["path_plan"])
        cls.observed = p.observe(cls.plan["path_plan"], cls.frozen)
        cls.result = b.bind(cls.plan, cls.frozen, cls.observed)

    def test_exact_shared_roster_and_vetoes(self):
        r = self.result
        self.assertEqual(r["plan_count"], 144)
        self.assertEqual(r["unique_matched_cohorts"], 12)
        self.assertEqual(len(r["other_horizons"]), 36)
        self.assertEqual(r["deterioration"]["source_assessment_digest"], digest(r["assessment"]))
        self.assertEqual(len({x["candidate_id"] for x in r["candidates"]}), 144)
        self.assertGreater(MIN_MATCHED, 12)
        for c in r["candidates"]:
            self.assertIn("insufficient_calibration_sample", c["vetoes"])
            self.assertIn("historical_not_fresh", c["vetoes"])
            self.assertIn("risk_snapshot_not_bound", c["vetoes"])
            self.assertIn("independent_review_not_bound", c["vetoes"])
            self.assertFalse(c["preview_allowed"])
            self.assertFalse(c["promotion_allowed"])
            self.assertEqual(c["readiness"], "NOT_READY")

    def test_foreign_or_reordered_observation(self):
        for how in ("remove", "reorder", "duplicate", "other"):
            obs = deepcopy(self.observed)
            rs=obs["results"]
            if how=="remove":rs.pop()
            elif how=="reorder":rs[0],rs[1]=rs[1],rs[0]
            elif how=="duplicate":rs[-1]=rs[0]
            else:obs["blocked_other_horizons"].pop()
            with self.assertRaises(ValueError):b.bind(self.plan,self.frozen,obs)

    def test_identity_and_label_mismatch(self):
        for field in ("frozen_plan_digest", "label_digest", "maturity_source", "issue_reference", "count"):
            obs=deepcopy(self.observed)
            if field=="frozen_plan_digest":obs["results"][0][field]="0"*64
            else:obs["results"][0]["path"][field]="foreign"
            with self.assertRaises(ValueError):b.bind(self.plan,self.frozen,obs)

    def test_changed_geometry_even_if_rehashed(self):
        f=deepcopy(self.frozen); o=deepcopy(self.observed)
        r=f["candidates"][0]
        r["plan_digest"]="0"*64
        r["frozen_plan_digest"]=digest({k:v for k,v in r.items() if k!="frozen_plan_digest"})
        o["frozen_digest"]=digest(f)
        o["results"][0]["frozen_plan_digest"]=r["frozen_plan_digest"]
        with self.assertRaises(ValueError):b.bind(self.plan,f,o)

    def test_missing_label_latches_without_replacement(self):
        plan=b.precommit("missing-label")
        f=p.freeze(plan["path_plan"]); o=p.observe(plan["path_plan"],f)
        r=b.bind(plan,f,o)
        self.assertEqual(r["unique_matched_cohorts"],11)
        self.assertEqual(r["plan_count"],144)
        self.assertEqual(r["veto_counts"]["data_hold"],144)
        self.assertEqual(r["veto_counts"]["path_censored"],12)
        self.assertEqual(r["veto_counts"]["unmatched_calibration"],12)

    def test_freeze_precedes_observation_and_recovery(self):
        # Use real derived phases; patch only the interruption and repeated
        # deterministic fixture production to avoid redundant expensive fits.
        with tempfile.TemporaryDirectory() as d:
            with patch.object(p,"freeze",return_value=self.frozen), patch.object(p,"observe",side_effect=RuntimeError("interrupt")):
                with self.assertRaises(RuntimeError):b.run(d)
            j=Journal(Path(d)/"bound-native-evidence.sqlite3")
            try:self.assertEqual([x[1] for x in rows(j)],["plan","frozen"])
            finally:j.close()
            with self.assertRaises(ValueError):b.run(d,"status")
            with patch.object(p,"freeze",return_value=self.frozen), patch.object(p,"observe",return_value=self.observed):
                self.assertEqual(b.run(d),self.result)
                self.assertEqual(b.run(d,"status"),self.result)

if __name__=="__main__":unittest.main()
