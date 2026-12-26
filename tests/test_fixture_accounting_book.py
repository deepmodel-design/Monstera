import unittest
from dataclasses import replace
from decimal import Decimal as D
from monstera.contracts import canonical
from monstera.reconciliation import accounting,Action
from monstera.fixture_accounting_book import AccountingBook
import test_reconciliation as fixtures

class IncrementalAccountingTests(unittest.TestCase):
    setUp=fixtures.ReconciliationTests.setUp
    batch=fixtures.ReconciliationTests.batch
    f=fixtures.ReconciliationTests.f

    def assert_reference(self):
        s=self.l.state()
        expected=accounting(s.opening,tuple((s.imports[k],v) for k,v in s.applied.items()),s.actions)
        self.assertEqual(canonical(s.snapshot()),canonical(expected))
        return s

    def test_actual_ledger_backdated_manual_match_partial_exit_void(self):
        a,=self.batch()
        f=self.f(a,"FIXTURE_LATE",2,executed=106)
        self.l.import_fill(f,110);self.assert_reference()
        early=self.f(a,"FIXTURE_EARLY",2,executed=103,action_ref=False)
        self.l.import_fill(early,111);self.assert_reference()
        self.l.review(early.ref,"FIXTURE_REVIEW","match",a.ref,"FIXTURE_REVIEWED_EXCEPTION",112)
        self.assert_reference()
        sell,=self.batch(115,"FIXTURE_SELL","reduce",early.ref,D(22),D(11))
        exit=self.f(sell,"FIXTURE_EXIT",1,D(11),D(".02"),117)
        self.l.import_fill(exit,118);self.assert_reference()
        self.l.void(exit.ref,"FIXTURE_VOID_SELL","FIXTURE_MANUAL_CORRECTION",119)
        self.assert_reference()
        self.l.void(early.ref,"FIXTURE_VOID_BUY","FIXTURE_MANUAL_CORRECTION",120)
        self.assert_reference()

    def test_book_reference_many_chronological_round_trips(self):
        a,=self.batch()
        book=AccountingBook(D(1_000_000));confirmed=[];actions={}
        for n in range(500):
            at=1000+3*n
            i=replace(a.intent,ref=f"FIXTURE_I_{n}",expires=at+3)
            buy=Action(f"FIXTURE_B_{n}",i,2,D(10),at,a.source_sha256)
            f=self.f(buy,f"FIXTURE_F_{n}",2,executed=at,fee=D(".11"))
            p=D(11) if n%2 else D(9)
            sell_i=replace(i,ref=f"FIXTURE_R_{n}",direction="reduce",lot_id=f.ref,value=D(22),risk=D(0))
            sell=Action(f"FIXTURE_S_{n}",sell_i,2,p,at+1,a.source_sha256)
            g=self.f(sell,f"FIXTURE_G_{n}",2,p,D(".07"),at+1)
            for x,y in [(f,buy),(g,sell)]:
                actions[y.ref]=y;confirmed.append((x,y.ref));book.add(x,y)
            if n%50==0:self.assertEqual(canonical(book.snapshot()),canonical(accounting(D(1_000_000),confirmed,actions)))
        self.assertEqual(book.count,1000)
        self.assertEqual(canonical(book.snapshot()),canonical(accounting(D(1_000_000),confirmed,actions)))

    def test_rejected_candidate_does_not_change_book(self):
        a,=self.batch()
        b=AccountingBook(D(100));f=self.f(a,n=2,fee=D(101))
        before=canonical(b.snapshot())
        with self.assertRaises(ValueError):b.add(f,a)
        self.assertEqual(before,canonical(b.snapshot()));self.assertEqual(b.count,0)
