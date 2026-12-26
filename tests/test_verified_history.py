import unittest
import test_reconciliation as fixtures
from monstera.fixture_history import build,verified
from monstera.reconciliation import Ledger
from monstera.contracts import Horizon
import sqlite3

class VerifiedHistoryTests(unittest.TestCase):
    setUp=fixtures.ReconciliationTests.setUp
    batch=fixtures.ReconciliationTests.batch
    f=fixtures.ReconciliationTests.f
    def index(self):
        return self.root/'fixture-confirmed-history.sqlite3'
    def test_index_manual_match_original_and_void(self):
        a,=self.batch()
        f=self.f(a,action_ref=False)
        self.l.import_fill(f,105)
        path=self.index();r=build(self.l,path);self.assertEqual(r["confirmed_count"],0)
        self.l.review(f.ref,"FIXTURE_MATCH","match",a.ref,"FIXTURE_REVIEWED_EXCEPTION",106)
        with self.assertRaises(ValueError):
            with verified(self.l,path):pass
        build(self.l,path)
        with verified(self.l,path) as h:
            r=h.page(symbol=f.symbol,horizon=f.horizon.value)
            self.assertEqual(r["matching_count"],1);self.assertEqual(r["entries"][0]["fill"],f)
            self.assertIsNone(r["entries"][0]["fill"].action_ref)
            self.assertEqual(r["entries"][0]["action_ref"],a.ref)
        self.l.void(f.ref,"FIXTURE_VOID","FIXTURE_MANUAL_CORRECTION",107)
        with self.assertRaises(ValueError):
            with verified(self.l,path):pass
        build(self.l,path)
        with verified(self.l,path) as h:self.assertEqual(h.page()["entries"],[])
    def test_index_keyset_and_corruption(self):
        a,=self.batch();self.l.import_fill(self.f(a,"FIXTURE_LATE",2,executed=106),110);self.l.import_fill(self.f(a,"FIXTURE_EARLY",2,executed=103),111)
        path=self.index();build(self.l,path)
        with verified(self.l,path) as h:
            q=h.page(limit=1);p=h.page(limit=1,cursor=q["next_cursor"])
            self.assertEqual([q["entries"][0]["fill"].ref,p["entries"][0]["fill"].ref],["FIXTURE_EARLY","FIXTURE_LATE"])
            with self.assertRaises(ValueError):h.page(symbol="FIXTURE_X",cursor=q["next_cursor"])
            with self.assertRaises(ValueError):h.page(limit=101)
        with sqlite3.connect(path) as c:c.execute("UPDATE confirmed SET effective_action_ref='FIXTURE_FORGED'")
        with self.assertRaises(ValueError):
            with verified(self.l,path):pass
    def test_refuse_foreign_path(self):
        with self.assertRaises(ValueError):build(self.l,self.l.path)

