import json
import tempfile
import unittest
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from monstera.native_windows import fixture_batch,compose,NATIVE_SCHEMA,INTERVALS
from monstera.universe_demo import fixture_universe
from monstera.universe import screen,IST
from monstera.contracts import digest,Horizon
from monstera.forecast_research import dataset,fit_and_forecast
from monstera.experiment_registry import Experiment,fixture_manifest,build
from monstera.candle_quality import Coverage

class NativeFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        u,cls.at,bars=fixture_universe()
        cls.inst=screen(u,("NSE","BSE"),cls.at,bars)["eligible"][0].instrument
        cls.b=fixture_batch(cls.inst.isin,cls.inst.exchange,cls.inst.symbol,cls.at)
        cls.result=compose(cls.b)

    def test_all_intervals_completed_and_provenance(self):
        r=self.result;self.assertEqual(r.issues,())
        self.assertEqual(tuple(w.interval for w in r.windows),INTERVALS)
        self.assertEqual(r.source_digest,self.b.fingerprint)
        proofs={p["interval"]:p for p in r.proofs}
        for w in r.windows:
            p=proofs[w.interval]
            self.assertEqual(p["window_digest"],digest(w))
            self.assertEqual(len(w.closes),21)
            self.assertLessEqual(p["last_available"],self.at)
            self.assertEqual(w.cutoff,self.at)
        self.assertEqual(proofs["1m"]["last_at"],self.at-timedelta(minutes=1))
        self.assertEqual(proofs["5m"]["last_at"],self.at-timedelta(minutes=5))
        self.assertEqual(proofs["15m"]["last_at"],self.at-timedelta(minutes=15))
        # Last completed hourly bar is the prior genuine final 15-minute bucket.
        hour=proofs["60m"]
        self.assertEqual(hour["last_at"].astimezone(IST).strftime("%Y-%m-%d %H:%M"),"2026-12-23 15:15")
        self.assertEqual(hour["last_available"].astimezone(IST).strftime("%Y-%m-%d %H:%M"),"2026-12-23 15:30")
        self.assertEqual(proofs["day"]["last_at"].astimezone(IST).strftime("%Y-%m-%d"),"2026-12-23")
        self.assertEqual(proofs["week"]["last_at"].astimezone(IST).strftime("%Y-%m-%d"),"2026-12-14")
        self.assertEqual(proofs["month"]["last_at"].astimezone(IST).strftime("%Y-%m-%d"),"2026-11-01")

    def test_scoped_missing_minute_calendar_and_no_fake_holidays(self):
        for variant,valid in (("native-gap",INTERVALS[4:]),("native-calendar-gap",INTERVALS[:4])):
            b=fixture_batch(self.inst.isin,self.inst.exchange,self.inst.symbol,self.at,variant)
            r=compose(b)
            self.assertEqual(tuple(w.interval for w in r.windows),valid)
            self.assertEqual(set(i for i,_ in r.issues),set(INTERVALS)-set(valid))
            self.assertNotEqual(r.source_digest,self.result.source_digest)

    def test_late_or_foreign_batch_and_reconnect_fail_closed(self):
        for b in (replace(self.b,received=self.at+timedelta(seconds=1)),replace(self.b,token=9999)):
            r=compose(b)
            self.assertEqual(r.windows,());self.assertEqual(len(r.issues),7)
        r=compose(replace(self.b,minute_coverage=Coverage(True,True,True,True)))
        self.assertEqual(tuple(w.interval for w in r.windows),INTERVALS[4:])
        self.assertEqual(len(r.issues),4)

    def test_duplicate_future_and_daily_gap(self):
        recent=self.b.minute_rows
        d,raw=recent[-1]
        for changed in (raw+(raw[-1],),raw+((self.at.isoformat(),*raw[-1][1:]),)):
            r=compose(replace(self.b,minute_rows=recent[:-1]+((d,changed),)))
            self.assertEqual(tuple(w.interval for w in r.windows),INTERVALS[4:])
        r=compose(replace(self.b,daily_rows=self.b.daily_rows[:-1]))
        self.assertEqual(tuple(w.interval for w in r.windows),INTERVALS[:4])

    def test_cross_reference_conflict_veto_even_when_current_minute_gap(self):
        daily=self.b.daily_rows;last=daily[-1]
        shifted=last[:-1]+(last[-1]+1,)
        r=compose(replace(self.b,daily_rows=daily[:-1]+(shifted,)))
        self.assertEqual(r.windows,());self.assertEqual(len(r.issues),7)
        recent=self.b.minute_rows;day,raw=recent[-1]
        r=compose(replace(self.b,minute_rows=recent[:-1]+((day,raw[:-1]),),daily_rows=daily[:-1]+(shifted,)))
        self.assertEqual(r.windows,());self.assertTrue(all("disagree" in issue for _,issue in r.issues))

    def test_native_windows_actually_enter_model_feature_path(self):
        manifest=fixture_manifest("native-complete")
        rows,predictions,obs,cs=build(manifest)
        target="FIXTURE_"+self.inst.isin
        native_map={w.interval:w for w in self.result.windows}
        for row in rows:
            if row["target"]!=target:continue
            proof=row["input"]["native"]
            self.assertEqual(proof["source_digest"],manifest["native_sources"][target])
            h=Horizon(row["horizon"])
            hist,toy,_=dataset(target,h,self.at)
            actual=obs[(target,h)][0]
            self.assertEqual(actual.windows,tuple(native_map[i] for i in manifest["horizon_intervals"][h]))
            self.assertNotEqual(digest(actual),digest(toy))
            self.assertEqual(row["input"]["snapshot"],digest(actual))
            if row["profile"]!="vidura":
                f,m=fit_and_forecast(row["profile"],hist,actual)
                self.assertEqual(row["forecast_key"],f.key)
                self.assertEqual(row["model_report"]["input_digest"],m["input_digest"])
                self.assertEqual(m["input_digest"],digest(actual))
                self.assertEqual(predictions[(f.profile,f.key)][0],f)

    def test_native_registry_faults_exact_unscored_cohorts(self):
        for variant,h in (("native-gap","long_term"),("native-calendar-gap","intraday")):
            with tempfile.TemporaryDirectory() as d:
                e=Experiment(Path(d))
                f=e.run("freeze",variant);self.assertEqual(f["schema"],NATIVE_SCHEMA)
                self.assertEqual(f["case_counts"],{"blocked:universe_ineligible":60,"blocked:native_evidence_invalid":15,"fitted_or_passive":5})
                for row in f["cases"]:
                    if row["blocked"]=="native_evidence_invalid":
                        self.assertIsNone(row["input"]["snapshot"])
                        self.assertTrue(row["input"]["native"]["issues"])
                        self.assertIsNone(row["forecast"])
                e.run("review",variant);m=e.run("mature",variant)
                self.assertEqual(m["matched_cohorts"],1);self.assertEqual(m["unscored_cohorts"],15)
                self.assertEqual([r["horizon"] for r in m["cohort_coverage"] if r["matched"]],[h])
                self.assertEqual(m["real_approvals"],0)
                self.assertEqual(m,e.run("status",variant))

    def test_v1_manifest_and_native_variant_isolation(self):
        m=fixture_manifest("complete")
        self.assertEqual(m["schema"],"fixture-integrated-experiment-v1")
        self.assertNotIn("native_sources",m)
        with tempfile.TemporaryDirectory() as d:
            e=Experiment(Path(d));e.run("freeze","complete")
            with self.assertRaises(ValueError):e.run("status","native-complete")

if __name__=="__main__":unittest.main()
