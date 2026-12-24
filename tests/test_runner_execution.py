"""Adversarial execution-path tests for the operational fixture league."""
import unittest
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal as D
from monstera.runner import Book,CAPITAL,DELAY
from monstera.contracts import Horizon,canonical
from monstera.scenario import ISINS,SECTORS,ORIGIN
from monstera.feed import Candle
from monstera.agents_demo import ev
from monstera.models import SPECS

H=Horizon.SHORT
AT=ORIGIN+timedelta(days=1,minutes=1)
def bar(h=H,at=AT,o="100",hi="102",lo="98",close="101"):
    end=at+timedelta(minutes=5) if h==Horizon.INTRADAY else at.replace(hour=15,minute=30)
    return Candle(ISINS[h],"NSE",at,D(o),D(hi),D(lo),D(close),100000,ev(at,end,"execution_QA"))

def held(h=H):
    b=Book("bheema");i=ISINS[h];b.cash=CAPITAL-D(10002);b.fees=D(2);b.marks[i]="100"
    b.positions[i]={"qty":100,"horizon":h.value,"sector":SECTORS[h],"entered":canonical(ORIGIN)[1:-1],"entry":"100",
                    "basis":"10000","entry_fee":"2","stop":"95","target":"110","bars":0,"idea_id":"QA-idea"}
    return b

def pending(at=AT,h=H):
    b=Book("bheema");i=ISINS[h]
    b.pending[i]={"generated_at":canonical(at-DELAY-timedelta(seconds=1))[1:-1],"expires_at":canonical(at+timedelta(hours=1))[1:-1],
        "entry_low":"99.5","entry_high":"100.5","stop":"95","target":"110","quantity":100,"horizon":h.value,"idea_id":"QA-pending"}
    return b

class ExecutionPathTests(unittest.TestCase):
    def test_real_candle_rejected_before_paper_mutation(self):
        b=held();x=bar()
        x=replace(x,evidence=replace(x.evidence,synthetic=False,url="https://api.kite.trade/quote"))
        before=b.to_json()
        for operation in (b.open_bar,b.close_bar):
            with self.assertRaises(PermissionError):operation(H,x)
            self.assertEqual(b.to_json(),before)
            self.assertFalse(b.events)

    def test_gap_stop(self):
        b=held();b.open_bar(H,bar(o="90",hi="91",lo="89",close="90"))
        self.assertFalse(b.positions);e=b.events[-1];self.assertEqual(e["reason"],"gap_stop")
        self.assertLess(D(e["price"]),D(90));self.assertEqual(D(e["tax"]),0);self.assertLess(b.cash,CAPITAL)
    def test_gap_target_conservative(self):
        b=held();b.open_bar(H,bar(o="120",hi="121",lo="119",close="120"))
        e=b.events[-1];self.assertEqual(e["reason"],"target_gap_conservative")
        self.assertLess(D(e["price"]),D(110));self.assertGreater(D(e["tax"]),0)
    def test_same_bar_stop_first(self):
        b=held();x=bar(o="100",hi="111",lo="94",close="108")
        b.open_bar(H,x);b.close_bar(H,x)
        self.assertEqual(b.events[-1]["reason"],"stop_first");self.assertFalse(b.positions)
    def test_exact_duration(self):
        b=held();b.positions[ISINS[H]]["bars"]=SPECS[H].bars-1
        x=bar();b.open_bar(H,x);b.close_bar(H,x)
        self.assertEqual(b.events[-1]["reason"],"duration");self.assertFalse(b.positions)
    def test_intraday_closes_at_end(self):
        h=Horizon.INTRADAY;b=held(h);at=AT.replace(hour=15,minute=25)
        x=bar(h,at);b.open_bar(h,x);b.close_bar(h,x)
        self.assertEqual(b.events[-1]["reason"],"duration");self.assertFalse(b.positions)
    def test_delayed_entry(self):
        b=pending();a=b.pending[ISINS[H]];a["generated_at"]=canonical(AT-DELAY)[1:-1]
        b.open_bar(H,bar());self.assertFalse(b.positions);self.assertIn(ISINS[H],b.pending)
    def test_entry_band_veto(self):
        b=pending();b.open_bar(H,bar(o="103",hi="104",lo="102",close="103"))
        self.assertFalse(b.pending);self.assertFalse(b.positions);self.assertEqual(b.events[-1]["reason"],"entry band/gap")
    def test_expired_pending_no_fill(self):
        b=pending();b.pending[ISINS[H]]["expires_at"]=canonical(AT)[1:-1]
        b.open_bar(H,bar());self.assertFalse(b.pending);self.assertFalse(b.positions);self.assertEqual(b.events[-1]["kind"],"idea_expired")
    def test_persistent_lock_prevents_entry(self):
        b=pending();b.drawdown_locked=True;b.open_bar(H,bar())
        self.assertFalse(b.positions);self.assertEqual(b.events[-1]["kind"],"paper_entry_veto")
    def test_entry_cap_and_debits(self):
        b=pending();b.open_bar(H,bar());p=b.positions[ISINS[H]];self.assertEqual(p["qty"],100)
        self.assertEqual(b.cash,CAPITAL-D(p["basis"])-D(p["entry_fee"]))
        self.assertGreaterEqual(b.cash,0)
    def test_exit_then_no_duplicate(self):
        b=held();x=bar(o="100",hi="111",lo="94",close="108");b.open_bar(H,x);b.close_bar(H,x);b.close_bar(H,x)
        self.assertEqual(b.trades,1)
        self.assertEqual(sum(e["kind"]=="paper_exit" for e in b.events),1)
