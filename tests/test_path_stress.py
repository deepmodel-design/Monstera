import copy,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from collections import Counter
from monstera.path_stress import *
from monstera.intraday_fold import PriceSource
from monstera.universe import IST

class PathStressTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan=precommit("complete");cls.frozen=freeze(cls.plan);cls.observed=observe(cls.plan,cls.frozen)
    def test_exact_native_path_roster(self):
        self.assertFalse(self.frozen["post_issue_path_opened"])
        r=self.observed["results"];self.assertEqual(len(r),144)
        self.assertEqual(len(self.observed["blocked_other_horizons"]),36)
        self.assertEqual(Counter(x["outcome"]["status"] for x in r),{"neither":144})
        self.assertEqual(len({x["path"]["path_digest"] for x in r}),12)
        self.assertTrue(all(x["path"]["count"]==30 and x["outcome"]["entry_observed"] and x["readiness"]=="NOT_READY" for x in r))
        self.assertTrue(all(x["outcome"]["target_before_stop_probability"] is None for x in r))
        self.assertEqual(len(self.observed["summaries"]),12)
        self.assertTrue(all(x["resolved_entered_paths"]==12 and x["calibrated_probability"] is None for x in self.observed["summaries"]))
    def test_freeze_never_derives_holdout_labels(self):
        original=PriceSource.label_bar;calls=[]
        def spy(px,maturity,prefix):
            calls.append(maturity);return original(px,maturity,prefix)
        with patch.object(PriceSource,"label_bar",spy):self.assertEqual(freeze(self.plan),self.frozen)
        self.assertEqual(len(calls),TRAIN+CAL)
        self.assertLess(max(calls),datetime.fromisoformat(self.frozen["candidates"][0]["cohort"]["issued"]))
    def test_gap_ambiguous_and_partial_stress(self):
        s={x["name"]:x["result"] for x in stress_cases()}
        self.assertEqual(s["both_barriers"]["status"],"ambiguous")
        self.assertEqual(s["gap_stop"]["status"],"stop_first")
        self.assertEqual(D(s["gap_stop"]["events"][-1]["adverse_open_gap"]),D(".03"))
        self.assertEqual(s["gap_target"]["status"],"target_first")
        self.assertEqual(s["no_entry"]["status"],"no_entry")
        self.assertEqual(s["entry_gap_through_stop"]["status"],"ambiguous")
        self.assertEqual(s["add_then_stop"]["status"],"stop_first")
        self.assertTrue(s["add_then_stop"]["add_price_trigger_observed"])
        self.assertEqual(s["add_stop_ambiguous"]["status"],"ambiguous")
        self.assertTrue(s["partial_then_stop"]["partial_profit_trigger_observed"])
        self.assertEqual(s["partial_then_stop"]["status"],"stop_first")
        self.assertEqual(s["partial_then_target"]["status"],"target_first")
        self.assertTrue(all(not r["part_of_historical_sample"] for r in stress_cases()))
    def test_all_gap_receipt_and_label_variants(self):
        for variant,n in (("missing-context",12),("missing-minute",36),("missing-label",12),("late-label",12),("foreign-label",12),("path-gap",12),("prefix-rewrite",12)):
            p=precommit(variant);f=freeze(p);o=observe(p,f)
            self.assertEqual(len(o["results"]),144)
            self.assertEqual(sum(x["outcome"]["status"]=="censored" for x in o["results"]),n,variant)
    def test_heldout_path_mutation_changes_only_observation(self):
        t=datetime.fromisoformat(self.frozen["candidates"][-1]["cohort"]["issued"]).astimezone(IST).date()
        original=PriceSource.raw
        def mutated(px,d):
            rows_=original(px,d)
            if d!=t:return rows_
            index=44;v=rows_[index]
            return rows_[:index]+((v[0],"200","201","199","200",v[-1]),)+rows_[index+1:]
        with patch.object(PriceSource,"raw",mutated):
            f=freeze(self.plan)
            self.assertEqual(f,self.frozen)
            o=observe(self.plan,f)
        self.assertEqual(o["results"][:-12],self.observed["results"][:-12])
        self.assertNotEqual(o["results"][-12:],self.observed["results"][-12:])
    def test_bad_path_and_forecast_linkage(self):
        at=datetime.fromisoformat("2026-12-24T04:00:00+00:00");m=at+30*STEP
        flat=tuple(Bar(at+i*STEP,D(1),D(1),D(1),D(1)) for i in range(30))
        with self.assertRaises(ValueError):evaluate(plan_for("single",H,at+10*STEP),flat[:-1],at,m)
        with self.assertRaises(ValueError):evaluate(plan_for("single",H,at+10*STEP),flat[:4]+flat[5:]+flat[-1:],at,m)
        f=copy.deepcopy(self.frozen);r=f["candidates"][0];r["forecast_digest"]="0"*64
        p=dict(r);p.pop("frozen_plan_digest");r["frozen_plan_digest"]=digest(p)
        with self.assertRaises(ValueError):observe(self.plan,f)
    def test_seal_before_path_and_replay(self):
        with tempfile.TemporaryDirectory() as root:
            with patch("monstera.path_stress.observe",side_effect=RuntimeError("interrupted")):
                with self.assertRaises(RuntimeError):run(root)
            j=Journal(Path(root)/"path-stress.sqlite3")
            try:self.assertEqual([r[1] for r in rows(j)],["plan","frozen"])
            finally:j.close()
            with self.assertRaises(ValueError):run(root,"status")
            a=run(root);self.assertEqual(a,run(root,"status"))
            with self.assertRaises(ValueError):run(root,variant="path-gap")
if __name__=="__main__":unittest.main()
