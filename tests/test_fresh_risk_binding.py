from copy import deepcopy
from pathlib import Path
import tempfile,unittest
from unittest.mock import patch
from monstera import fresh_risk_binding as b,path_stress as path,bound_evidence as bound
from monstera.forecast_research import ACTIVE
from monstera.contracts import digest
from monstera.journal import Journal
from monstera.ledger import rows

class FreshRiskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s=b.precommit("complete")
        hp=cls.s["historical"]
        cls.hf=path.freeze(hp["path_plan"]);cls.ho=path.observe(hp["path_plan"],cls.hf)
        cls.hb=bound.bind(hp,cls.hf,cls.ho)
        cls.f=b.issue_fresh(cls.s,cls.hf,cls.ho,cls.hb)
        cls.r=b.bind_capacity(cls.s,cls.hb,cls.f)

    def test_current_distinct_and_no_permission(self):
        historical={c["identity"]["forecast_key"] for c in self.hb["candidates"]}
        self.assertEqual(len(self.f["candidates"]),4);self.assertEqual(len(self.r["other_horizons"]),12)
        for f,r in zip(self.f["candidates"],self.r["risk_bindings"]):
            self.assertNotIn(f["identity"]["forecast_key"],historical)
            self.assertFalse(f["current_outcome_observed"])
            self.assertEqual(r["proof"]["fresh_id"],f["id"])
            self.assertTrue(r["arithmetic_passed"])
            self.assertIn("insufficient_calibration_sample",r["vetoes"])
            self.assertIn("independent_review_not_bound",r["vetoes"])
            self.assertFalse(r["preview_allowed"])
            self.assertFalse(r["promotion_allowed"])

    def test_wrong_roster(self):
        for op in ("remove","duplicate","reorder"):
            f=deepcopy(self.f);rs=f["candidates"]
            if op=="remove":rs.pop()
            elif op=="duplicate":rs[1]=rs[0]
            else:rs[0],rs[1]=rs[1],rs[0]
            with self.assertRaises(ValueError):b.bind_capacity(self.s,self.hb,f)

    def test_rehashed_foreign_plan_and_monitor_rejected(self):
        for field in ("plan_digest","own_monitor_digest","historical_assessment_digest","forecast_digest","model_version","entry_deadline"):
            f=deepcopy(self.f);r=f["candidates"][0];r["identity"][field]="foreign"
            r["id"]=digest(r["identity"])
            with self.assertRaises((ValueError,PermissionError)):b.bind_capacity(self.s,self.hb,f)

    def test_missing_and_stale_capacity(self):
        for v,reason in (("missing-capacity","missing_capacity"),("stale-capacity","stale_capacity"),("foreign-capacity","foreign_capacity"),("expired","expired_or_premature")):
            s=b.precommit(v);f=b.issue_fresh(s,self.hf,self.ho,self.hb);r=b.bind_capacity(s,self.hb,f)
            self.assertIn(reason,r["risk_bindings"][0]["vetoes"])
            self.assertFalse(r["risk_bindings"][0]["arithmetic_passed"])
            self.assertTrue(all(not x["promotion_allowed"] for x in r["risk_bindings"]))

    def test_changed_capacity_after_precommit(self):
        from dataclasses import replace
        from decimal import Decimal as D
        original=b.capacity_fixture
        def changed(spec,p):
            c=original(spec,p)
            return replace(c,cash=D(".7")) if p==ACTIVE[0] else c
        with patch.object(b,"capacity_fixture",side_effect=changed):
            with self.assertRaises(ValueError):b.bind_capacity(self.s,self.hb,self.f)

    def test_historical_deterioration_does_not_disappear(self):
        s=b.precommit("missing-label");hp=s["historical"]
        hf=path.freeze(hp["path_plan"]);ho=path.observe(hp["path_plan"],hf);hb=bound.bind(hp,hf,ho)
        f=b.issue_fresh(s,hf,ho,hb);r=b.bind_capacity(s,hb,f)
        self.assertTrue(all("data_hold" in x["vetoes"] for x in r["risk_bindings"]))
        self.assertEqual(hb["unique_matched_cohorts"],11)

    def test_seal_interruption_and_resume(self):
        with tempfile.TemporaryDirectory() as d:
            with patch.object(path,"freeze",return_value=self.hf),patch.object(path,"observe",return_value=self.ho),patch.object(bound,"bind",return_value=self.hb),patch.object(b,"issue_fresh",return_value=self.f),patch.object(b,"bind_capacity",side_effect=RuntimeError("interrupt")):
                with self.assertRaises(RuntimeError):b.run(d)
            j=Journal(Path(d)/"fresh-risk.sqlite3")
            try:self.assertEqual([r[1] for r in rows(j)],["plan","historical_frozen","historical_observed","historical_bound","fresh_frozen"])
            finally:j.close()
            with self.assertRaises(ValueError):b.run(d,"status")
            with patch.object(path,"freeze",return_value=self.hf),patch.object(path,"observe",return_value=self.ho),patch.object(bound,"bind",return_value=self.hb),patch.object(b,"issue_fresh",return_value=self.f):
                self.assertEqual(b.run(d),b.run(d,"status"))

if __name__=="__main__":unittest.main()
