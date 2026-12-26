import sqlite3, unittest
from pathlib import Path
from decimal import Decimal as D
from tempfile import TemporaryDirectory
from monstera.typed_fixture_journal import TypedFixtureJournal,NAME,SEGMENT
from monstera.fixture_semantic_checkpoint import state_payload
from monstera.reconciliation import MODE,State
from monstera.journal import GENESIS
import test_reconciliation as fixtures

class TypedJournalTests(unittest.TestCase):
    setUp=fixtures.ReconciliationTests.setUp
    batch=fixtures.ReconciliationTests.batch
    f=fixtures.ReconciliationTests.f
    def path(self):return self.root/NAME
    def events(self):return [(k,p) for _,k,p,_ in self.l.inspect()[0]]
    def test_actual_reconciliation_replay_and_recovery(self):
        a,=self.batch();f=self.f(a,action_ref=False);self.l.import_fill(f,105)
        self.l.review(f.ref,'FIXTURE_MATCH','match',a.ref,'FIXTURE_REVIEWED_EXCEPTION',106)
        es=self.events()
        with TypedFixtureJournal(self.path(),create=True) as j:
            r0=j.receipt();r1=j.append_many(es,expected_receipt=r0)
            self.assertEqual(j.state(),state_payload(self.l.state()))
            self.l.void(f.ref,'FIXTURE_VOID','FIXTURE_MANUAL_CORRECTION',107)
            r2=j.append_many(self.events()[len(es):],expected_receipt=r1)
            self.assertEqual(j.verify_full(),r2)
            self.assertEqual(j.state(),state_payload(self.l.state()))
            with self.assertRaises(ValueError):j.append_many(es,expected_receipt=r1)
        with self.assertRaisesRegex(ValueError,'explicit recovery'):TypedFixtureJournal(self.path(),receipt=r1)
        with TypedFixtureJournal(self.path(),receipt=r1,recover=True) as j:
            self.assertEqual(j.receipt(),r2)
            self.assertEqual(j.state(),state_payload(self.l.state()))
        with TypedFixtureJournal(self.path(),receipt=r2) as j:
            self.assertEqual(j.receipt(),r2)
    def test_atomic_semantic_failure_and_receipt_isolation(self):
        with TypedFixtureJournal(self.path(),create=True) as j:
            r0=j.receipt();r1=j.append_many(self.events(),expected_receipt=r0)
            before=j.state()
            with self.assertRaises(ValueError):j.append_many([('fixture_clock',{'at':10}),('fixture_clock',{'at':9})],expected_receipt=r1)
            self.assertEqual(j.receipt(),r1);self.assertEqual(j.state(),before)
            self.assertEqual(j.verify_full(),r1)
            self.assertEqual(j.append_many([('fixture_clock',{'at':11})],expected_receipt=r1)['count'],2)
    def test_rollback_and_foreign_receipt_rejected(self):
        with TypedFixtureJournal(self.path(),create=True) as j:
            r0=j.receipt();r1=j.append_many(self.events(),expected_receipt=r0)
        with self.assertRaises(ValueError):TypedFixtureJournal(self.path(),receipt={**r1,'head':'a'*64},recover=True)
        with self.assertRaises(ValueError):TypedFixtureJournal(self.path(),receipt={**r1,'count':2},recover=True)
        with TemporaryDirectory() as other:
            with TypedFixtureJournal(Path(other)/NAME,create=True) as j:r_other=j.receipt()
        with self.assertRaises(ValueError):TypedFixtureJournal(self.path(),receipt=r_other,recover=True)
        with self.assertRaises(ValueError):TypedFixtureJournal(self.path())
    def test_external_advance_and_tamper(self):
        with TypedFixtureJournal(self.path(),create=True) as j:
            base=j.append_many(self.events(),expected_receipt=j.receipt())
            with TypedFixtureJournal(self.path(),receipt=base) as other:
                advanced=other.append_many([('fixture_clock',{'at':10})],expected_receipt=base)
            with self.assertRaisesRegex(ValueError,'explicit recovery'):j.append_many([('fixture_clock',{'at':11})],expected_receipt=base)
            self.assertEqual(j.receipt(),base)
        with TypedFixtureJournal(self.path(),receipt=base,recover=True) as j:self.assertEqual(j.receipt(),advanced)
        with sqlite3.connect(self.path()) as db:
            db.execute('DROP TRIGGER events_no_update');db.execute("UPDATE events SET body='{}' WHERE seq=2")
        with self.assertRaises(ValueError):TypedFixtureJournal(self.path(),receipt=advanced,recover=True)
    def test_quantity_and_open_index_match_reference_at_every_event(self):
        a,=self.batch();f=self.f(a,n=a.quantity);self.l.import_fill(f,105)
        self.l.void(f.ref,'FIXTURE_VOID','FIXTURE_MANUAL_CORRECTION',106)
        self.l.advance_clock(150)
        normal=State()
        with TypedFixtureJournal(self.path(),create=True) as j:
            for k,p in self.events():
                normal.apply(k,p);j.append_many([(k,p)],expected_receipt=j.receipt())
                self.assertEqual(j._state.open_actions(),normal.open_actions())
                self.assertEqual({r:j._state.used(r) for r in normal.actions},{r:normal.used(r) for r in normal.actions})
                self.assertEqual(j.state(),state_payload(normal))
    def test_trigger_replacement_not_accepted(self):
        with TypedFixtureJournal(self.path(),create=True) as j:r=j.append_many(self.events(),expected_receipt=j.receipt())
        with sqlite3.connect(self.path()) as db:
            db.execute('DROP TRIGGER events_no_update');db.execute('CREATE TRIGGER events_no_update BEFORE UPDATE ON events BEGIN SELECT 1; END')
        with self.assertRaisesRegex(ValueError,'append guards'):TypedFixtureJournal(self.path(),receipt=r)
    def test_cross_segment_semantic_clock_stream(self):
        with TypedFixtureJournal(self.path(),create=True) as j:
            r=j.append_many(self.events(),expected_receipt=j.receipt())
            r=j.append_many([('fixture_clock',{'at':i}) for i in range(1,SEGMENT)],expected_receipt=r)
            self.assertEqual(r['count'],SEGMENT)
            r=j.append_many([('fixture_clock',{'at':SEGMENT})],expected_receipt=r)
            self.assertEqual(j.verify_full(),r)
        with sqlite3.connect(self.path()) as db:self.assertEqual(db.execute('SELECT count(*) FROM anchors').fetchone()[0],1)
        with TypedFixtureJournal(self.path(),receipt=r) as j:self.assertEqual(j.state()['at'],SEGMENT)
