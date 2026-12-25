import tempfile,unittest,copy
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
from monstera.missed_alerts import run,fixture,VARIANTS,Notice,Reconciliation,AT,MIN,ev
from monstera.journal import Journal
from monstera.ledger import rows,append as normal_append
from monstera.contracts import digest
from monstera.forecast_research import ACTIVE

class MissedAlertsTests(unittest.TestCase):
    def test_complete_counts_and_safe_flags(self):
        with tempfile.TemporaryDirectory() as root:r=run(root)
        s=r["summary"];self.assertEqual(len(s["notices"]),40)
        self.assertEqual(s["counts"],{"accepted_delivery_unknown":4,"acknowledged_historical":4,"attempt_outcome_unknown":8,
                         "delivered_unacknowledged":4,"fresh_local_preview_only":4,"missed_or_suppressed":12,"missing_issue_evidence":4})
        self.assertFalse(s["external_delivery_allowed"]);self.assertFalse(s["actual_trades_inferred"])
        self.assertTrue(all(not x["actionable"] and not x["actual_execution_confirmed"] and not x["old_or_uncertain_retry_allowed"] for x in s["notices"]))
        self.assertEqual(len(s["rejected_fixture_events"]),32)
        for p in ACTIVE:self.assertEqual(sum(x["profile"]==p for x in s["notices"]),10)
        self.assertEqual(sum(x["delivery_established"] for x in s["notices"]),8)
        self.assertEqual(sum(x["acknowledgment_established"] for x in s["notices"]),4)
    def test_all_variants_and_late_receipt(self):
        for v in VARIANTS:
            with tempfile.TemporaryDirectory() as root:
                r=run(root,variant=v);self.assertEqual(r,run(root,"status",v));self.assertEqual(r,run(root,variant=v))
                s=r["summary"]
                if v=="late-receipt":
                    self.assertEqual(sum(x["late_delivery_receipt"] for x in s["notices"]),4)
                    self.assertTrue(all(x["expired"] and not x["actionable"] for x in s["notices"] if x["late_delivery_receipt"]))
                elif v=="missing-acceptance":self.assertEqual(s["counts"].get("accepted_delivery_unknown",0),0)
                elif v=="stale-review":self.assertEqual(sum("stale_review" in x["reasons"] for x in s["notices"]),4)
                elif v in ("foreign-receipt","duplicate-replay"):self.assertEqual(len(s["rejected_fixture_events"]),36)
    def test_tamper_foreign_routes_and_dedup(self):
        f=fixture("complete");ns=tuple(Notice.parse(x) for x in f["notice_roster"])
        with self.assertRaises(PermissionError):replace(ns[0],route="telegram")
        with self.assertRaises(PermissionError):replace(ns[0],recipient="real_phone")
        with self.assertRaises(ValueError):Reconciliation(ns+(ns[0],))
        self.assertNotEqual(ns[0].id,replace(ns[0],route="fixture_local").id)
        self.assertNotEqual(ns[0].id,replace(ns[0],kind="material_update").id)
        r=Reconciliation(ns);e=f["events"][0];bad=copy.deepcopy(e);bad["notice_digest"]="0"*64
        with self.assertRaises(ValueError):r.apply(bad)
        self.assertFalse(r.states)
        self.assertEqual(r.apply(e),"recorded");self.assertEqual(r.apply(e),"idempotent")
        with self.assertRaises(ValueError):r.apply(ev("attempt",AT+MIN,ns[-1]))
    def test_receipt_acceptance_is_not_delivery(self):
        f=fixture("complete");r=Reconciliation(tuple(Notice.parse(x) for x in f["notice_roster"]))
        for e in f["events"]:r.apply(e)
        summary=r.summary(AT+9*MIN)
        for row in summary["notices"]:
            if row["status"] in ("accepted_delivery_unknown","attempt_outcome_unknown"):
                self.assertFalse(row["delivery_established"]);self.assertFalse(row["acknowledgment_established"])
        missing=[x for x in summary["notices"] if "forecast_predates_restart" in x["reasons"]]
        self.assertEqual(len(missing),4);self.assertTrue(all(x["status"]=="missed_or_suppressed" for x in missing))
        with self.assertRaises(ValueError):r.summary(AT)
    def test_crash_mid_event_journal_exact_resume(self):
        with tempfile.TemporaryDirectory() as root,tempfile.TemporaryDirectory() as clean:
            count=0
            def crash(j,kind,payload,old):
                nonlocal count
                count+=1
                if count==16:raise RuntimeError("deliberate interruption")
                return normal_append(j,kind,payload,old)
            with patch("monstera.missed_alerts.append",side_effect=crash):
                with self.assertRaises(RuntimeError):run(root)
            j=Journal(Path(root)/"missed-alerts.sqlite3")
            try:self.assertEqual(len(rows(j)),15)
            finally:j.close()
            with self.assertRaises(ValueError):run(root,"status")
            self.assertEqual(run(root),run(clean))
            self.assertEqual(run(root,"status"),run(root))
            with self.assertRaises(ValueError):run(root,variant="late-receipt")
    def test_old_issue_even_if_unexpired_is_never_actionable(self):
        f=fixture("complete");r=Reconciliation(tuple(Notice.parse(x) for x in f["notice_roster"]))
        for e in f["events"]:r.apply(e)
        s=r.summary(AT+9*MIN)
        old=[x for x in s["notices"] if x["pre_restart_issue"] and not x["expired"]]
        self.assertTrue(old)
        self.assertTrue(all(not x["actionable"] and not x["old_or_uncertain_retry_allowed"] for x in old))
        for e in f["reject_probes"]:
            before=digest(r.summary(AT+9*MIN))
            with self.assertRaises((ValueError,PermissionError)):r.apply(e)
            self.assertEqual(digest(r.summary(AT+9*MIN)),before)
if __name__=="__main__":unittest.main()
