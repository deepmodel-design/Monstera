import unittest
from dataclasses import replace
from datetime import datetime,timedelta
from decimal import Decimal as D
from monstera.universe_demo import fixture_universe,run
from monstera.universe import *
from monstera.feed import *
from monstera.access import Rights,Use

class UniverseTests(unittest.TestCase):
    def setUp(self):
        self.u,self.at,self.bars=fixture_universe()
    def scan(self,u=None,bars=None,ex=("NSE","BSE")):
        return screen(u or self.u,ex,self.at,self.bars if bars is None else bars)
    def test_coverage_and_dedup(self):
        r=self.scan()
        self.assertTrue(r["coverage_complete"]);self.assertEqual(len(r["rows"]),8)
        self.assertEqual(len(r["eligible"]),1);self.assertEqual(r["eligible"][0].instrument.exchange,"NSE")
        self.assertIn("INE000A01003",r["blocked_cross_venue"])
    def test_six_calendar_months(self):
        x=self.scan()["eligible"][0]
        self.assertEqual(x.window_start,date(2026,6,24))
        self.assertEqual(x.window_end,date(2026,12,23))
        self.assertEqual(x.expected_sessions,131)
        self.assertEqual(x.completed_sessions,131)
        self.assertEqual(x.median_turnover,D("70000000"))
        self.assertEqual(x.mean_turnover,D("70000000"))
        self.assertTrue(x.liquidity().verified)
        self.assertEqual(months_ago(date(2026,8,31),6),date(2026,2,28))
        self.assertEqual(months_ago(date(2024,8,31),6),date(2024,2,29))
    def test_missing_old_session(self):
        day=date(2026,6,26)
        bars=tuple(b for b in self.bars if not(b.isin=="INE000A01001" and b.session==day))
        self.assertFalse(self.scan(bars=bars)["eligible"])
    def test_current_open_bar_not_counted(self):
        x=next(b for b in self.bars if b.isin=="INE000A01001")
        b=replace(x,session=self.at.date(),turnover=D("1"))
        self.assertEqual(self.scan(bars=self.bars+(b,))["eligible"][0].median_turnover,D("70000000"))
    def test_mean_and_median_differ(self):
        b=next(b for b in self.bars if b.exchange=="NSE" and b.isin=="INE000A01001")
        bars=tuple(replace(x,turnover=D("1000000000")) if x==b else x for x in self.bars)
        x=self.scan(bars=bars)["eligible"][0]
        self.assertEqual(x.median_turnover,D("70000000"));self.assertGreater(x.mean_turnover,x.median_turnover)
    def test_conflicting_liquidity(self):
        b=next(b for b in self.bars if b.exchange=="NSE" and b.isin=="INE000A01001")
        x=self.scan(bars=self.bars+(replace(b,turnover=D("90000000")),))
        self.assertEqual(x["eligible"][0].instrument.exchange,"BSE")
        self.assertTrue(any("conflicting liquidity revision" in r.issues for r in x["rows"]))
    def test_future_liquidity_revision_is_not_used(self):
        b=next(b for b in self.bars if b.exchange=="NSE" and b.isin=="INE000A01001")
        e=replace(b.evidence,available_at=self.at+timedelta(days=1),retrieved_at=self.at+timedelta(days=1))
        x=self.scan(bars=self.bars+(replace(b,turnover=D("1"),evidence=e),))["eligible"][0]
        self.assertEqual(x.mean_turnover,D("70000000"))
    def test_real_rights_disabled(self):
        self.u.rights={"fixture":Rights("fixture","Kite",frozenset({Use.RESEARCH,Use.PAPER}),True)}
        self.assertFalse(self.scan()["coverage_complete"])
    def test_fixture_transport_copy_isolation(self):
        u="https://api.kite.trade/quote";src={u:{"data":{"x":1}}}
        t=FixtureTransport(self.u.rights["fixture"],src);src[u]["data"]["x"]=2
        first=t.get(u);first["data"]["x"]=3
        self.assertEqual(t.get(u)["data"]["x"],1)
    def test_prior_symbol(self):
        r=self.u.historical("NSE","INE000A01001",datetime(2026,12,1,tzinfo=IST))
        self.assertEqual(r.symbol,"ALPHA")
        self.assertEqual(self.u.historical("NSE",r.isin,self.at).symbol,"ALPHA_NEW")
    def test_delisted_retained(self):
        a=self.u.historical("NSE","INE000A01005",datetime(2026,12,1,tzinfo=IST))
        self.assertTrue(a.listed)
        self.assertFalse(self.u.historical("NSE",a.isin,self.at).listed)
        with self.assertRaises(LookupError):self.u.lookup_token("NSE",a.token,self.at)
    def test_unknown_surveillance(self):
        self.u.restrictions=self.u.restrictions[:1]
        r=self.scan();self.assertFalse(r["coverage_complete"]);self.assertEqual(len(r["eligible"]),0)
    def test_partial_master(self):
        self.u.masters=(replace(self.u.masters[0],complete=False),self.u.masters[1])
        self.assertFalse(self.scan()["coverage_complete"])
    def test_membership_mismatch(self):
        self.u.masters=(replace(self.u.masters[0],expected_isins=frozenset()),self.u.masters[1])
        self.assertFalse(self.scan()["coverage_complete"])
    def test_no_rights(self):
        self.u.rights={}
        self.assertFalse(self.scan()["coverage_complete"])
    def test_future_availability(self):
        a=self.u.restrictions[0]
        e=replace(a.evidence,available_at=self.at+timedelta(hours=1),retrieved_at=self.at+timedelta(hours=1))
        self.u.restrictions=(replace(a,evidence=e),self.u.restrictions[1])
        self.assertFalse(self.scan()["coverage_complete"])
    def test_thin_and_missing(self):
        r=self.scan()
        self.assertTrue(any("low liquidity" in x.issues for x in r["rows"] if x.instrument.symbol=="THIN"))
        self.assertTrue(any("missing completed-session liquidity" in x.issues for x in r["rows"] if x.instrument.symbol=="SME"))
        self.assertEqual(len(self.scan(bars=())["eligible"]),0)
    def test_calendar_gap(self):
        day=self.at.date()-timedelta(days=1)
        self.u.calendar=Calendar(tuple(x for x in self.u.calendar.sessions if x.date!=day))
        self.assertEqual(len(self.scan()["eligible"]),0)
    def test_closed_date(self):
        today=self.at.date()
        self.u.calendar=Calendar(tuple(replace(x,opens=None,closes=None) if x.date==today else x for x in self.u.calendar.sessions))
        self.assertFalse(self.scan()["coverage_complete"])
    def test_duplicate_tokens(self):
        r=self.u.records[1]
        self.u.records=tuple(replace(x,token=self.u.records[0].token) if x==r else x for x in self.u.records)
        self.assertFalse(self.scan()["coverage_complete"])
    def test_plan_limits(self):
        rows=self.scan()["eligible"]
        self.assertTrue(plan_subscriptions(rows).complete)
        self.assertEqual(plan_subscriptions(rows).shards,((("NSE",100),),))
        with self.assertRaises(ValueError):plan_subscriptions(rows,3001)
        with self.assertRaises(ValueError):plan_subscriptions(rows,sockets=4)
        with self.assertRaises(ValueError):plan_subscriptions(rows+rows)
    def test_plan_overflow(self):
        row=self.scan()["eligible"][0]
        rows=tuple(replace(row,token=i+1,instrument=replace(row.instrument,isin=f"INE{i:06d}01{i%10}",symbol=f"DEMO{i}")) for i in range(9001))
        p=plan_subscriptions(rows)
        self.assertEqual([len(x) for x in p.shards],[3000,3000,3000]);self.assertEqual(len(p.excluded),1);self.assertFalse(p.complete)
    def test_mock_quote(self):
        d=run();self.assertEqual(d["quote"].last,D("100"))
        self.assertEqual(d["quote"].at.second,59);self.assertTrue(d["quote"].evidence.synthetic)
    def test_transport_no_fallback(self):
        t=FixtureTransport(self.u.rights["fixture"],{})
        with self.assertRaises(LookupError):t.get("https://api.kite.trade/quote")
        with self.assertRaises(PermissionError):t.get("https://api.kite.trade/orders")
        with self.assertRaises(PermissionError):FixtureTransport(Rights("x","Kite",frozenset({Use.RESEARCH}),True),{})
    def test_incomplete_candle(self):
        p={"status":"success","data":{"candles":[["2026-12-24T09:29:00+05:30",100,101,99,100,50]]}}
        with self.assertRaises(ValueError):parse_candles(p,self.u,"NSE","INE000A01001",100,self.at,self.at,"fixture",5)
    def test_historical_candle(self):
        p={"status":"success","data":{"candles":[["2026-12-23T00:00:00+05:30",100,101,99,100,50]]}}
        c=parse_candles(p,self.u,"NSE","INE000A01001",100,self.at,self.at,"fixture")
        self.assertEqual(c[0].evidence.available_at.hour,15)
    def test_history_wrong_identity(self):
        p={"status":"success","data":{"candles":[["2026-12-23T00:00:00+05:30",100,101,99,100,50]]}}
        with self.assertRaises(ValueError):parse_candles(p,self.u,"NSE","INE000A01002",100,self.at,self.at,"fixture")
    def test_bad_ohlc(self):
        p={"status":"success","data":{"candles":[["2026-12-23T00:00:00+05:30",100,90,99,100,50]]}}
        with self.assertRaises(ValueError):parse_candles(p,self.u,"NSE","INE000A01001",100,self.at,self.at,"fixture")
    def test_duplicate_candle(self):
        row=["2026-12-23T00:00:00+05:30",100,101,99,100,50]
        p={"status":"success","data":{"candles":[row,row]}}
        with self.assertRaises(ValueError):parse_candles(p,self.u,"NSE","INE000A01001",100,self.at,self.at,"fixture")
    def test_symbol_token_mismatch(self):
        p={"status":"success","data":{"NSE:ALPHA_NEW":{"instrument_token":101,"timestamp":"2026-12-24 09:30:00","last_trade_time":"2026-12-24 09:29:59","last_price":100,"depth":{"buy":[{"price":99.9,"quantity":100}],"sell":[{"price":100.1,"quantity":100}]}}}}
        with self.assertRaises(ValueError):parse_quote(p,self.u,"NSE","ALPHA_NEW",self.at,self.at,"fixture")
    def test_dump_reconcile(self):
        header="instrument_token,exchange,tradingsymbol,lot_size,tick_size,segment,instrument_type\n"
        dump=parse_instrument_csv(header+"100,NSE,ALPHA_NEW,1,0.05,NSE,EQ\n300,NFO,FUTURE,50,0.05,NFO-FUT,FUT\n")
        match,excluded=reconcile_dump(dump,self.scan()["eligible"])
        self.assertEqual(len(match),1);self.assertFalse(excluded)
        match,excluded=reconcile_dump(parse_instrument_csv(header+"101,NSE,ALPHA_NEW,1,0.05,NSE,EQ\n"),self.scan()["eligible"])
        self.assertFalse(match);self.assertEqual(len(excluded),1)
    def test_dump_duplicate(self):
        header="instrument_token,exchange,tradingsymbol,lot_size,tick_size,segment,instrument_type\n"
        row="100,NSE,ALPHA_NEW,1,0.05,NSE,EQ\n"
        with self.assertRaises(ValueError):parse_instrument_csv(header+row+row)
    def test_dump_no_isin_guess(self):
        with self.assertRaises(ValueError):parse_instrument_csv("instrument_token,tradingsymbol\n100,ALPHA_NEW")
if __name__=="__main__":unittest.main()

