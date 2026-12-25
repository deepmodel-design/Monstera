import json
import shutil
import tempfile
import unittest
from pathlib import Path
from monstera.requirements_audit import inspect

ROOT=Path(__file__).resolve().parents[1]


class RequirementsAudit(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        manifest=json.loads((ROOT/"docs/requirements_inventory.json").read_text())
        names=set(manifest["common"])
        for row in manifest["rows"]:
            names.update(row["evidence"])
        names.add("docs/requirements_inventory.json")
        for name in names:
            p=self.root/name
            p.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(ROOT/name,p)

    def test_actual_review_inventory(self):
        r=inspect(ROOT)
        self.assertEqual(len(r["rows"]),24)
        self.assertEqual(r["review_required"],0)
        self.assertEqual(r["readiness"],"NOT_READY")
        self.assertIn(("path_stress","calibration_gate"), r["direct_import_edges"])
        self.assertNotIn(("missed_alerts","deterioration"),r["direct_import_edges"])
        for edge in (
            ("bound_evidence","path_stress"),
            ("fresh_risk_binding","bound_evidence"),
            ("bound_review","fresh_risk_binding"),
            ("budget_governor","bound_review"),
            ("governed_report","budget_governor"),
            ("governed_report","restart_binding"),
            ("governed_snapshot","governed_report"),
            ("governed_backup","governed_report"),
        ):
            self.assertIn(edge,r["direct_import_edges"])
        self.assertEqual(r["reviewed_head"],"72ded2f5a3e4141bf0f9492895f136c094c90a1d")
        self.assertEqual(next(x for x in r["rows"] if x["id"]=="cost")["reviewed_classification"],"F/P/B")

    def test_changed_and_removed_evidence(self):
        p=self.root/"monstera/missed_alerts.py"
        p.write_text(p.read_text()+"\n# changed\n")
        (self.root/"tests/test_missed_alerts.py").unlink()
        r=inspect(self.root)
        self.assertEqual(r["review_required"],1)
        row=next(x for x in r["rows"] if x["id"]=="restart")
        self.assertEqual(row["status"],"REVIEW_REQUIRED")
        self.assertEqual(row["changed_or_missing"],
                         ["monstera/missed_alerts.py","tests/test_missed_alerts.py"])

    def test_missing_declared_command_and_common_drift(self):
        p=self.root/"monstera/cli.py"
        p.write_text(p.read_text().replace('add_parser("missed-alerts")','add_parser("different")'))
        r=inspect(self.root)
        self.assertEqual(r["review_required"],24)
        row=next(x for x in r["rows"] if x["id"]=="restart")
        self.assertEqual(row["missing_commands"],["missed-alerts"])
        self.assertEqual(r["readiness"],"NOT_READY")

    def test_manifest_cannot_escape_root(self):
        p=self.root/"docs/requirements_inventory.json"
        m=json.loads(p.read_text())
        m["common"]["../outside"]="bad"
        p.write_text(json.dumps(m))
        with self.assertRaises(ValueError):
            inspect(self.root)
