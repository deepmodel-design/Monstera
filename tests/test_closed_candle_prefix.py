from datetime import datetime,timedelta,time
from dataclasses import replace
from decimal import Decimal as D
from urllib.parse import urlsplit,parse_qs
import json,unittest
from monstera.candle_quality import Coverage,aggregate_completed_prefix,aggregate_session
from monstera.contracts import Evidence,digest
from monstera.feed import Candle,parse_candles
from monstera.provider import KiteReadAdapter
from monstera.universe import IST,screen
from monstera.universe_demo import fixture_universe
from monstera.access import Rights,Use

class PrefixTests(unittest.TestCase):
    def setUp(self):
        self.open=datetime(2026,12,24,9,15,tzinfo=IST);self.close=self.open+timedelta(minutes=375)
        self.coverage=Coverage(True,True,False,True)
        self.bars=[]
        for i in range(375):
            at=self.open+timedelta(minutes=i);done=at+timedelta(minutes=1);p=D(i+100)
            self.bars.append(Candle("FIXTURE","NSE",at,p,p+2,p-1,p+1,100,
                Evidence("fixture","fixture:bar",at,done,done,digest(i),"fixture",True)))
        self.bars=tuple(self.bars)
    def aggregate(self,n,width,*,bars=None,cutoff=None,coverage=None):
        return aggregate_completed_prefix(self.bars[:n] if bars is None else bars,self.open,self.close,1,width,
            self.open+timedelta(minutes=n) if cutoff is None else cutoff, self.coverage if coverage is None else coverage)
    def values(self,rows):return [(b.at,b.open,b.high,b.low,b.close,b.volume) for b in rows]
    def test_every_cutoff_matches_completed_full_session_targets(self):
        for w in (1,5,15,60):
            full=aggregate_session(self.bars,self.open,self.close,1,w,self.close,self.coverage)
            for n in range(376):
                cut=self.open+timedelta(minutes=n)
                desired=tuple(b for b in full if min(b.at+timedelta(minutes=w),self.close)<=cut)
                self.assertEqual(self.values(self.aggregate(n,w)),self.values(desired))
                self.assertTrue(all(b.evidence.available_at<=cut for b in self.aggregate(n,w)))
    def test_missing_trailing_bucket_does_not_hide_behind_completed_target(self):
        with self.assertRaises(ValueError):self.aggregate(61,60,bars=self.bars[:60])
        with self.assertRaises(ValueError):self.aggregate(61,60,bars=self.bars[:60]+self.bars[59:60])
        with self.assertRaises(ValueError):self.aggregate(60,60,bars=self.bars[:61])
        self.assertEqual(self.aggregate(59,60),())
    def test_delayed_source_and_bad_coverage_fail_closed(self):
        b=self.bars[60];e=replace(b.evidence,retrieved_at=b.evidence.retrieved_at+timedelta(minutes=1))
        with self.assertRaises(PermissionError):self.aggregate(61,60,bars=self.bars[:60]+(replace(b,evidence=e),))
        with self.assertRaises(PermissionError):self.aggregate(60,60,coverage=replace(self.coverage,reconnect_pending=True))
        with self.assertRaises(PermissionError):self.aggregate(0,60,coverage=replace(self.coverage,reference_verified=False))
        with self.assertRaises(ValueError):self.aggregate(0,60,bars=self.bars[:1])
    def test_via_15_matches_native_minute_aggregate_closed_prefix(self):
        for n in (59,60,74,75,360,374,375):
            quarter=self.aggregate(n,15)
            actual=aggregate_completed_prefix(quarter,self.open,self.close,15,60,
                self.open+timedelta(minutes=n),self.coverage)
            self.assertEqual(self.values(actual),self.values(self.aggregate(n,60)))
        self.assertEqual(self.aggregate(375,60)[-1].volume,1500)
    def test_unbounded_session_rejected(self):
        with self.assertRaises(ValueError):aggregate_completed_prefix((),self.open,self.open+timedelta(days=2),1,60,self.open,self.coverage)
    def test_close_and_future_cutoff_no_fabrication(self):
        self.assertEqual(self.values(self.aggregate(375,60)),self.values(self.aggregate(375,60,cutoff=self.close+timedelta(hours=1))))
        with self.assertRaises(ValueError):self.aggregate(374,60,cutoff=self.close)

class NativeHistoryTests(unittest.TestCase):
    def setUp(self):
        self.u,self.at,self.bars=fixture_universe()
        self.row=screen(self.u,("NSE","BSE"),self.at,self.bars)["eligible"][0]
        self.open=datetime.combine(self.at.date(),time(9,15),IST)
        self.close=datetime.combine(self.at.date(),time(15,30),IST)
    def parse(self,at,width,cutoff):
        raw={"status":"success","data":{"candles":[[at.isoformat(),100,101,99,100,50]]}}
        return parse_candles(raw,self.u,"NSE","INE000A01001",100,cutoff,cutoff,"fixture",width)
    def test_parser_alignment_and_actual_final_hour_availability(self):
        for w in (1,5,15,60):
            t=self.open+timedelta(minutes=w)
            self.assertEqual(self.parse(t,w,t+timedelta(minutes=w))[0].at,t)
            with self.assertRaises(ValueError):self.parse(t+timedelta(seconds=1),w,self.close)
        t=self.open+timedelta(minutes=360)
        self.assertEqual(self.parse(t,60,self.close)[0].evidence.available_at,self.close)
        with self.assertRaises(ValueError):self.parse(t,60,self.close-timedelta(seconds=1))
        with self.assertRaises(ValueError):self.parse(t+timedelta(minutes=1),60,self.close)
    def test_native_request_routes_and_no_real_transport(self):
        class Transport:
            def __init__(s):s.calls=[]
            def read(s,url):
                s.calls.append(url)
                return "application/json",json.dumps({"status":"success","data":{"candles":[]}}).encode()
        t=Transport();a=KiteReadAdapter(t,self.u.rights["fixture"],lambda:self.at)
        for interval in ("minute","5minute","15minute","60minute","day"):
            a.history(self.row,interval,self.open,self.close)
            path=urlsplit(t.calls[-1])
            self.assertEqual(path.path.rsplit("/",1)[-1],interval)
            self.assertEqual(parse_qs(path.query)["oi"],["0"])
        with self.assertRaises(ValueError):a.history(self.row,"30minute",self.open,self.close)
        real=KiteReadAdapter(t,Rights("kite","kite",frozenset(Use),True),lambda:self.at)
        with self.assertRaises(PermissionError):real.history(self.row,"minute",self.open,self.close)
        self.assertEqual(len(t.calls),5)
