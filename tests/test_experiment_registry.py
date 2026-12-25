import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from monstera.experiment_registry import Experiment,fixture_manifest,build,expected_review
from monstera.forecast import ForecastJournal,fixture_rights
from monstera.forecast_research import ev
from monstera.forecast_worker import _state,PROFILES
from monstera.contracts import digest
from monstera.journal import Journal
from monstera.review_protocol import Cycle

class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.ex=Experiment(self.root)
    def freeze(self,v="complete"):return self.ex.run("freeze",v)
    def review(self,v="complete"):return self.ex.run("review",v)
    def mature(self,v="complete"):return self.ex.run("mature",v)

    def test_complete_exact_universe_and_all_cases(self):
        r=self.freeze()
        self.assertEqual(r["manifest"]["venue_rows"],8)
        self.assertEqual(len(r["manifest"]["members"]),4)
        self.assertEqual(r["manifest"]["historical_excluded"],["INE000A01005"])
        self.assertEqual(r["planned_cases"],80)
        self.assertEqual(r["case_counts"],{"fitted_or_passive":20,"blocked:universe_ineligible":60})
        self.assertEqual(len({x["case"] for x in r["cases"]}),80)
        self.assertEqual(r["unscored_cohorts"],16)
        for p in PROFILES:self.assertEqual(tuple(map(len,_state(self.root,p))),(4,0))
        for x in r["cases"]:
            if x["blocked"]:self.assertIsNone(x["forecast"])
            else:self.assertEqual(set(x["input"]["windows"]),set(r["manifest"]["horizon_intervals"][x["horizon"]]))
        self.assertEqual(r["fixture_reviewed_candidates"],0)
        self.assertFalse(r["promotion_allowed"])
        self.assertEqual(r,self.freeze())

    def test_faults_preserved_exact_review_and_frozen_forecasts(self):
        r=self.freeze("faults")
        self.assertEqual(r["case_counts"],{"fitted_or_passive":14,"blocked:universe_ineligible":60,
                     "blocked:required_interval_missing":5,"blocked:fit_or_chronology_invalid":1})
        missing=[x for x in r["cases"] if x["blocked"]=="required_interval_missing"]
        self.assertTrue(all(x["input"]["snapshot"] is None and "week" not in x["input"]["windows"] for x in missing))
        bad=next(x for x in r["cases"] if x["blocked"]=="fit_or_chronology_invalid")
        self.assertNotEqual(bad["attempted_holdout"],bad["input"]["holdout"])
        a=self.review("faults")
        self.assertEqual(len(a["review_summary"]["results"]),64)
        self.assertEqual(a["review_summary"]["required_reviews"]-a["review_summary"]["valid_reviews"],5)
        # Known ineligible names are objective ordinary rejects, sampled rather
        # than all treated as missing mandatory uncertainty reviews.
        self.assertLess(a["review_summary"]["required_reviews"],64)
        self.assertTrue(all(x["review"]["valid_primary"]==1 for x in a["cases"] if x["blocked"]=="universe_ineligible" and x["profile"]!="vidura"))
        state=Cycle(self.root/"review").state()
        for x in a["cases"]:
            if x["profile"]=="vidura":self.assertIsNone(x["review"])
            else:
                c=state.cases[x["case"]]
                self.assertEqual(c.fingerprint,x["review_case_digest"])
                raw={k:v for k,v in x.items() if k not in ("review_case_digest","review","qualification","fixture_reviewed_candidate")}
                self.assertEqual(c.evidence,digest((digest(a["manifest"]),raw)))
                if x["forecast"]:
                    ff,_=_state(self.root,x["profile"]);self.assertEqual(ff[x["forecast_key"]]["evidence_hash"],c.evidence)
                if x["blocked"]:self.assertEqual(x["review"]["status"],"objective_veto")
                if x["fixture_reviewed_candidate"]:self.assertTrue(x["model_report"]["shortlisted"])
        self.assertEqual(a,self.review("faults"))
        m=self.mature("faults")
        self.assertEqual(m["matched_cohorts"],2)
        self.assertEqual(m["unscored_cohorts"],14)
        self.assertEqual(m["real_approvals"],0)
        self.assertEqual(m,self.mature("faults"))
        self.assertEqual(m,self.ex.run("status","faults"))
        for p in PROFILES:
            f,o=_state(self.root,p);self.assertEqual(set(f),set(o))
        self.assertFalse((self.root/"paper.sqlite3").exists())

    def test_manifest_precommit_survives_fit_failure(self):
        with patch("monstera.experiment_registry.build",side_effect=RuntimeError("fit interrupted")):
            with self.assertRaises(RuntimeError):self.freeze()
        j=Journal(self.root/"experiment.sqlite3")
        try:self.assertEqual(j.db.execute("SELECT kind FROM journal").fetchall(),[("manifest",)])
        finally:j.close()
        self.assertEqual(self.freeze()["phase"],"frozen")

    def test_no_outcome_generation_before_frozen_and_reviewed(self):
        with patch("monstera.experiment_registry._label",side_effect=AssertionError("early label")):
            self.freeze();self.review()
        r=self.mature()
        self.assertEqual(r["matched_cohorts"],4)
        self.assertEqual(r["unscored_cohorts"],12)

    def test_forbidden_phase_and_foreign_root(self):
        with self.assertRaises(ValueError):self.mature()
        with self.assertRaises(ValueError):self.review()
        self.freeze()
        with self.assertRaises(ValueError):self.mature()
        with self.assertRaises(ValueError):self.ex.run("status","faults")
        (self.root/"foreign").write_text("fixture")
        with self.assertRaises(ValueError):self.review()

    def test_restart_partial_freeze_actual_entrypoint(self):
        original=ForecastJournal.freeze
        calls=[]
        def flaky(j,f,e,now):
            if len(calls)==2:raise RuntimeError("interruption")
            calls.append(f.key);return original(j,f,e,now)
        with patch.object(ForecastJournal,"freeze",flaky):
            with self.assertRaises(RuntimeError):self.freeze()
        self.assertEqual(self.ex.run("status")["phase"],"fitted")
        r=self.freeze();self.assertEqual(r["phase"],"frozen")
        self.assertEqual(sum(len(_state(self.root,p)[0]) for p in PROFILES),20)

    def test_restart_partial_maturity_and_review(self):
        self.freeze()
        original=Cycle.commit
        def broken(c,stage,vals):
            if stage=="sol-1":raise RuntimeError("interruption")
            return original(c,stage,vals)
        with patch.object(Cycle,"commit",broken):
            with self.assertRaises(RuntimeError):self.review()
        self.assertEqual(self.ex.run("status")["phase"],"frozen")
        self.review()
        original_observe=ForecastJournal.observe;calls=[]
        def flaky(j,*args):
            if len(calls)==2:raise RuntimeError("interruption")
            calls.append(args[0]);return original_observe(j,*args)
        with patch.object(ForecastJournal,"observe",flaky):
            with self.assertRaises(RuntimeError):self.mature()
        self.assertEqual(self.ex.run("status")["phase"],"reviewed")
        self.assertEqual(self.mature()["matched_cohorts"],4)

    def test_missing_frozen_profile_not_silently_rebuilt(self):
        self.freeze()
        (self.root/"bheema"/"forecast.sqlite3").unlink()
        with self.assertRaises(ValueError):self.review()
        with self.assertRaises(ValueError):self.freeze()

    def test_semantically_valid_foreign_record_rejected(self):
        self.freeze()
        _,predictions,_,_=build(fixture_manifest("complete"))
        f,e=next(iter(predictions.values()))
        from dataclasses import replace
        g=replace(f,model_version="fixture-foreign")
        ForecastJournal(self.root,g.profile,fixture_rights()).freeze(g,ev(g.issued,"foreign",e),g.issued)
        with self.assertRaises(ValueError):self.ex.run("status")

    def test_foreign_review_roster_rejected(self):
        self.freeze()
        manifest=fixture_manifest("complete");cases,_,_,cs=build(manifest)
        Cycle(self.root/"review").begin(cs,digest("foreign"))
        with self.assertRaises(ValueError):self.review()

    def test_registry_semantic_tamper_even_valid_hash_chain(self):
        self.freeze();j=Journal(self.root/"experiment.sqlite3")
        try:
            j.append("reviewed",{"fake":True})
            self.assertTrue(j.verify())
        finally:j.close()
        with self.assertRaises(ValueError):self.ex.run("status")

    def test_early_outcome_is_rejected_even_with_valid_forecast_journal(self):
        self.freeze()
        _,pred,obs,_=build(fixture_manifest("complete"))
        f,_=next(iter(pred.values()))
        from monstera.forecast_research import _label
        label=_label(*obs[(f.target,f.horizon)])
        ForecastJournal(self.root,f.profile,fixture_rights()).observe(f.key,f.target,f.horizon,label.observed,label.realized,label.evidence,label.observed)
        with self.assertRaises(ValueError):self.review()

if __name__=="__main__":unittest.main()
