import tempfile
import unittest
from dataclasses import replace
from datetime import datetime,timedelta
from decimal import Decimal as D
from pathlib import Path
from unittest.mock import patch
from monstera.intraday_fold import (roster_plan,compose_fold,fit_fixture,run,PriceSource,ContextSource,row,
                                    TARGET,H,_cohort)
from monstera.forecast_research import TRAIN,CAL,VALID,fit_and_forecast,ev
from monstera.contracts import digest
from monstera.historical_feasibility import validate_samples,EMBARGO
from monstera.journal import Journal

class ComposedIntradayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan=roster_plan("complete")
        cls.composed,cls.history,cls.current=compose_fold(cls.plan)
        cls.fits=fit_fixture(cls.composed,cls.history,cls.current)

    def test_all_exact_precommitted_folds_and_actual_fits(self):
        plan,c,h=self.plan,self.composed,self.history
        self.assertEqual(len(h),42);self.assertTrue(c["sample_gate"]["complete"])
        self.assertEqual([x["fold"] for x in c["cases"]],["train"]*TRAIN+["calibration"]*CAL+["holdout"]*VALID)
        for p,r,label in zip(plan["roster"],c["cases"],h):
            self.assertEqual(r["key"],p["key"])
            self.assertEqual(r["status"],"completed")
            detail=r["report"]
            self.assertEqual(D(detail["realized"]),D(detail["maturity_price"])/D(detail["issue_price"])-1)
            self.assertEqual(detail["sample"]["feature_digest"],digest(label.snapshot))
            self.assertEqual(detail["sample"]["label_digest"],digest(label))
            self.assertEqual(len(detail["features"]["native"]),4)
            self.assertEqual(len(detail["features"]["context"]["coverage"]),7)
        self.assertTrue(all(a.observed+EMBARGO<=b.snapshot.issued for a,b in zip(h,h[1:])))
        self.assertEqual(len({digest(x.snapshot) for x in h}),42)
        self.assertEqual([x["status"] for x in self.fits["models"]],["fictional_fit_only"]*4)
        self.assertTrue(all(x["metrics"]["training"]==18 and x["metrics"]["calibration"]==12 and x["metrics"]["holdout"]==12 for x in self.fits["models"]))
        self.assertFalse(self.fits["promotion_allowed"]);self.assertFalse(self.fits["historical_eligibility_verified"])
        self.assertEqual(self.fits["passive_forecast"]["profile"],"vidura")
        self.assertIsNone(self.fits["prospective_current_outcome"])

    def test_frozen_holdout_cannot_rewrite_fitted_model(self):
        h=self.history;s=h[-1].snapshot;y=h[-1].realized+D(".03")
        changed=replace(h[-1],realized=y,evidence=ev(s.maturity,"changed-test",digest((TARGET,H,s.maturity,y))))
        a,m=fit_and_forecast("bheema",h,self.current)
        b,n=fit_and_forecast("bheema",h[:-1]+(changed,),self.current)
        self.assertEqual(a.model_version,b.model_version);self.assertEqual(a.scenarios,b.scenarios)
        self.assertNotEqual(m["holdout_mae"],n["holdout_mae"])
        with self.assertRaises(ValueError):fit_fixture(self.composed,h[:-1]+(changed,),self.current)

    def test_future_price_and_context_mutation_not_in_earlier_features(self):
        c=_cohort(self.plan["roster"][0]["cohort"]);p=PriceSource();ctx=ContextSource()
        _,proof,source,bar,prefix=p.windows(c.issued)
        raw=p.raw(c.issued.date());index=44
        # Change only end-of-maturity bar (09:59), never issue prefix.
        old=raw[index];new=(old[0],"200","201","199","200",old[-1])
        p.raw_cache[c.issued.date()]=raw[:index]+(new,)+raw[index+1:]
        _,proof2,source2,bar2,prefix2=p.windows(c.issued)
        self.assertEqual((proof,source,bar,prefix),(proof2,source2,bar2,prefix2))
        label,_=p.label_bar(c.maturity,prefix);self.assertEqual(label.close,D(200))
        expected=self.plan["expected_context_coverage"][digest(c.issued)]
        v=ctx.features(c.issued,expected)
        future=next(r for r in ctx.records if r.stamp.received_at>c.issued)
        ctx.records=tuple(replace(r,stamp=replace(r.stamp,body="later mutated")) if r==future else r for r in ctx.records)
        self.assertEqual(v,ctx.features(c.issued,expected))
        visible=next(r for r in ctx.records if r.stamp.received_at<=c.issued)
        ctx.records=tuple(r for r in ctx.records if r!=visible)
        with self.assertRaises(ValueError):ctx.features(c.issued,expected)

    def test_missing_context_blocks_entire_fold_not_replacement(self):
        plan=roster_plan("missing-context");c,h,now=compose_fold(plan)
        self.assertEqual(c["sample_gate"]["received"],41);self.assertFalse(c["sample_gate"]["complete"])
        self.assertEqual(len(c["cases"]),42)
        blocked=[x for x in c["cases"] if x["status"]=="blocked"]
        self.assertEqual(len(blocked),1);self.assertEqual(blocked[0]["fold"],"holdout")
        result=fit_fixture(c,h,now)
        self.assertTrue(all(x["status"]=="NOT_READY" for x in result["models"]))
        self.assertIsNone(result["passive_forecast"])

    def test_missing_minute_no_fake_outcome(self):
        c=_cohort(self.plan["roster"][TRAIN+CAL]["cohort"])
        p=PriceSource("missing-minute",c.issued.date());ctx=ContextSource()
        with self.assertRaises(ValueError):row(p,ctx,c)

    def test_plan_precommit_before_labels_and_exact_resume(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)
            with patch("monstera.intraday_fold.compose_fold",side_effect=RuntimeError("interrupted")):
                with self.assertRaises(RuntimeError):run(path)
            j=Journal(path/"intraday-fold.sqlite3")
            try:self.assertEqual(j.db.execute("SELECT kind FROM journal").fetchall(),[("plan",)])
            finally:j.close()
            with self.assertRaises(ValueError):run(path,"status")
            # Use already independently verified composition to keep this
            # recovery regression bounded; actual full CLI verified separately.
            with patch("monstera.intraday_fold.compose_fold",return_value=(self.composed,self.history,self.current)):
                out=run(path);self.assertEqual(out,run(path,"status"))
                with self.assertRaises(ValueError):run(path,"status","missing-minute")
                j=Journal(path/"intraday-fold.sqlite3")
                try:j.append("foreign",{"wrong":True});self.assertTrue(j.verify())
                finally:j.close()
                with self.assertRaises(ValueError):run(path,"status")

if __name__=="__main__":unittest.main()
