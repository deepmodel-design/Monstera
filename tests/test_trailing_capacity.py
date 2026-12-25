import tempfile
import subprocess
import sys
import json
import unittest
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal as D
from pathlib import Path
from unittest.mock import patch
from monstera.trailing_capacity import AT,TRAIL,inputs,run,check_capacity,Capacity
from monstera.path_stress import evaluate,TrailingPolicy,STEP
from monstera.journal import Journal
from monstera.ledger import rows
from monstera.forecast_research import ACTIVE

class TrailingCapacityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trails,cls.caps=inputs()
        cls.t={n:evaluate(p,b,AT,AT+30*STEP,trailing=TRAIL) for n,p,b in cls.trails}
        cls.c={(s.profile,n):check_capacity(s,b,now) for n,s,b,now in cls.caps}
    def test_no_retroactive_stop_and_no_widening(self):
        r=self.t["prior_high_only"]
        self.assertEqual(r["status"],"neither")
        e=[x for x in r["events"] if x["kind"]=="trailing_protection_update"]
        self.assertEqual(len(e),1)
        self.assertEqual(e[0]["stop_threshold"],D("1.0388"))
        self.assertEqual(e[0]["effective_from"],AT+2*STEP)
        self.assertEqual(self.t["never_widens"]["events"][-1]["stop_threshold"],D("1.0388"))
    def test_open_gap_touch_ambiguous(self):
        self.assertEqual(self.t["next_bar_gap"]["events"][-1]["adverse_open_gap"],D(".0188"))
        self.assertEqual(self.t["next_bar_gap"]["events"][-1]["phase"],"open")
        self.assertEqual(self.t["next_bar_touch"]["events"][-1]["phase"],"range_touch")
        self.assertEqual(self.t["next_bar_both"]["status"],"ambiguous")
    def test_unknown_entry_high_and_add_and_partial(self):
        for n in ["range_entry_high_unknown","below_activation"]:
            self.assertFalse(any(x["kind"]=="trailing_protection_update" for x in self.t[n]["events"]))
        self.assertEqual(self.t["entry_add_ambiguity"]["status"],"ambiguous")
        self.assertTrue(self.t["partial_then_trail"]["partial_profit_trigger_observed"])
        self.assertTrue(self.t["add_then_trail"]["add_price_trigger_observed"])
        self.assertEqual(self.t["add_then_trail"]["events"][-1]["stop_threshold"],D("1.0388"))
    def test_policy_typed_and_original_behavior(self):
        n,p,b=next(v for v in self.trails if v[0]=="next_bar_touch")
        self.assertEqual(evaluate(p,b,AT,AT+30*STEP)["status"],"neither")
        with self.assertRaises(ValueError):TrailingPolicy(D(".02"),D(".03"))
        with self.assertRaises(ValueError):evaluate(p,b,AT,AT+30*STEP,trailing={})
    def test_aggregate_caps_individual_pass(self):
        for p in ACTIVE:
            for n,k in [("cross_horizon_concentration","aggregate_stock_cap"),("aggregate_adv","aggregate_adv"),("aggregate_sector","aggregate_sector_cap"),("aggregate_cash","aggregate_cash"),("aggregate_position_count","aggregate_position_count"),("aggregate_open","aggregate_open_risk")]:
                r=self.c[p,n]
                self.assertIn(k,r["issues"],(p,n))
                self.assertTrue(all(x["risk"]["passed"] for x in r["candidate_details"]),(p,n))
            self.assertTrue(self.c[p,"small_distinct"]["passed"])
    def test_independent_and_fail_closed(self):
        for p in ACTIVE:
            for n,k in [("alternatives","mutually_exclusive_alternatives"),("sector_conflict","inconsistent_sector"),("foreign_profile","foreign_profile"),
                        ("unbound_state","unbound_capacity"),("stale_capacity","stale_capacity")]:
                self.assertIn(k,self.c[p,n]["issues"])
            for n,k in [("correlated_loss","aggregate_correlated_daily_loss"),("correlated_week","aggregate_correlated_weekly_loss"),("correlated_drawdown","aggregate_correlated_drawdown")]:
                self.assertIn(k,self.c[p,n]["issues"])
        self.assertTrue(all(not r["promotion_allowed"] and not r["actual_data"] and r["readiness"]=="NOT_READY" for r in self.c.values()))
    def test_aggregate_order_does_not_change_capacity(self):
        for n,s,b,now in self.caps:
            original=check_capacity(s,b,now);other=check_capacity(s,tuple(reversed(b)),now)
            # Sector/ADV conflicts are already rejected; diagnostic attribution
            # may depend on which contradictory input appeared first.
            if n!="sector_conflict":
                self.assertEqual(original["issues"],other["issues"],n)
                self.assertEqual(original["gates"],other["gates"],n)
                self.assertEqual(original["correlated_gap_stress"],other["correlated_gap_stress"],n)
    def test_cli_dispatch_and_legacy_demo(self):
        def cli(*args):
            p=subprocess.run([sys.executable,"-m","monstera.cli",*args],capture_output=True,text=True,check=True)
            return json.loads(p.stdout)
        with tempfile.TemporaryDirectory() as r, tempfile.TemporaryDirectory() as demo:
            self.assertEqual(cli("trailing-capacity","--state-dir",r),cli("trailing-capacity","--state-dir",r,"--phase","status"))
            self.assertTrue(cli("demo","--state-dir",demo))
    def test_sealed_plan_before_evaluation_and_resume(self):
        with tempfile.TemporaryDirectory() as r:
            with patch("monstera.trailing_capacity.evaluate",side_effect=RuntimeError("interrupted")):
                with self.assertRaises(RuntimeError):run(r)
            j=Journal(Path(r)/"trailing-capacity.sqlite3")
            try:self.assertEqual([x[1] for x in rows(j)],["plan"])
            finally:j.close()
            with self.assertRaises(ValueError):run(r,"status")
            a=run(r);self.assertEqual(a,run(r,"status"));self.assertEqual(a,run(r))
            self.assertEqual(a["evaluated"]["historical_independent_observations"],0)
            self.assertEqual(len(a["evaluated"]["trailing"]),10)
            self.assertEqual(len(a["evaluated"]["capacity"]),60)

if __name__=="__main__":unittest.main()
