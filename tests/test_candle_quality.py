from dataclasses import replace
from datetime import datetime,timedelta,timezone
from decimal import Decimal as D
import unittest
from monstera.candle_quality import Coverage,aggregate_session
from monstera.contracts import Evidence,digest
from monstera.feed import Candle

class CandleQualityTests(unittest.TestCase):
    def setUp(self):
        self.start=datetime(2026,1,5,9,15,tzinfo=timezone.utc)
        self.end=self.start+timedelta(minutes=375)
        self.coverage=Coverage(True,True,False,True)
        self.bars=tuple(self.bar(i) for i in range(375))
    def bar(self,i):
        t=self.start+timedelta(minutes=i);end=t+timedelta(minutes=1)
        p=D(i+100)
        return Candle("FIXTURE","NSE",t,p,p+2,p-1,p+1,100,Evidence("fixture","fixture:bar",t,end,end,digest(i),"fixture",True))
    def agg(self,bars=None,source=1,target=60,coverage=None):
        return aggregate_session(self.bars if bars is None else bars,self.start,self.end,source,target,self.end, self.coverage if coverage is None else coverage)
    def test_counts_and_partial(self):
        self.assertEqual(len(self.agg(target=5)),75)
        self.assertEqual(len(self.agg(target=15)),25)
        h=self.agg();self.assertEqual(len(h),7)
        self.assertEqual(h[-1].volume,1500);self.assertEqual(h[-1].evidence.available_at,self.end)
        self.assertEqual(sum(b.volume for b in h),37500)
    def test_direct_versus_via_15(self):
        def values(x):return [(b.at,b.open,b.high,b.low,b.close,b.volume) for b in x]
        self.assertEqual(values(self.agg()),values(self.agg(self.agg(target=15),source=15)))
    def test_missing_duplicate_reconnect(self):
        for bars in (self.bars[:100]+self.bars[101:],self.bars[:100]+self.bars[99:]):
            with self.assertRaises(ValueError):self.agg(bars)
        for c in (replace(self.coverage,reconnect_pending=True),replace(self.coverage,reference_verified=False),replace(self.coverage,complete_trade_coverage=False),replace(self.coverage,gap_free=False)):
            with self.assertRaises(PermissionError):self.agg(coverage=c)
    def test_real_or_unfinished_source(self):
        b=self.bars[0];e=replace(b.evidence,synthetic=False,url="https://api.kite.trade")
        with self.assertRaises(PermissionError):self.agg((replace(b,evidence=e),)+self.bars[1:])
        e=replace(b.evidence,available_at=b.at,retrieved_at=b.at)
        with self.assertRaises(PermissionError):self.agg((replace(b,evidence=e),)+self.bars[1:])
