from copy import deepcopy
from pathlib import Path
import tempfile,unittest
from unittest.mock import patch
from monstera import restart_binding as m,bound_review as bound,missed_alerts as alerts
from monstera.ledger import rows
from monstera.journal import Journal
from monstera.forecast_research import ACTIVE

class RestartBindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.u=bound.run(Path(cls.tmp.name)/"source")
        cls.stress=alerts.run(Path(cls.tmp.name)/"stress")
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def decisions(self,variant="restart-before-issue",up=None):
        up=up or self.u
        return m.apply_native(up,m.precommit(up,variant,"complete"))
    def test_fresh_agreement_never_creates_native_notice(self):
        a=self.decisions()
        self.assertEqual(len(a["native_decisions"]),4);self.assertEqual(len(a["other_horizons"]),12)
        self.assertEqual(a["native_notices"],0);self.assertEqual(a["native_reconciliation"]["notices"],[])
        self.assertTrue(all(x["fixture_freshness_ok"] and x["current_review_agreement"] for x in a["native_decisions"]))
        for x in a["native_decisions"]:
            self.assertIn("insufficient_calibration_sample",x["vetoes"])
            self.assertIn("native_preview_not_authorized",x["vetoes"])
            self.assertEqual(x["status"],"blocked_native_no_preview")
            self.assertIsNone(x["notice_id"]);self.assertFalse(x["retry_allowed"])
    def test_postrestart_review_cannot_renew_old_forecast(self):
        a=self.decisions("restart-after-issue")
        for x in a["native_decisions"]:
            self.assertTrue(x["current_review_agreement"])
            self.assertIn("forecast_predates_restart",x["freshness_vetoes"])
            self.assertNotIn("review_predates_restart",x["freshness_vetoes"])
            self.assertFalse(x["preview_allowed"])
        a=self.decisions("review-before-restart")
        self.assertTrue(all("review_predates_restart" in x["freshness_vetoes"] for x in a["native_decisions"]))
    def test_offline_future_stale_expiry(self):
        for v,reason in (("offline","offline"),("stale-review","stale_review"),("expired","expired"),("premature","issue_not_yet_occurred")):
            with self.subTest(v=v):
                a=self.decisions(v)
                self.assertTrue(all(reason in x["freshness_vetoes"] and not x["fixture_freshness_ok"] for x in a["native_decisions"]))
                self.assertEqual(a["native_notices"],0)
                if v=="premature":
                    self.assertTrue(all("risk_evaluation_not_yet_occurred" in x["freshness_vetoes"] and not x["current_review_agreement"] for x in a["native_decisions"]))
    def test_foreign_candidate_and_role_tampering_rejected(self):
        for f in ("forecast_digest","risk_binding_id","plan_digest","review1_digest"):
            u=deepcopy(self.u);x=u["report"]["role_results"][0]
            if f=="review1_digest":x[f]="0"*64
            else:x["evidence"][f]="0"*64
            with self.assertRaises(ValueError):m.precommit(u,"restart-before-issue","complete")
        u=deepcopy(self.u);u["report"]["role_results"].pop()
        with self.assertRaises(ValueError):m.precommit(u,"restart-before-issue","complete")
        p=m.precommit(self.u,"restart-before-issue","complete");p["asof"]="2026-12-24T09:30:00+00:00"
        with self.assertRaises(ValueError):m.apply_native(self.u,p)
    def test_stress_bound_is_isolated_and_receipt_summary_is_not_execution(self):
        p=m.precommit(self.u,"restart-before-issue","complete")
        a=m.bind_stress(p,self.stress)
        self.assertEqual(a["notice_count"],40)
        self.assertFalse(a["native_candidate_binding"])
        self.assertFalse(a["actual_transport"]);self.assertFalse(a["actual_execution"])
        x=deepcopy(self.stress);x["summary"]["notices"][0]["actual_execution_confirmed"]=True
        with self.assertRaises(ValueError):m.bind_stress(p,x)
    def test_immutable_resume_and_status(self):
        with tempfile.TemporaryDirectory() as d,patch.object(bound,"run",return_value=self.u),patch.object(alerts,"run",return_value=self.stress):
            root=Path(d)
            with patch.object(m,"bind_stress",side_effect=RuntimeError("interrupted")):
                with self.assertRaises(RuntimeError):m.run(root)
            j=Journal(root/"restart-binding.sqlite3")
            try:self.assertEqual([r[1] for r in rows(j)],["plan","lifecycle","lifecycle","native_blocked_decisions"])
            finally:j.close()
            with self.assertRaises(ValueError):m.run(root,"status")
            self.assertEqual(m.run(root),m.run(root,"status"))
            with self.assertRaises(ValueError):m.run(root,variant="offline")
            db=root/"restart-binding.sqlite3";j=Journal(db)
            try:old=rows(j)
            finally:j.close()
            db.unlink();j=Journal(db)
            try:
                for _,kind,payload,_ in old:
                    if kind=="native_blocked_decisions":payload["native_notices"]=1
                    j.append(kind,payload)
                self.assertTrue(j.verify())
            finally:j.close()
            with self.assertRaisesRegex(ValueError,"changed sealed restart evidence"):m.run(root,"status")

if __name__=="__main__":unittest.main()
