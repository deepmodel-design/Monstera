from copy import deepcopy
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from monstera.contracts import Horizon,digest
from monstera.strategy_catalog import (Catalog,fixture,seal,validate,evaluate,run_fixture,
    local_implementation_sha256,three_months)
from datetime import date
from monstera.journal import Journal

class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/"catalog";self.catalog=Catalog(self.root)
    def test_status_read_only_and_empty_default(self):
        self.assertEqual(self.catalog.status()["approved"],[])
        self.assertFalse(self.root.exists())
        p=fixture();self.catalog.register(p)
        before=self.catalog.path.read_bytes()
        self.assertNotIn("research_packages",self.catalog.status())
        self.assertEqual(self.catalog.path.read_bytes(),before)
    def test_all_profiles_horizons_actual_cli_idempotence(self):
        args=[sys.executable,"-m","monstera.cli","strategy-catalog-fixture","--state-dir",str(self.root)]
        a=json.loads(subprocess.check_output(args,text=True))
        b=json.loads(subprocess.check_output(args,text=True))
        self.assertEqual(a,b);self.assertEqual(a["registered"],16);self.assertEqual(a["refused_reviews"],16)
        self.assertEqual(a["approved"],[]);self.assertEqual(a["ready_for_approval"],[])
        self.assertEqual({r["horizon"] for r in a["research_packages"]},{h.value for h in Horizon})
        j=Journal(self.catalog.path)
        try:self.assertTrue(j.verify());self.assertEqual(j.db.execute("select count(*) from journal").fetchone()[0],32)
        finally:j.close()
    def test_hash_tamper_and_component_mismatch(self):
        p=fixture();p["model"]["weights"][0]="0.5"
        with self.assertRaises(ValueError):self.catalog.register(p)
        p["package_sha256"]=digest({k:v for k,v in p.items() if k!="package_sha256"})
        with self.assertRaises(ValueError):self.catalog.register(p)
        self.assertFalse(self.root.exists())
    def test_real_and_unallowed_fields_rejected(self):
        p=fixture();p["evidence"]["synthetic"]=False
        with self.assertRaises(PermissionError):seal(p)
        for k in ("leverage","shorting","external_ai","order_execution"):
            p=fixture();p["config"][k]=True
            with self.assertRaises(PermissionError):seal(p)
        p=fixture();p["config"]["central_risk_veto_required"]=False
        with self.assertRaises(PermissionError):seal(p)
        p=fixture();p["raw_candles"]=[1,2,3]
        with self.assertRaises(ValueError):seal(p)
        p=fixture();p["model"]["code"]="arbitrary"
        with self.assertRaises(ValueError):seal(p)
    def test_interval_benchmark_and_chronology_gate(self):
        p=fixture();p["config"]["intervals"].pop()
        with self.assertRaises(PermissionError):seal(p)
        p=fixture();p["evidence"]["benchmark"]="fixture-intraday-passive"
        with self.assertRaises(ValueError):seal(p)
        p=fixture();p["evidence"]["calibration_end"]=p["evidence"]["holdout_end"]
        with self.assertRaises(ValueError):seal(p)
        p=fixture();p["evidence"]["independent_observations"]=1
        with self.assertRaises(ValueError):seal(p)
    def test_horizon_and_profile_isolation(self):
        p=fixture();p["profile"]="vidura"
        with self.assertRaises(ValueError):seal(p)
        a=fixture("bheema",Horizon.INTRADAY);b=fixture("arjuna",Horizon.INTRADAY)
        self.assertNotEqual(a["package_sha256"],b["package_sha256"])
        self.catalog.register(a);self.catalog.register(b)
        self.assertEqual(self.catalog.status()["registered"],2)
    def test_partial_and_expired_evidence(self):
        p=fixture();key=self.catalog.register(p)
        r=self.catalog.review(key,1,"2026-07-05","FIXTURE_REVIEW")
        for reason in ("PROSPECTIVE_WINDOW_TOO_SHORT","INSUFFICIENT_INDEPENDENT_OBSERVATIONS","EXPIRED_PACKAGE",
                       "NONPOSITIVE_NET","NO_BENCHMARK_EXCESS","NO_CHALLENGER_EVIDENCE"):
            self.assertIn(reason,r["reasons"])
        self.assertFalse(r["approval_granted"]);self.assertFalse(r["promotion_allowed"])
        self.assertEqual(three_months(date(2025,11,30)),date(2026,2,28))
    def test_good_looking_fictional_evidence_still_denied(self):
        p=fixture("arjuna",Horizon.SWING)
        e=p["evidence"];e.update(prospective_start="2025-10-02",prospective_end="2026-01-02",
            independent_observations=20,prospective_n=20,net_after_cost_tax="0.15",
            benchmark_excess="0.05",risk_adjusted_excess="0.02",stress_net="0.01",challenger_trials=5,rejected_trials=4,
            disjoint_holdout=True,independent_evaluator=True,multiple_testing_control=True,allocation_blend_validated=True)
        p=seal(p);key=self.catalog.register(p)
        r=self.catalog.review(key,1,"2026-01-05","FIXTURE_GOOD_LOOKING")
        self.assertEqual(r["reasons"],["FICTIONAL_EVIDENCE_NOT_ELIGIBLE","REAL_VALIDATION_AND_OWNER_AUTH_UNAVAILABLE"])
        self.assertEqual(self.catalog.status()["approved"],[])
    def test_exact_version_and_immutable_successor(self):
        p=fixture();key=self.catalog.register(p)
        r=self.catalog.review(key,1,"2026-01-05","FIXTURE_FIRST")
        with self.assertRaises(ValueError):self.catalog.review(key,2,"2026-01-05","FIXTURE_OTHER")
        bad=fixture(version=2,parent="0"*64)
        with self.assertRaises(ValueError):self.catalog.register(bad)
        changed=fixture();changed["model"]["weights"][0]="0.5"
        with self.assertRaises(ValueError):self.catalog.register(seal(changed))
        new=fixture(version=2,parent=key);newkey=self.catalog.register(new)
        self.assertNotEqual(key,newkey)
        # Historical review remains unchanged and a fresh review marks old superseded.
        self.assertEqual(r,self.catalog.review(key,1,"2026-01-05","FIXTURE_FIRST"))
        old_again=self.catalog.review(key,1,"2026-01-06","FIXTURE_OLD_AGAIN")
        self.assertIn("SUPERSEDED_VERSION",old_again["reasons"])
        with self.assertRaises(ValueError):self.catalog.review(newkey,2,"2026-01-05","FIXTURE_FIRST")
        self.assertEqual(self.catalog.status()["registered"],2)
    def test_implementation_mismatch_refuses_import(self):
        p=fixture();p["implementation_sha256"]="0"*64;p=seal(p)
        self.assertIn("IMPLEMENTATION_MISMATCH",evaluate(p,"2026-01-05",local_implementation_sha256()))
        with self.assertRaises(ValueError):self.catalog.register(p)
        self.assertFalse(self.root.exists())
    def test_foreign_event_and_approval_forgery_fail_closed(self):
        key=self.catalog.register(fixture())
        j=Journal(self.catalog.path)
        try:j.append("approved",{"package_sha256":key})
        finally:j.close()
        with self.assertRaises(ValueError):self.catalog.status()
    def test_tampered_rejection_replay_refused(self):
        key=self.catalog.register(fixture());r=self.catalog.review(key,1,"2026-01-05","FIXTURE_FIRST")
        j=Journal(self.catalog.path)
        try:
            forged=deepcopy(r);forged["reference"]="FIXTURE_FORGED";forged["approval_granted"]=True
            j.append("approval_review_denied",forged)
        finally:j.close()
        with self.assertRaises(ValueError):self.catalog.status()
