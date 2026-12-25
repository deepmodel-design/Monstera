import unittest,tempfile
from datetime import datetime,timedelta
from decimal import Decimal as D
from dataclasses import replace
from pathlib import Path
from monstera.candidate_contract import *
from monstera.contracts import digest

class CandidateContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest=precommit("complete")
        cls.result=compose(cls.manifest)
        cls.at=datetime.fromisoformat(cls.manifest["source_manifest"]["cutoff"])
    def test_complete_grid_and_exact_source(self):
        result=self.result;items=result["candidates"]
        self.assertEqual(len(items),192)
        self.assertEqual(len(set(x["candidate_digest"] for x in items)),192)
        self.assertEqual(result["market"]["regime"],"uptrend")
        self.assertEqual(sum(x["forecast_key"] is not None for x in items),48)
        self.assertTrue(all(x["readiness"]=="NOT_READY" and x["target_before_stop_probability"] is None and not x["real_approved"] for x in items))
        self.assertGreater(result["counts"]["objective_veto"],0)
        self.assertGreater(result["counts"]["deferred_unqualified_path_and_calibration"],0)
        for x in items:
            c=x.copy();d=c.pop("candidate_digest");self.assertEqual(d,digest(c))
            if x["forecast_key"]:
                self.assertEqual([s["name"] for s in x["scenarios"]],["bear","base","bull"])
                self.assertEqual(sum(D(s["probability"]) for s in x["scenarios"]),1)
                self.assertTrue(all(D(a["terminal_return"])<D(b["terminal_return"]) for a,b in zip(x["scenarios"],x["scenarios"][1:])))
                self.assertEqual(sum(D(l["stressed_loss_fraction"]) for l in x["arithmetic"]["legs"]),D(x["arithmetic"]["gross_stressed_loss"]))
    def test_regime_missing_late_and_all_four_states(self):
        for variant,expected in (("missing-benchmark",None),("late-benchmark",None),("volatile","volatile")):
            b=benchmark_source(self.at,variant)
            self.assertEqual(regime(self.at,b,digest(b))["regime"],expected)
        b=benchmark_source(self.at,"complete")
        for trend,expect in ((D("-.25"),"downtrend"),(D(0),"sideways")):
            revised=[]
            for i,c in enumerate(b):
                value=D(100)+D(i)*trend
                revised.append(BenchmarkClose(c.at,value,replace(c.evidence,content_sha256=digest((c.at,value)))))
            b2=tuple(revised)
            self.assertEqual(regime(self.at,b2,digest(b2))["regime"],expect)
        self.assertIsNone(regime(self.at,b,digest("different"))["regime"])
        with self.assertRaises(ValueError):replace(b[0],close=D(9))
    def test_fail_closed_source_market_and_review(self):
        for variant in ("missing-benchmark","late-benchmark","volatile","context-missing"):
            r=compose(precommit(variant))
            self.assertEqual(r["counts"],{"objective_veto":192})
            self.assertEqual(len(r["candidates"]),192)
        r=review(self.result,"complete")
        self.assertEqual(r["summary"]["required_reviews"],32)
        self.assertEqual(r["summary"]["valid_reviews"],32)
        self.assertEqual(r["real_reviews"],0)
        fault=review(self.result,"late-review")
        self.assertEqual(fault["summary"]["required_reviews"],32)
        self.assertEqual(fault["summary"]["valid_reviews"],16)
        self.assertEqual(fault["real_approvals"],0)
    def test_risk_gross_and_no_averaging_down(self):
        at=self.at;plan=plan_for("favorable_add",Horizon.LONG,at+timedelta(minutes=10))
        state=RiskState(D(".8"),D(0),D(".1"),D(".002"),D(0),D(0),D(0),D(20),2)
        r=evaluate_risk("yudhishtir",plan,state,D(".056"),at,at)
        self.assertEqual(r["gross_stressed_loss"],sum(x["stressed_loss_fraction"] for x in r["legs"]))
        self.assertGreater(r["gross_stressed_loss"],0)
        self.assertIn("trade_risk",evaluate_risk("yudhishtir",plan,state,D(".07"),at,at)["issues"])
        self.assertIn("expiry",evaluate_risk("yudhishtir",plan,state,D(".056"),plan.expiry,at)["issues"])
        blocked=evaluate_risk("yudhishtir",plan,replace(state,cash=D(".01"),sector=D(".2"),adv=D(1),drawdown=D(".1"),day_loss=D(".01"),week_loss=D(".02"),positions=15,open_risk=D(".015")),D(".056"),at,at)
        self.assertTrue({"cash","sector_cap","adv","drawdown","daily_loss","weekly_loss","position_count","open_risk"}<=set(blocked["issues"]))
        with self.assertRaises(ValueError):replace(plan,entry=(plan.entry[0],replace(plan.entry[1],price=D(".99"),stop=D(".95"))))
        with self.assertRaises(ValueError):replace(plan,exit=(ExitLeg("target",D(1),D("1.01")),))
    def test_seal_replay_and_foreign_state(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(ValueError):run(root,"status")
            a=run(root)
            self.assertEqual(a,run(root,"status"))
            self.assertEqual(a,run(root))
            with self.assertRaises(ValueError):run(root,variant="volatile")
            Path(root,"foreign").write_text("not allowed")
            with self.assertRaises(ValueError):run(root)
    def test_review_bundle_mutation(self):
        import copy
        for rehash in (False,True):
            changed=copy.deepcopy(self.result)
            row=changed["candidates"][0]
            row["status"]="tampered"
            if rehash:
                payload=row.copy();payload.pop("candidate_digest");row["candidate_digest"]=digest(payload)
            with self.assertRaises(ValueError):review(changed,"complete")
        changed=copy.deepcopy(self.result);changed["candidates"].pop()
        with self.assertRaises(ValueError):review(changed,"complete")
    def test_manifest_mutation(self):
        m=dict(self.manifest);m["grid"]=m["grid"][:-1]
        with self.assertRaises(ValueError):compose(m)
