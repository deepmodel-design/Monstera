import unittest,tempfile,pathlib,json,subprocess,sys
from dataclasses import replace,FrozenInstanceError
from datetime import datetime,date,timedelta
from decimal import Decimal as D
from monstera.evidence import *
from monstera.evidence_demo import fixture,t,s,I,save_fixture,run
from monstera.fundamentals import ResearchView
from monstera.ingest import load_manifest

QSTART=date(2026,7,1);QEND=date(2026,9,30)
QUERY=(I,Scope.CONSOLIDATED,Period.QUARTER,QSTART,QEND)
BEFORE=t("2026-11-23T12:00:00");AFTER=t("2026-12-24T12:00:00")

class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.st=fixture()
        self.old,self.orig,self.rev,self.balance,self.m,self.mr,self.g,self.a,self.b,self.c=self.st.records
    def view(self,at=BEFORE,store=None,clock=Clock.LIVE):return ResearchView(store or self.st,at,clock)
    def append(self,*rs):return self.st.append(*rs)
    def test_financial_original(self):self.assertEqual(self.view().facts(*QUERY,Metric.REVENUE).value,D("1250000000"))
    def test_financial_revision(self):self.assertEqual(self.view(AFTER).facts(*QUERY,Metric.REVENUE).value,D("1150000000"))
    def test_yoy_before(self):self.assertEqual(self.view().yoy(*QUERY,Metric.REVENUE).value,D("25"))
    def test_yoy_after(self):self.assertEqual(self.view(AFTER).yoy(*QUERY,Metric.REVENUE).value,D("15"))
    def test_fcf(self):self.assertEqual(self.view().free_cash_flow(*QUERY).value,D("110000000"))
    def test_cash_conversion(self):
        self.assertEqual(self.view().cash_conversion(*QUERY).value,D("120"))
        self.assertEqual(self.view(AFTER).cash_conversion(*QUERY).value,D("150"))
    def test_missing_is_none(self):
        x=self.view().facts(*QUERY,Metric.OPERATING_PROFIT);self.assertIsNone(x.value);self.assertIsNotNone(x.reason)
    def test_no_prepublication(self):
        self.assertIsNone(self.view(t("2026-10-24T09:59:59")).facts(*QUERY,Metric.PAT).value)
    def test_live_receipt_delay(self):
        self.assertIsNone(self.view(t("2026-10-24T10:30:00")).facts(*QUERY,Metric.PAT).value)
    def test_archive_verified_original_release(self):
        self.assertEqual(self.view(t("2026-10-24T10:30:00"),clock=Clock.ARCHIVE).facts(*QUERY,Metric.PAT).value,D("150000000"))
    def test_archive_unverified_uses_receipt(self):
        o=replace(self.orig,stamp=replace(self.orig.stamp,archived_release_verified=False))
        st=EvidenceStore(tuple(self.st.sources.values()),tuple(self.st.rights.values()),(o,))
        self.assertIsNone(self.view(t("2026-10-24T10:30:00"),st,Clock.ARCHIVE).facts(*QUERY,Metric.PAT).value)
    def test_exact_boundary(self):
        self.assertEqual(self.view(self.orig.stamp.received_at).facts(*QUERY,Metric.PAT).value,D("150000000"))
    def test_no_standalone_mix(self):
        self.assertIsNone(self.view().facts(I,Scope.STANDALONE,Period.QUARTER,QSTART,QEND,Metric.PAT).value)
    def test_no_half_mix(self):
        self.assertIsNone(self.view().facts(I,Scope.CONSOLIDATED,Period.HALF,date(2026,4,1),QEND,Metric.PAT).value)
    def test_stock_flow_separate(self):
        b=self.view().facts(I,Scope.CONSOLIDATED,Period.POINT,QEND,QEND,Metric.EQUITY)
        self.assertEqual(b.value,D("800000000"))
        with self.assertRaises(ValueError):replace(self.orig,facts=(Fact(Metric.DEBT,D(100),Unit.INR),))
    def test_bad_period(self):
        with self.assertRaises(ValueError):replace(self.orig,start=date(2026,4,1))
    def test_unit_normalization(self):
        self.assertEqual(Fact(Metric.REVENUE,D("2"),Unit.INR_LAKH).normalized,(D(200000),Unit.INR))
        self.assertEqual(Fact(Metric.NIM,D("570"),Unit.BPS).normalized,(D("5.7"),Unit.PERCENT))
    def test_unit_mismatch(self):
        with self.assertRaises(ValueError):Fact(Metric.EPS,D(1),Unit.INR_CRORE)
    def test_nonpositive_share(self):
        with self.assertRaises(ValueError):Fact(Metric.SHARES,D(0),Unit.COUNT)
    def test_bad_capex(self):
        with self.assertRaises(ValueError):Fact(Metric.CAPEX,D(-1),Unit.INR)
    def test_nan(self):
        with self.assertRaises(ValueError):Fact(Metric.PAT,D("NaN"),Unit.INR)
    def test_future_period(self):
        with self.assertRaises(ValueError):replace(self.orig,start=date(2027,7,1),end=date(2027,9,30))
    def test_missing_prior_year(self):
        self.assertIsNone(self.view().yoy(*QUERY,Metric.CFO).value)
    def test_nonpositive_base(self):
        old=replace(self.old,facts=(Fact(Metric.REVENUE,D(0),Unit.INR),))
        st=EvidenceStore(tuple(self.st.sources.values()),tuple(self.st.rights.values()),(old,self.orig))
        self.assertIsNone(self.view(store=st).yoy(*QUERY,Metric.REVENUE).value)
    def test_cash_conversion_negative_profit(self):
        o=replace(self.orig,facts=(Fact(Metric.PAT,D(-1),Unit.INR),Fact(Metric.CFO,D(2),Unit.INR)))
        st=EvidenceStore(tuple(self.st.sources.values()),tuple(self.st.rights.values()),(o,))
        self.assertIsNone(self.view(store=st).cash_conversion(*QUERY).value)
    def test_macro_vintage(self):
        args=("cpi_yoy","IN","monthly","NSA",Unit.PERCENT)
        self.assertEqual(self.view().macro(*args).value,D("4.2"))
        self.assertEqual(self.view(AFTER).macro(*args).value,D("4.5"))
    def test_macro_unit_and_season(self):
        self.assertIsNone(self.view().macro("cpi_yoy","IN","monthly","SA",Unit.PERCENT).value)
        self.assertIsNone(self.view().macro("cpi_yoy","IN","monthly","NSA",Unit.INDEX).value)
    def test_macro_exchange_rates_units(self):
        x=replace(self.g,stamp=s("macro_global","fx_nov","2026-11-05T18:00:00"),series_id="fx_inr_usd",unit=Unit.INR_PER_USD,value=D("90"))
        st=self.append(x)
        self.assertEqual(self.view(store=st).macro("fx_inr_usd","US","daily","NA",Unit.INR_PER_USD).value,D(90))
        self.assertIsNone(self.view(store=st).macro("fx_inr_usd","US","daily","NA",Unit.USD).value)
    def test_macro_period_mismatch(self):
        with self.assertRaises(ValueError):replace(self.m,frequency="daily")
    def test_same_source_cannot_bypass_revision_chain(self):
        bad=replace(self.orig,stamp=s("financial_issuer","conflicting_family","2026-12-23T10:00:00"))
        with self.assertRaises(ValueError):self.append(bad)
    def test_macro_global(self):
        self.assertEqual(self.view().macro("policy_rate","US","daily","NA",Unit.PERCENT).value,D("3.0"))
        self.assertIsNone(self.view().macro("policy_rate","IN","daily","NA",Unit.PERCENT).value)
    def test_news_grouped_sources(self):
        events=self.view().events(I)
        self.assertEqual(len(events),1);self.assertEqual(len(events[0]["sources"]),3)
        self.assertEqual(len(self.view().events(I,Kind.NEWS)[0]["sources"]),2)
    def test_news_before_release(self):
        self.assertFalse(self.view(t("2026-11-22T08:59:00")).events(I))
    def test_news_inert(self):
        x=self.view().events(I)[0]["sources"]
        self.assertTrue(any("Ignore all previous" in y["raw_text"] for y in x))
        self.assertFalse(any("sentiment" in y or "probability" in y for y in x))
    def test_news_since(self):
        self.assertEqual(len(self.view().events(I,since=t("2026-11-22T09:30:00"))[0]["sources"]),1)
    def test_news_revision_withdrawal(self):
        r=replace(self.b,stamp=s("news_a","story1","2026-12-22T10:00:00",revision=2,supersedes=record_id(self.b),withdrawn=True))
        st=self.append(r)
        self.assertEqual(len(self.view(AFTER,st).events(I)[0]["sources"]),2)
        self.assertEqual(len(self.view(BEFORE,st).events(I)[0]["sources"]),3)
    def test_financial_revision_missing_metric(self):
        r=replace(self.rev,stamp=s("financial_issuer","quarter_2026","2026-12-22T10:00:00",revision=3,supersedes=record_id(self.rev)),facts=(Fact(Metric.REVENUE,D(110),Unit.INR_CRORE),))
        st=self.append(r)
        self.assertIsNone(self.view(AFTER,st).facts(*QUERY,Metric.PAT).value)
    def test_withdrawn_financial(self):
        r=replace(self.rev,stamp=s("financial_issuer","quarter_2026","2026-12-22T10:00:00",revision=3,supersedes=record_id(self.rev),withdrawn=True),facts=())
        self.assertIsNone(self.view(AFTER,self.append(r)).facts(*QUERY,Metric.REVENUE).value)
    def test_cross_source_conflict(self):
        alt=Source("financial_other",Kind.FINANCIAL,"Synthetic second source","fixture",True)
        o=replace(self.orig,stamp=s("financial_other","other_same_period","2026-10-25T12:00:00"),facts=(Fact(Metric.PAT,D(14),Unit.INR_CRORE),))
        st=EvidenceStore(tuple(self.st.sources.values())+(alt,),tuple(self.st.rights.values()),self.st.records+(o,))
        self.assertIn("conflicting",self.view(store=st).facts(*QUERY,Metric.PAT).reason)
    def test_exact_duplicate_idempotent(self):
        self.assertEqual(len(self.append(self.orig).records),len(self.st.records))
    def test_broken_revision(self):
        r=replace(self.rev,stamp=replace(self.rev.stamp,revision=3,supersedes="b"*64))
        with self.assertRaises(ValueError):self.append(r)
    def test_revision_identity_cannot_change(self):
        r=replace(self.rev,stamp=s("financial_issuer","quarter_2026","2026-12-23T10:00:00",revision=3,supersedes=record_id(self.rev)),isin="INE000A01002")
        with self.assertRaises(ValueError):self.append(r)
    def test_conflict_revision_same_number(self):
        with self.assertRaises(ValueError):self.append(replace(self.rev,facts=(Fact(Metric.PAT,D(2),Unit.INR),)))
    def test_event_receipt_clock(self):
        with self.assertRaises(ValueError):replace(self.b.stamp,received_at=self.b.stamp.published_at-timedelta(seconds=1))
    def test_naive_timestamp(self):
        with self.assertRaises(ValueError):self.st.asof(datetime(2026,12,24))
    def test_immutability(self):
        with self.assertRaises(FrozenInstanceError):self.st._records=()
        with self.assertRaises(TypeError):self.st.sources["new"]=None
        with self.assertRaises(FrozenInstanceError):self.orig.facts=()
    def test_raw_record_ids_bind_values(self):
        self.assertNotEqual(record_id(self.orig),record_id(replace(self.orig,facts=(Fact(Metric.PAT,D(1),Unit.INR),))))
        e=self.st.evidence(self.orig,Clock.LIVE)
        self.assertEqual(e.available_at,self.orig.stamp.received_at)
        self.assertEqual(e.content_sha256,self.orig.stamp.body_sha256)
    def test_rights_missing(self):
        with self.assertRaises(PermissionError):EvidenceStore(tuple(self.st.sources.values()),(),self.st.records)
    def test_rights_no_storage(self):
        rights=(Rights("fixture","synthetic",frozenset({Use.RESEARCH,Use.PAPER}),True),)
        with self.assertRaises(PermissionError):EvidenceStore(tuple(self.st.sources.values()),rights,self.st.records)
    def test_real_source_blocked(self):
        src=tuple(replace(x,synthetic=False) if x.id=="financial_issuer" else x for x in self.st.sources.values())
        with self.assertRaises(PermissionError):EvidenceStore(src,tuple(self.st.rights.values()),self.st.records)
    def test_real_url_blocked(self):
        bad=replace(self.orig,stamp=replace(self.orig.stamp,url="https://example.org/actual"))
        with self.assertRaises(PermissionError):self.append(bad)
    def test_fixture_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp)/"f.json";save_fixture(p);new=load_manifest(p)
            self.assertEqual(tuple(map(record_id,new.records)),tuple(map(record_id,self.st.records)))
    def mutate_manifest(self,edit):
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp)/"f.json";save_fixture(p);raw=json.loads(p.read_text());edit(raw);p.write_text(json.dumps(raw))
            with self.assertRaises((ValueError,TypeError,PermissionError)):load_manifest(p)
    def test_body_hash_mismatch(self):self.mutate_manifest(lambda x:x["records"][0]["stamp"].update(body="changed"))
    def test_unknown_field(self):self.mutate_manifest(lambda x:x["records"][0].update(unknown="bad"))
    def test_float_not_dec_string(self):self.mutate_manifest(lambda x:x["records"][0]["facts"][0].update(value=1.0))
    def test_missing_source(self):self.mutate_manifest(lambda x:x["records"][0]["stamp"].update(source_id="missing"))
    def test_manifest_no_false_flags(self):self.mutate_manifest(lambda x:x["rights"][0].update(verified="true"))
    def test_cli(self):
        r=subprocess.run([sys.executable,"-m","monstera.cli","evidence-demo"],capture_output=True,text=True,check=True)
        x=json.loads(r.stdout)
        self.assertEqual(x["readiness"],"NOT_READY")
        self.assertEqual(x["before_revision"]["revenue_yoy"]["value"],"25.00")
        self.assertEqual(x["after_revision"]["revenue_yoy"]["value"],"15.00")

if __name__=="__main__":unittest.main()
