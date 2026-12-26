"""Bounded verified typed history projection; no real data, writes, or order routes."""
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from decimal import Decimal as D
from monstera.contracts import Horizon
from monstera.trader_risk import ProfileRegistry,proposal,fixture_answers
from monstera.typed_fixture_journal import NAME
from monstera.typed_fixture_receipt_store import TypedReceiptStore,RECEIPT_NAME
from monstera.typed_risk_fixture_ledger import TypedRiskFixtureLedger
from test_typed_risk_multiposition import multi_cycle

class TypedHistoryTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup);p=Path(tmp.name);a=p/'authority';a.mkdir()
        self.reg=ProfileRegistry(p/'profiles');self.key=self.reg.submit(proposal(fixture_answers(),'very_high'));self.reg.select_fixture(self.key,1,'FIXTURE_SELECTION')
        self.store=TypedReceiptStore(p/NAME,a/RECEIPT_NAME,create=True);self.addCleanup(self.store.close)
        self.ledger=TypedRiskFixtureLedger(self.store,expected_receipt=self.store.receipt());self.ledger.init(D(100000))
        self.fills=[]
        for n in range(4):self.fills.extend(multi_cycle(self.ledger,self.reg,self.key,n))
    def test_bounded_cursors_independent_truth_and_no_write(self):
        p=self.ledger.history_page(limit=3);receipt=self.ledger.receipt();rows=p['rows'][:]
        while p['next_cursor']:
            p=self.ledger.history_page(limit=3,cursor=p['next_cursor']);rows.extend(p['rows'])
        self.assertEqual(p['total'],20);self.assertEqual(len(rows),20)
        self.assertEqual([r['fill']['ref'] for r in rows],[x.ref for x in sorted(self.fills,key=lambda f:(f.executed_at,f.ref))])
        self.assertTrue(all(r['effective_action_ref']==r['raw_action_ref'] for r in rows))
        self.assertEqual(self.ledger.receipt(),receipt)
        rows[0]['fill']['ref']='BAD'
        self.assertNotEqual(self.ledger.history_page()['rows'][0]['fill']['ref'],'BAD')
    def test_scope_cursor_and_stale_receipt_fail_closed(self):
        p=self.ledger.history_page(limit=2,symbol='FIXTURE_X',strategy='FIXTURE_A',horizon=Horizon.SWING)
        self.assertEqual(p['total'],12);self.assertEqual(len(p['rows']),2)
        with self.assertRaisesRegex(ValueError,'cursor'):self.ledger.history_page(limit=2,symbol='FIXTURE_Y',cursor=p['next_cursor'])
        bad=dict(p['next_cursor']);bad['at']+=1
        with self.assertRaisesRegex(ValueError,'cursor'):self.ledger.history_page(limit=2,symbol='FIXTURE_X',strategy='FIXTURE_A',horizon=Horizon.SWING,cursor=bad)
        with self.assertRaisesRegex(ValueError,'limit'):self.ledger.history_page(limit=101)
        with self.assertRaisesRegex(ValueError,'horizon'):self.ledger.history_page(horizon='swing')
        multi_cycle(self.ledger,self.reg,self.key,4)
        with self.assertRaisesRegex(ValueError,'cursor'):self.ledger.history_page(limit=2,symbol='FIXTURE_X',strategy='FIXTURE_A',horizon=Horizon.SWING,cursor=p['next_cursor'])
        self.assertEqual(self.ledger.history_page(symbol='FIXTURE_Y',horizon=Horizon.INTRADAY)['total'],10)
