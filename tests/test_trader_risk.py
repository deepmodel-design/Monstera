from dataclasses import replace
from decimal import Decimal as D
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from monstera.trader_risk import (suitability,choose,proposal,validate_proposal,fixture_answers,OPTIONS,
    presets,Limits,ProfileRegistry,Pool,Lot,fixture_pool,exposure,profile_impact)
from monstera.journal import Journal


class TraderRiskTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/"risk";self.registry=ProfileRegistry(self.root)
    def test_appetite_capacity_and_no_equity(self):
        a=fixture_answers();a["financial_capacity"]=1
        x=suitability(a)
        self.assertEqual((x["appetite"],x["capacity"],x["recommended"]),(4,1,"low"))
        with self.assertRaises(PermissionError):choose(a,"high")
        self.assertEqual(choose(a,"low")[1],presets()["low"])
        a["liquidity_capacity"]=0
        self.assertEqual(suitability(a)["recommended"],"no_equity_capacity")
        with self.assertRaises(PermissionError):choose(a,"low")
    def test_incomplete_and_boolean_answers(self):
        a=fixture_answers();a.pop("constraints")
        with self.assertRaises(ValueError):suitability(a)
        a=fixture_answers();a["financial_capacity"]=True
        with self.assertRaises(ValueError):suitability(a)
    def test_all_seven_options_default_unavailable(self):
        self.assertEqual(len(OPTIONS),7)
        with self.assertRaises(PermissionError):choose(fixture_answers(),"default")
        for name in ("low","moderate","high","very_high"):
            self.assertEqual(choose(fixture_answers(),name)[1],presets()[name])
        cap=presets()["moderate"]
        self.assertEqual(choose(fixture_answers(2),"custom",cap)[1],cap)
        self.assertEqual(choose(fixture_answers(2),"personal",cap,"FIXTURE_PERSONAL")[1],cap)
        with self.assertRaises(ValueError):choose(fixture_answers(),"personal",cap,"ActualName")
    def test_custom_cannot_relax_any_ceiling(self):
        base=presets()["moderate"]
        for custom in (replace(base,stock_cap=D(".07")),replace(base,cash_floor=D(".25")),
                       replace(base,drawdown_pause=D(".14")),replace(base,adv_fraction=D(".004")),
                       replace(base,max_positions=17)):
            with self.assertRaises(PermissionError):choose(fixture_answers(2),"custom",custom)
        tighter=replace(base,stock_cap=D(".05"),cash_floor=D(".35"))
        self.assertEqual(choose(fixture_answers(2),"custom",tighter)[1],tighter)
    def test_tamper_and_real_mode_rejected(self):
        p=proposal(fixture_answers(),"high");p["answers"]["financial_capacity"]=1
        with self.assertRaises(PermissionError):self.registry.submit(p)
        p=proposal(fixture_answers(),"high");p["live_approved"]=True
        with self.assertRaises(PermissionError):validate_proposal(p)
        p=proposal(fixture_answers(),"high");p["limits"]["stock_cap"]="0.09"
        with self.assertRaises(ValueError):validate_proposal(p)
        self.assertFalse(self.root.exists())
    def test_read_only_and_explicit_selection(self):
        self.assertIsNone(self.registry.status()["fixture_selected"])
        self.assertFalse(self.root.exists())
        p=proposal(fixture_answers(),"high");key=self.registry.submit(p)
        self.assertIsNone(self.registry.status()["fixture_selected"])
        with self.assertRaises(ValueError):self.registry.select_fixture(key,2,"FIXTURE_WRONG")
        r=self.registry.select_fixture(key,1,"FIXTURE_OK")
        self.assertFalse(r["live_approved"])
        before=self.registry.path.read_bytes()
        self.assertEqual(r,self.registry.select_fixture(key,1,"FIXTURE_OK"))
        self.assertEqual(before,self.registry.path.read_bytes())
        self.assertFalse(self.registry.status()["live_approved"])
    def test_profile_version_change_does_not_silently_select(self):
        a=proposal(fixture_answers(),"high");key=self.registry.submit(a)
        self.registry.select_fixture(key,1,"FIXTURE_FIRST")
        b=proposal(fixture_answers(2),"moderate",2,key);bkey=self.registry.submit(b)
        self.assertEqual(self.registry.status()["fixture_selected"]["profile_sha256"],key)
        self.assertEqual(self.registry.status()["latest"]["profile_sha256"],bkey)
        with self.assertRaises(ValueError):self.registry.select_fixture(key,1,"FIXTURE_STALE")
        self.registry.select_fixture(bkey,2,"FIXTURE_SECOND")
        self.assertEqual(self.registry.status()["fixture_selected"]["profile_sha256"],bkey)
        with self.assertRaises(ValueError):self.registry.select_fixture(bkey,2,"FIXTURE_FIRST")
    def test_forged_live_selection_fails_replay(self):
        p=proposal(fixture_answers(),"high");key=self.registry.submit(p)
        j=Journal(self.registry.path)
        try:j.append("fixture_selection_rehearsed",{"reference":"FIXTURE_FORGED","profile_sha256":key,
            "version":1,"status":"FIXTURE_SELECTED_NOT_LIVE","live_approved":True})
        finally:j.close()
        with self.assertRaises(ValueError):self.registry.status()
    def test_pool_aggregate_reconciles_unique_and_outside(self):
        pool=fixture_pool();x=exposure(pool,presets()["moderate"])
        self.assertEqual(x["designated_nav"],D(1000));self.assertEqual(x["unrelated_value"],D(900))
        self.assertEqual(x["unique_stocks"],3);self.assertEqual(x["exposures"]["stock"]["FIXTURE_X"],D(110))
        for dimension in ("stock","sector","group","strategy","horizon","version"):
            self.assertEqual(sum(x["exposures"][dimension].values()),D(400))
        self.assertEqual(x["exposures"]["strategy"]["FIXTURE_STRATEGY_A"],D(195))
        self.assertEqual(x["open_risk"],D(20))
        self.assertIn("liquidity",{b["kind"] for b in x["breaches"]})
        self.assertTrue(x["fixture_increase_blocked"]);self.assertFalse(x["real_risk_increase_allowed"])
    def test_duplicate_lot_or_classification_conflict(self):
        p=fixture_pool()
        with self.assertRaises(ValueError):Pool(p.cash,p.peak_nav,p.lots+(p.lots[0],))
        lots=(p.lots[0],replace(p.lots[1],sector="FIXTURE_CONFLICT"),*p.lots[2:])
        with self.assertRaises(ValueError):Pool(p.cash,p.peak_nav,lots)
        with self.assertRaises(ValueError):replace(p.lots[0],symbol="REAL")
    def test_drawdown_and_cash_gap(self):
        p=fixture_pool()
        # Keep designated marked values fixed, but decrease cash and enlarge peak.
        down=Pool(D(50),D(1000),p.lots)
        info=exposure(down,presets()["moderate"])
        self.assertEqual(info["drawdown_band"],"pause")
        self.assertTrue(info["fixture_increase_blocked"]);self.assertGreater(info["cash_gap"],0)
        self.assertFalse(info["forced_liquidation"])
    def test_exact_cap_and_drawdown_boundaries(self):
        lot=replace(fixture_pool().lots[0],marked_value=D(60),open_risk=D(2),median_daily_value=D(20000))
        p=Pool(D(940),D(1000),(lot,))
        info=exposure(p,presets()["moderate"])
        self.assertEqual(info["breaches"],[])
        self.assertFalse(info["fixture_increase_blocked"])
        # Exactly 6%, 9%, 13% drawdown under the moderate example.
        for nav,band,blocked in ((D(940),"warning",False),(D(910),"reduce",True),(D(870),"pause",True)):
            result=exposure(Pool(nav,D(1000),()),presets()["moderate"])
            self.assertEqual(result["drawdown_band"],band)
            self.assertEqual(result["fixture_increase_blocked"],blocked)
    def test_invalid_money_size_and_precision(self):
        p=fixture_pool()
        with self.assertRaises(ValueError):replace(p.lots[0],marked_value=D("1e13"))
        with self.assertRaises(ValueError):replace(p.lots[0],open_risk=D("0.000000001"))
        with self.assertRaises(ValueError):Pool(D("NaN"),D(1000),())
    def test_profile_impact_no_forced_liquidation(self):
        a=proposal(fixture_answers(),"very_high")
        b=proposal(fixture_answers(2),"moderate",2,a["profile_sha256"])
        result=profile_impact(fixture_pool(),a,b)
        self.assertEqual(result["before"]["designated_nav"],result["after"]["designated_nav"])
        self.assertEqual(result["before"]["exposures"],result["after"]["exposures"])
        self.assertTrue(result["review_required"]);self.assertFalse(result["forced_liquidation"])
        self.assertEqual(result["orders"],[])
        with self.assertRaises(ValueError):profile_impact(fixture_pool(),b,a)
    def test_actual_cli_fixture_idempotent(self):
        args=[sys.executable,"-m","monstera.cli","trader-risk-fixture","--state-dir",str(self.root)]
        a=json.loads(subprocess.check_output(args,text=True));b=json.loads(subprocess.check_output(args,text=True))
        self.assertEqual(a,b)
        self.assertEqual(a["status"]["proposal_count"],2)
        self.assertEqual(a["status"]["selection_count"],1)
        self.assertEqual(a["status"]["fixture_selected"]["option"],"very_high")
        self.assertEqual(a["status"]["latest"]["option"],"moderate")
