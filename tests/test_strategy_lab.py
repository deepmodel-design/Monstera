"""Adversarial tests for strategy discovery, frozen evaluation and isolation."""
import unittest
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from monstera.strategy_lab import (
    ACTIVE, StrategyCard, candidate_cards, parse_card, ProfileLab, fit_card,
    select_research, run_fixture_lab, run_fixture_cycle, asjson)
from monstera.contracts import Horizon, Stage
from monstera.models import Regime, features
from monstera.validation_demo import histories, make_folds, schedules
from monstera.access import Rights, Use
from monstera.runner import DEFAULT_LEAGUE_CAPITAL
from monstera.journal import Journal

H=Horizon.SWING
RIGHTS={"fixture":Rights("fixture","synthetic",frozenset(Use),True)}

class CardTests(unittest.TestCase):
    def test_independent_cards_and_readable_blend(self):
        cards=[candidate_cards(p,H) for p in ACTIVE]
        self.assertEqual(len({c.id for cs in cards for c in cs}),12)
        self.assertTrue(all(c.profile==p for cs,p in zip(cards,ACTIVE) for c in cs))
        c=cards[0][2];self.assertTrue(c.readable()["regime_overrides"])
        self.assertEqual(c.readable()["stage"],Stage.NOT_READY)
        self.assertIn("Long-only",c.readable()["entry_rule"])
        self.assertEqual(parse_card(asjson(c)),c)

    def test_invalid_and_foreign_rules_rejected(self):
        x=candidate_cards("bheema",H)[0]
        for kwargs in ({"profile":"vidura"},{"base_weights":(D(0),)*5},{"stop_atr":D(9)},{"threshold":D(-1)},{"allowed_regimes":frozenset()}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):replace(x,**kwargs)
        with self.assertRaises(ValueError):candidate_cards("arjuna",H,2,x)

    def test_numeric_duplicate_rule_hash(self):
        x=candidate_cards("bheema",H)[0]
        # Alternate metadata and spelling cannot create a new strategy.
        y=replace(x,title="rename only",base_weights=(D(".3500"),*x.base_weights[1:]),threshold=D("0.0000"))
        self.assertNotEqual(x.id,y.id)
        self.assertEqual(x.rule_hash,y.rule_hash)

    def test_refinement_is_bounded_and_differs_by_generation(self):
        c=candidate_cards("bheema",H)[0]
        one=candidate_cards("bheema",H,2,c)
        two=candidate_cards("bheema",H,3,c)
        self.assertNotEqual(one[1].rule_hash,two[1].rule_hash)
        self.assertEqual(one[1].parent_id,c.id)
        self.assertEqual(one[0],c)

class SelectionTests(unittest.TestCase):
    def test_even_a_passing_synthetic_challenger_never_replaces_model(self):
        cards=candidate_cards("bheema",H)
        def report(c,ret,stress):
            folds=[]
            for i in range(2):
                folds.append({"fold":i,"result":{"net_return":D(ret),"benchmark_net_return":D(".01"),"max_drawdown":D(".01")},
                              "stress_net_return":D(stress),"stress_drawdown":D(".01"),
                              "regime_results":{r.value:{"resolved":10} for r in Regime},
                              "calibration":{"count":120,"brier":D(".10"),"reference_brier":D(".20"),"ece":D(".02")}})
            return {"card_id":c.id,"profile":c.profile,"horizon":c.horizon,"synthetic":True,"folds":folds}
        selection=select_research(cards,(report(cards[0],".02",".015"),report(cards[1],".04",".03"),report(cards[2],".005",".005")))
        self.assertEqual(selection["research_leader"],cards[1].id)
        self.assertEqual(selection["decisions"][1]["status"],"SHADOW_SHORTLIST")
        self.assertEqual(selection["decisions"][2]["status"],"REJECTED")
        self.assertFalse(selection["operational_model_replaced"])
        self.assertEqual(selection["stage"],Stage.NOT_READY)

class LabTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=TemporaryDirectory()
        cls.lab=ProfileLab(cls.tmp.name,"bheema")
        cls.a,cls.b=histories(H)
        cls.folds=make_folds(H,cls.a)
        cls.cards=candidate_cards("bheema",H)
        cls.report=cls.lab.run(cls.cards,cls.a,cls.b,cls.folds,RIGHTS,DEFAULT_LEAGUE_CAPITAL,schedules(),timedelta(seconds=30))
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def run_batch(self,cards=None,rights=RIGHTS,lab=None,folds=None):
        return (lab or self.lab).run(cards or self.cards,self.a,self.b,folds or self.folds,rights,DEFAULT_LEAGUE_CAPITAL,schedules(),timedelta(seconds=30))

    def test_actual_replay_and_shadow_only(self):
        r=self.report
        self.assertEqual(len(r["results"]),3)
        self.assertFalse(r["actual_data"])
        self.assertFalse(r["selection"]["operational_model_replaced"])
        self.assertEqual(r["selection"]["stage"],"NOT_READY")
        self.assertTrue(r["selection"]["fresh_confirmation_required"])
        self.assertTrue(all(len(x["folds"])==2 for x in r["results"]))
        for result in r["results"]:
            for fold in result["folds"]:
                self.assertLess(fold["trained_until"],fold["fold"]["test_start"])
                self.assertTrue(fold["ledger_digest"])
                self.assertTrue(fold["stress_ledger_digest"])
                self.assertEqual(set(fold["regime_results"]),{r.value for r in Regime})
                self.assertGreaterEqual(int(fold["training_samples"]),8)

    def test_same_batch_is_idempotent_and_history_preserved(self):
        st=self.lab.state();before=self.lab.path.read_bytes()
        self.assertEqual(self.run_batch(),self.report)
        self.assertEqual(st,self.lab.state())
        self.assertEqual(before,self.lab.path.read_bytes())
        self.assertTrue(st["graveyard"])
        self.assertTrue(all(d["reasons"] for d in st["graveyard"]))

    def test_reused_holdout_blocked(self):
        newer=candidate_cards("bheema",H,2,self.cards[0])
        with self.assertRaisesRegex(ValueError,"holdout already"):self.run_batch(newer)

    def test_renamed_rules_and_foreign_profile_blocked(self):
        dup=replace(self.cards[0],title="new name")
        with self.assertRaisesRegex(ValueError,"candidate batch"):self.run_batch((self.cards[0],dup))
        with self.assertRaises(ValueError):self.run_batch(candidate_cards("arjuna",H))
        other=ProfileLab(self.tmp.name,"arjuna")
        self.assertFalse(other.state()["completed"])
        with self.assertRaises(ValueError):self.run_batch(lab=other)

    def test_rights_gate_before_evaluation(self):
        denied={"fixture":replace(RIGHTS["fixture"],verified=False)}
        with self.assertRaises(PermissionError):self.run_batch(rights=denied)

    def test_future_model_and_wrong_card_rejected(self):
        m=fit_card(self.cards[0],self.a,self.b,self.folds[0].train_cutoff,RIGHTS)
        early=features(self.a.candles[:21],self.b.candles[:21])
        with self.assertRaises(ValueError):m.predict(self.cards[0],early)
        late=features(self.a.candles[-21:],self.b.candles[-21:])
        with self.assertRaises(ValueError):m.predict(self.cards[1],late)

    def test_frozen_batch_resume_after_failure(self):
        with TemporaryDirectory() as d:
            lab=ProfileLab(d,"bheema")
            with patch("monstera.strategy_lab.evaluate_card",side_effect=RuntimeError("QA interruption")):
                with self.assertRaises(RuntimeError):self.run_batch(lab=lab)
            s=lab.state();self.assertEqual(len(s["plans"]),1);self.assertFalse(s["completed"])
            with self.assertRaisesRegex(ValueError,"holdout already"):
                self.run_batch(candidate_cards("bheema",H,2,self.cards[0]),lab=lab)
            r=self.run_batch(lab=lab)
            self.assertEqual(len(lab.state()["completed"]),1)
            self.assertEqual(r["batch_id"],self.report["batch_id"])

    def test_coordinator_rotates_independent_profiles_and_exhausts(self):
        with TemporaryDirectory() as d:
            first=run_fixture_cycle(d,limit=2,max_generation=1,horizons=(H,))
            self.assertEqual({r["profile"] for r in first["batches"]},{"bheema","arjuna"})
            second=run_fixture_cycle(d,limit=2,max_generation=1,horizons=(H,))
            self.assertEqual({r["profile"] for r in second["batches"]},{"bhisma","yudhishtir"})
            end=run_fixture_cycle(d,limit=2,max_generation=1,horizons=(H,))
            self.assertEqual(end["status"],"fixture_exhausted")
            self.assertFalse(end["batches"])
            self.assertFalse(end["operational_model_replaced"])

    def test_second_generation_is_new_and_keeps_archive(self):
        with TemporaryDirectory() as d:
            first=run_fixture_lab(d,"yudhishtir",H,1)
            second=run_fixture_lab(d,"yudhishtir",H,2)
            self.assertNotEqual(first["batch_id"],second["batch_id"])
            self.assertEqual(len(ProfileLab(d,"yudhishtir").state()["completed"]),2)
            self.assertEqual(run_fixture_lab(d,"yudhishtir",H,1),first)
            self.assertEqual(run_fixture_lab(d,"yudhishtir",H,2),second)
            self.assertFalse(second["selection"]["operational_model_replaced"])

if __name__=="__main__":unittest.main()
