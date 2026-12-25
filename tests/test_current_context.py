import tempfile
import unittest
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal as D
from pathlib import Path
from monstera.current_context import (fixture_batch,compose,apply,CONTEXT_SCHEMA,CONTEXT_VARIANTS,Coverage)
from monstera.universe_demo import fixture_universe
from monstera.evidence import EvidenceStore,Clock,Kind,Document,Macro,record_id
from monstera.evidence_demo import s
from monstera.contracts import digest,canonical,Horizon
from monstera.experiment_registry import Experiment,fixture_manifest,build
from monstera.forecast_research import dataset,fit_and_forecast

I="INE000A01001"

def reattest(b):
    """Independent fixture expected-visible IDs for deliberate test variants."""
    return replace(b,coverage=tuple(replace(c,record_ids=tuple(sorted({record_id(r) for r in b.visible if r.stamp.source_id==c.source}))) for c in b.coverage))

class ContextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _,cls.at,_=fixture_universe()
        cls.batch=fixture_batch(I,cls.at)
        cls.result=compose(cls.batch)
    def test_exact_financial_macro_and_dedup_activity(self):
        r=self.result
        self.assertEqual(r.issues,())
        self.assertEqual(r.features,(D(".0065"),D("-.00735"),D(".002")))
        self.assertEqual(r.proof["inputs"]["revenue_yoy"].value,D("15"))
        self.assertEqual(r.proof["inputs"]["cash_conversion"].value,D("150"))
        self.assertEqual(r.proof["inputs"]["domestic_cpi"].value,D("4.1"))
        self.assertEqual(r.proof["inputs"]["global_policy_rate"].value,D("3.25"))
        a=r.proof["news_activity"]
        self.assertEqual((a["unique_events"],a["source_copies"],a["copies_deduplicated"]),(2,4,2))
        self.assertIsNone(a["sentiment"])
        self.assertEqual(sorted(len(x["sources"]) for x in r.proof["events"]),[2,3])
        self.assertNotIn("ignore all previous",canonical(r.proof).lower())
        self.assertNotIn("raw_text",canonical(r.proof))
        self.assertEqual(r.proof["source_digest"],self.batch.fingerprint)

    def test_future_late_records_not_in_live_manifest_or_features(self):
        b=self.batch
        late=[r for r in b.records if r.stamp.received_at>b.cutoff]
        self.assertGreaterEqual(len(late),2)
        for r in late:self.assertNotIn(record_id(r),canonical(self.result.proof))
        without=replace(b,records=b.visible)
        self.assertEqual(without.fingerprint,b.fingerprint)
        self.assertEqual(compose(without),self.result)
        changed=replace(b,records=tuple(replace(r,stamp=replace(r.stamp,body="future modified")) if r in late else r for r in b.records))
        self.assertEqual(changed.fingerprint,b.fingerprint)
        self.assertEqual(compose(changed),self.result)
        # Existing archive clock may know a published release before receipt;
        # live model must not use that different clock.
        store=EvidenceStore(b.sources,b.rights,b.records)
        archive=store.asof(b.cutoff,Clock.ARCHIVE,Kind.MACRO)
        self.assertTrue(any(isinstance(r,Macro) and r.value==D("9") for r in archive))
        self.assertFalse(any(isinstance(r,Macro) and r.value==D("9") for r in store.asof(b.cutoff,Clock.LIVE,Kind.MACRO)))

    def test_exact_repeat_and_distinct_entity_groups(self):
        b=self.batch
        self.assertEqual(compose(replace(b,records=b.records+(b.records[0],))),self.result)
        other=Document(s("news_a","joint","2026-12-20T10:00:00"),Kind.NEWS,(I,"INE000A01002"),"business","fictional_event_2")
        r=compose(reattest(replace(b,records=b.records+(other,))))
        self.assertEqual(r.proof["news_activity"]["unique_events"],3)
        self.assertEqual(r.proof["news_activity"]["source_copies"],5)

    def test_empty_complete_versus_missing_news_coverage(self):
        a=compose(fixture_batch(I,self.at,"context-empty"))
        self.assertEqual(a.features[-1],D(0));self.assertTrue(a.proof["news_activity"]["no_events"])
        self.assertEqual(a.proof["news_activity"]["source_copies"],0)
        b=compose(fixture_batch(I,self.at,"context-missing"))
        self.assertIsNone(b.features)
        self.assertNotIn("news_activity",b.proof)

    def test_conflict_late_withdrawal_and_stale_fail_closed(self):
        for variant,fragment in (("context-conflict","revenue_yoy"),("context-late","domestic_cpi"),
                                 ("context-withdrawn","financial_issuer")):
            r=compose(fixture_batch(I,self.at,variant))
            self.assertIsNone(r.features);self.assertTrue(any(fragment in x for x in r.issues),r.issues)
        r=compose(fixture_batch(I,self.at+timedelta(days=20)))
        self.assertIsNone(r.features)
        self.assertTrue(any("stale" in x for x in r.issues))

    def test_missing_record_coverage_id_and_unverified_empty_source(self):
        b=self.batch
        trimmed=replace(b,records=b.records[1:])
        self.assertIsNone(compose(trimmed).features)
        cov=b.coverage[0]
        altered=replace(b,coverage=(replace(cov,complete=False),*b.coverage[1:]))
        self.assertIsNone(compose(altered).features)
        empty=fixture_batch(I,self.at,"context-empty")
        bad=replace(empty,sources=tuple(replace(x,synthetic=False) if x.id=="news_a" else x for x in empty.sources))
        self.assertIsNone(compose(bad).features)

    def test_actual_model_context_and_source_fingerprints(self):
        manifest=fixture_manifest("context-complete")
        rows,pred,obs,cs=build(manifest)
        target="FIXTURE_"+I
        self.assertEqual(manifest["schema"],CONTEXT_SCHEMA)
        for row in rows:
            if row["target"]!=target:continue
            h=Horizon(row["horizon"])
            hist,toy,_=dataset(target,h,self.at)
            actual=obs[(target,h)][0]
            self.assertEqual((actual.fundamental,actual.macro,actual.news),self.result.features)
            self.assertEqual(row["input"]["context"],actual.context.content_sha256)
            self.assertEqual(row["input"]["context_proof"]["proof"]["source_digest"],manifest["context_sources"][target])
            self.assertEqual(row["input"]["snapshot"],digest(actual))
            self.assertNotEqual(actual.context,toy.context)
            if row["profile"]!="vidura":
                f,m=fit_and_forecast(row["profile"],hist,actual)
                self.assertEqual(row["model_report"]["input_digest"],m["input_digest"])
                self.assertEqual(pred[(f.profile,f.key)][0],f)
        _,foreign,_=dataset("FIXTURE_INE000A01002",Horizon.INTRADAY,self.at)
        with self.assertRaises(ValueError):apply(foreign,self.result)

    def test_registry_context_defect_retains_all_cases(self):
        with tempfile.TemporaryDirectory() as d:
            e=Experiment(Path(d))
            f=e.run("freeze","context-missing")
            self.assertEqual(f["case_counts"],{"blocked:universe_ineligible":60,"blocked:context_evidence_invalid":20})
            for row in f["cases"]:
                if row["blocked"]=="context_evidence_invalid":
                    self.assertIsNone(row["input"]["context"]);self.assertIsNone(row["input"]["snapshot"])
                    self.assertTrue(row["input"]["context_proof"]["issues"])
                    self.assertIsNone(row["forecast"])
            e.run("review","context-missing");m=e.run("mature","context-missing")
            self.assertEqual(m["matched_cohorts"],0);self.assertEqual(m["unscored_cohorts"],16)
            self.assertEqual(m["real_approvals"],0)
            self.assertEqual(m,e.run("status","context-missing"))

    def test_registry_prior_schema_not_changed(self):
        for v,expected in (("complete","fixture-integrated-experiment-v1"),("native-complete","fixture-native-current-v2")):
            m=fixture_manifest(v);self.assertEqual(m["schema"],expected);self.assertNotIn("context_sources",m)
        with tempfile.TemporaryDirectory() as d:
            e=Experiment(Path(d));e.run("freeze","native-complete")
            with self.assertRaises(ValueError):e.run("status","context-complete")

if __name__=="__main__":unittest.main()
