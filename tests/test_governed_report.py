from copy import deepcopy
from pathlib import Path
import tempfile,unittest
from unittest.mock import patch
from monstera import governed_report as m,budget_governor as budget,fresh_risk_binding as fresh,bound_review as bound
from monstera.contracts import digest
from monstera.journal import Journal
from monstera.ledger import rows
from monstera.forecast_research import ACTIVE

class GovernedReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.up=fresh.run(Path(cls.tmp.name)/"native")
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def source(self,variant="complete",review_variant="agree"):
        p=budget.plan_for(self.up,variant,review_variant);events=[]
        r=budget.execute(p,lambda k,v:events.append((k,v)))
        return {"plan":p,"report":r},[v for k,v in events if k=="role_stage"]
    def compose(self,variant="complete",review_variant="agree",rv="restart-before-issue"):
        s,st=self.source(variant,review_variant)
        # Composition must not generate even a deterministic missing role.
        with patch.object(bound,"stage_records",side_effect=AssertionError("unmetered role reconstruction")):
            return m.compose(s,st,m.precommit(s,st,rv))
    def test_complete_actual_role_records_and_no_notices(self):
        r=self.compose()
        self.assertEqual(r["valid_role_work"],8);self.assertTrue(r["coverage_complete"])
        self.assertEqual(r["native_notice_count"],0);self.assertEqual(len(r["other_horizons"]),12)
        self.assertTrue(all(x["status"]=="NOT_READY" and x["notice_id"] is None and not x["preview_allowed"] for x in r["profile_decisions"]))
        self.assertIsNone(r["actual_bill"])
        self.assertEqual(r["shared_fixture_resources"]["consumed_fixture"]["input_tokens"],5040)
    def test_budget_caps_and_omissions_never_reconstructed(self):
        for v,valid in (("profile-review-cap",7),("shared-review-cap",6),("unknown-usage",6),("overrun",3),("underreported",3),("stale",0)):
            with self.subTest(v=v):
                r=self.compose(v)
                self.assertFalse(r["coverage_complete"]);self.assertEqual(r["valid_role_work"],valid)
                self.assertEqual(sum(y["role_valid"] for x in r["profile_decisions"] for y in x["work_coverage"]),valid)
                self.assertTrue(all("required_budget_role_coverage_incomplete" in x["vetoes"] for x in r["profile_decisions"]))
                self.assertEqual(r["native_notice_count"],0)
                if v in ("overrun","underreported"):
                    self.assertTrue(r["budget_quarantined"])
                    self.assertTrue(all("budget_quarantined" in x["vetoes"] for x in r["profile_decisions"]))
    def test_restart_applies_to_actual_budget_role_state(self):
        r=self.compose("complete","corrected-agree","restart-after-issue")
        self.assertEqual(r["valid_role_work"],10)
        self.assertTrue(all("forecast_predates_restart" in x["freshness_vetoes"] for x in r["profile_decisions"]))
        r=self.compose("profile-review-cap","agree","restart-after-issue")
        first=next(x for x in r["profile_decisions"] if x["profile"]==ACTIVE[0])
        self.assertIn("no_current_agreed_fixture_review",first["freshness_vetoes"])
        self.assertIn("profile_required_role_work_incomplete",first["vetoes"])
    def test_tampering_evidence_and_coverage_rejected(self):
        s,st=self.source()
        for what in ("foreign_role","omitted_role","foreign_work","coverage_count","result_digest"):
            with self.subTest(what=what):
                ss=deepcopy(s);ee=deepcopy(st)
                if what=="foreign_role":ee[1]["records"][0]["primary_digest"]="0"*64
                elif what=="omitted_role":ee[0]["records"].pop()
                elif what=="foreign_work":ss["report"]["budget"]["work"][0]["work"]["profile"]="foreign"
                elif what=="coverage_count":ss["report"]["valid_work_count"]+=1
                else:ss["report"]["budget"]["work"][0]["result_digest"]="0"*64
                with self.assertRaises((ValueError,PermissionError)):m.precommit(ss,ee,"restart-before-issue")
        p=m.precommit(s,st,"restart-before-issue");p["role_records_digest"]="0"*64
        with self.assertRaises(ValueError):m.compose(s,st,p)
    def test_actual_budget_journal_and_immutable_report(self):
        with tempfile.TemporaryDirectory() as d,patch.object(fresh,"run",return_value=self.up):
            r=m.run(d,budget_variant="profile-review-cap")
            self.assertEqual(r,m.run(d,"status",budget_variant="profile-review-cap"))
            j=Journal(Path(d)/"governed-report.sqlite3")
            try:old=rows(j)
            finally:j.close()
            self.assertEqual([r[1] for r in old],["composition_plan","metered_role_records","report"])
            self.assertEqual(r["plan"]["role_records_digest"],digest(old[1][2]))
            with self.assertRaises(ValueError):m.run(d,"status",budget_variant="complete")
            db=Path(d)/"governed-report.sqlite3";db.unlink();j=Journal(db)
            try:
                for _,kind,payload,_ in old:
                    if kind=="report":payload["native_notice_count"]=1
                    j.append(kind,payload)
                self.assertTrue(j.verify())
            finally:j.close()
            with self.assertRaisesRegex(ValueError,"changed sealed governed report evidence"):m.run(d,"status",budget_variant="profile-review-cap")

if __name__=="__main__":unittest.main()
