import tempfile, unittest
from pathlib import Path
from copy import deepcopy
from unittest.mock import patch
from monstera import bound_review as m, fresh_risk_binding as fresh, review_protocol as rev
from monstera.forecast_research import ACTIVE
from monstera.contracts import digest
from monstera.ledger import rows
from monstera.journal import Journal

class BoundReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.up=fresh.run(Path(cls.tmp.name)/"native")
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()

    def generate(self,variant="agree",up=None):
        plan=m.prepare(up or self.up,variant)
        state=rev.State(plan["role_roster"])
        for stage in rev.STAGES:state.advance(stage,m.stage_records(plan,state,stage))
        return m.summarize(plan,state)

    def first(self,r):return next(x for x in r["role_results"] if x["profile"]==ACTIVE[0])

    def test_every_fresh_candidate_requires_review_and_veto_preserved(self):
        r=self.generate()
        self.assertEqual(len(r["role_results"]),4);self.assertEqual(len(r["other_horizons"]),12)
        self.assertEqual(r["role_summary"]["required_reviews"],4)
        self.assertEqual(r["role_summary"]["valid_reviews"],4)
        for case in r["role_results"]:
            self.assertTrue(case["fixture_role_agreed"])
            self.assertEqual(case["status"],"objective_veto")
            self.assertIn("quality",case["objective_vetoes"])
            self.assertIn("insufficient_calibration_sample",case["vetoes"])
            self.assertIn("real_independent_review_unavailable",case["vetoes"])
            self.assertEqual(case["readiness"],"NOT_READY")
            self.assertFalse(case["preview_allowed"]);self.assertFalse(case["promotion_allowed"])
        self.assertEqual(r["real_approvals"],0);self.assertEqual(r["model_calls"],0)

    def test_missing_invalid_and_declined_role_results(self):
        variants={"missing-primary":"missing_or_invalid_primary","wrong-case":"missing_or_invalid_primary",
            "missing-review":"missing_or_invalid_review","wrong-primary":"missing_or_invalid_review",
            "late-review":"missing_or_invalid_review","disagree":"unresolved_after_two_attempts",
            "late-correction":"missing_or_invalid_correction","changed-correction":"missing_or_invalid_correction"}
        for variant,outcome in variants.items():
            with self.subTest(variant=variant):
                r=self.generate(variant);a=self.first(r)
                self.assertEqual(a["review_outcome"],outcome)
                self.assertFalse(a["fixture_role_agreed"])
                self.assertIn("fixture_role_agreement_missing",a["vetoes"])
                self.assertLessEqual(a["primary_attempts"],2)
                self.assertEqual(r["role_summary"]["cases"],4)
                self.assertTrue(all(x["readiness"]=="NOT_READY" for x in r["role_results"]))

    def test_successful_correction_never_lifts_objective_veto(self):
        a=self.first(self.generate("corrected-agree"))
        self.assertEqual(a["review_outcome"],"fixture_corrected_agreed")
        self.assertEqual(a["primary_attempts"],2);self.assertEqual(a["valid_review"],2)
        self.assertEqual(a["status"],"objective_veto")
        self.assertIn("insufficient_calibration_sample",a["vetoes"])
        self.assertNotEqual(a["primary1_digest"],a["primary2_digest"])
        self.assertFalse(a["preview_allowed"])

    def test_tampered_or_foreign_upstream_rejected(self):
        for field in ("plan_digest","forecast_digest","model_version","source_digest"):
            with self.subTest(field=field):
                u=deepcopy(self.up)
                c=u["fresh"]["candidates"][0];c["identity"][field]="foreign"
                c["id"]=digest(c["identity"])
                u["report"]["fresh_digest"]=digest(u["fresh"])
                with self.assertRaises((ValueError,PermissionError)):m.prepare(u,"agree")
        for op in ("remove","foreign_capacity","changed_risk_report"):
            u=deepcopy(self.up)
            if op=="remove":u["report"]["risk_bindings"].pop()
            elif op=="foreign_capacity":u["report"]["risk_bindings"][0]["proof"]["capacity_digest"]="0"*64
            else:u["report"]["risk_bindings"][0]["risk_report"]["passed"]=False
            with self.assertRaises(ValueError):m.prepare(u,"agree")

    def test_replay_recovery_separate_journal(self):
        with tempfile.TemporaryDirectory() as d,patch.object(fresh,"run",return_value=self.up):
            root=Path(d);orig=m.stage_records
            def fail(plan,state,stage):
                if stage=="primary-2":raise RuntimeError("interrupted")
                return orig(plan,state,stage)
            with patch.object(m,"stage_records",side_effect=fail):
                with self.assertRaises(RuntimeError):m.run(root)
            j=Journal(root/"bound-review.sqlite3")
            try:self.assertEqual([r[1] for r in rows(j)],["review_plan","primary-1","sol-1"])
            finally:j.close()
            with self.assertRaises(ValueError):m.run(root,"status")
            self.assertEqual(m.run(root),m.run(root,"status"))
            with self.assertRaises(ValueError):m.run(root,variant="missing-review")

    def test_rehashed_review_payload_rejected_on_status(self):
        with tempfile.TemporaryDirectory() as d,patch.object(fresh,"run",return_value=self.up):
            root=Path(d);m.run(root)
            db=root/"bound-review.sqlite3";j=Journal(db)
            try:old=rows(j)
            finally:j.close()
            db.unlink()
            j=Journal(db)
            try:
                for _,kind,payload,_ in old:
                    if kind=="sol-1":payload[0]["agree"]=False
                    j.append(kind,payload)
                self.assertTrue(j.verify())
            finally:j.close()
            with self.assertRaisesRegex(ValueError,"changed sealed role evidence"):m.run(root,"status")

    def test_role_record_digests_bound_to_exact_candidate(self):
        plan=m.prepare(self.up,"agree");state=rev.State(plan["role_roster"])
        for k,c in state.cases.items():
            self.assertEqual(c.evidence,digest(plan["links"][k]["proof"]))
            self.assertEqual(c.fingerprint,plan["links"][k]["case_fingerprint"])
        p=m.stage_records(plan,state,"primary-1");state.advance("primary-1",p)
        r=m.stage_records(plan,state,"sol-1")
        r[0]["primary_digest"]=r[1]["primary_digest"]
        state.advance("sol-1",r)
        self.assertEqual(len(state.r[1]),3)
        self.assertIn("primary_digest_mismatch",state.issues["sol-1"].values())

if __name__=="__main__":unittest.main()
