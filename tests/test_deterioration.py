from dataclasses import replace
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from monstera.deterioration import constructed,constructed_case,monitor,constructed_specs,precommit,native,review,run
from monstera.calibration_gate import freeze,observe,MIN_MATCHED
from monstera.forecast_research import ACTIVE
from monstera.journal import Journal
from monstera.ledger import rows

class DeteriorationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p=precommit("complete");cls.f=freeze(cls.p["calibration"]);cls.o=observe(cls.p["calibration"],cls.f);cls.n=native(cls.p,cls.f,cls.o)
    def test_exact_native_history_not_ready(self):
        self.assertEqual(len(self.n["native_matched_cohorts"]),12)
        self.assertEqual(len(self.n["other_horizons"]),12)
        for r in self.n["monitors"]:
            self.assertEqual([x["look"] for x in r["looks"]],[4,8,12])
            self.assertFalse(r["minimum_matched_met"])
            self.assertEqual(r["matched"],12)
            self.assertFalse(r["promotion_allowed"])
        self.assertGreater(MIN_MATCHED,12)
    def test_constructed_paths_and_latches(self):
        rs={(r["result"]["profile"],r["name"]):r["result"] for r in constructed()}
        for p in ACTIVE:
            self.assertEqual(rs[p,"healthy"]["state"],"insufficient_evidence")
            self.assertEqual(rs[p,"one_bad_then_recover"]["state"],"insufficient_evidence")
            self.assertEqual(rs[p,"consecutive_bad"]["state"],"deterioration_freeze")
            self.assertEqual(rs[p,"consecutive_bad"]["looks"][2]["state_after"],"deterioration_freeze")
            self.assertEqual(rs[p,"nonconsecutive_bad"]["state"],"warning")
            self.assertEqual(rs[p,"one_metric_only"]["state"],"insufficient_evidence")
            for k in ("missing_then_complete","late_outcome","unmatched_label"):
                self.assertEqual(rs[p,k]["state"],"data_hold")
            self.assertFalse(rs[p,"healthy"]["new_candidates_allowed"])
            self.assertFalse(rs[p,"consecutive_bad"]["refit_allowed"])
    def test_foreign_duplicate_reordered_rejected(self):
        args,bv=constructed_case(ACTIVE[0],constructed_specs()["healthy"]);p,h,v,expected,scores,baseline=args
        for bad in ((replace(scores[0],profile=ACTIVE[1]),)+scores[1:],(replace(scores[0],version="foreign"),)+scores[1:],scores[::-1],scores+(scores[-1],)):
            with self.assertRaises(ValueError):monitor(p,h,v,expected,bad,baseline,base_version=bv)
        with self.assertRaises(ValueError):monitor(p,h,v,expected[::-1],scores,baseline,base_version=bv)
    def test_profile_isolation(self):
        a,av=constructed_case(ACTIVE[0],constructed_specs()["consecutive_bad"])
        b,bv=constructed_case(ACTIVE[1],constructed_specs()["healthy"])
        self.assertEqual(monitor(*a,base_version=av)["state"],"deterioration_freeze")
        self.assertEqual(monitor(*b,base_version=bv)["state"],"insufficient_evidence")
    def test_native_missing_label_latches_data(self):
        p=precommit("missing-label");f=freeze(p["calibration"]);o=observe(p["calibration"],f);n=native(p,f,o)
        self.assertTrue(all(x["state"]=="data_hold" and x["matched"]==11 for x in n["monitors"]))
    def test_seal_replay_and_review_tampering(self):
        with tempfile.TemporaryDirectory() as root:
            with patch("monstera.deterioration.cal_observe",side_effect=RuntimeError("interrupt")):
                with self.assertRaises(RuntimeError):run(root)
            j=Journal(Path(root)/"deterioration.sqlite3")
            try:self.assertEqual([x[1] for x in rows(j)],["plan","frozen"])
            finally:j.close()
            with self.assertRaises(ValueError):run(root,"status")
            r=run(root);self.assertEqual(r,run(root,"status"))
            self.assertTrue(r["reviewed"]["deterministic_replay_match"])
            e=dict(r["evaluated"]);e["actual_data"]=True
            with self.assertRaises(ValueError):review(r["plan"],r["frozen"],r["observed"],e)
if __name__=="__main__":unittest.main()
