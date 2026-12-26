import sqlite3, unittest, uuid, subprocess, sys, json, os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from monstera.typed_fixture_journal import TypedFixtureJournal,NAME
from monstera.typed_fixture_receipt_store import TypedReceiptStore,RECEIPT_NAME,_prepare,_digest
from monstera.contracts import canonical
import test_reconciliation as fixtures

class ReceiptStoreTests(unittest.TestCase):
    setUp=fixtures.ReconciliationTests.setUp
    def make(self):
        d=self.root/'authority';d.mkdir()
        p=self.root/NAME;q=d/RECEIPT_NAME
        s=TypedReceiptStore(p,q,create=True);self.addCleanup(s.close)
        return s,p,q
    def seed(self):return [(k,p) for _,k,p,_ in self.l.inspect()[0]]
    def pending(self,s,q,events):
        with sqlite3.connect(q) as db:db.execute("UPDATE receipt SET intent=? WHERE singleton=1",(canonical({**_digest(_prepare(events)), "nonce":uuid.uuid4().hex}),))
    def test_commit_reopen_and_stale(self):
        s,p,q=self.make();r=s.receipt();a=s.append(self.seed(),expected_receipt=r)
        self.assertEqual(TypedReceiptStore(p,q).receipt(),a)
        with self.assertRaises(ValueError):s.append([('fixture_clock',{'at':12})],expected_receipt=r)
        with self.assertRaises(ValueError):s.recover(expected_receipt=a)
        with TypedFixtureJournal(p,receipt=a) as j:self.assertEqual(j.verify_full(),a)
    def test_explicit_intent_recovery_committed(self):
        s,p,q=self.make();r=s.append(self.seed(),expected_receipt=s.receipt())
        events=[('fixture_clock',{'at':12})];self.pending(s,q,events)
        with TypedFixtureJournal(p,receipt=r) as j:a=j.append_many(events,expected_receipt=r)
        with self.assertRaises(ValueError):s.append(events,expected_receipt=r)
        self.assertEqual(s.recover(expected_receipt=r),{'outcome':'committed','receipt':a})
        self.assertEqual(s.receipt(),a)
    def test_no_commit_and_semantic_failure(self):
        s,p,q=self.make();r=s.append(self.seed(),expected_receipt=s.receipt())
        with self.assertRaises(ValueError):s.append([('fixture_clock',{'at':12}),('fixture_clock',{'at':11})],expected_receipt=r)
        self.assertEqual(s.recover(expected_receipt=r),{'outcome':'not_committed','receipt':r})
        self.assertEqual(s.append([('fixture_clock',{'at':12})],expected_receipt=r)['count'],r['count']+1)
    def test_wrong_suffix_and_unprepared_advance_rejected(self):
        s,p,q=self.make();r=s.append(self.seed(),expected_receipt=s.receipt())
        events=[('fixture_clock',{'at':12})]
        with TypedFixtureJournal(p,receipt=r) as j:j.append_many([('fixture_clock',{'at':13})],expected_receipt=r)
        with self.assertRaisesRegex(ValueError,'no prepared'):s.recover(expected_receipt=r)
        self.pending(s,q,events)
        with self.assertRaisesRegex(ValueError,'does not match'):s.recover(expected_receipt=r)
        self.assertEqual(s.receipt(),r)
    def test_same_directory_and_no_rebind(self):
        with self.assertRaisesRegex(ValueError,'distinct'):TypedReceiptStore(self.root/NAME,self.root/RECEIPT_NAME,create=True)
        s,p,q=self.make()
        with self.assertRaises(ValueError):TypedReceiptStore(p,q,create=True)
        q.unlink()
        with self.assertRaises(ValueError):TypedReceiptStore(p,q)

    def crash(self,p,q,r,phase):
        code="""import sys,json,os
from monstera.typed_fixture_journal import TypedFixtureJournal
from monstera.typed_fixture_receipt_store import TypedReceiptStore
phase,p,q,r=sys.argv[1:];r=json.loads(r)
orig=TypedFixtureJournal.append_many
def killed(self,events,**kw):
    if phase=='pre':os._exit(71)
    result=orig(self,events,**kw)
    os._exit(72)
TypedFixtureJournal.append_many=killed
TypedReceiptStore(p,q).append([('fixture_clock',{'at':12})],expected_receipt=r)
"""
        return subprocess.run([sys.executable,'-c',code,phase,str(p),str(q),json.dumps(r)],cwd=Path(__file__).resolve().parents[1],check=False).returncode
    def test_actual_process_exit_before_journal_commit(self):
        s,p,q=self.make();r=s.append(self.seed(),expected_receipt=s.receipt());s.close()
        self.assertEqual(self.crash(p,q,r,'pre'),71)
        with TypedReceiptStore(p,q) as reopened:
            self.assertEqual(reopened.receipt(),r)
            self.assertEqual(reopened.recover(expected_receipt=r),{'outcome':'not_committed','receipt':r})
    def test_actual_process_exit_after_journal_commit(self):
        s,p,q=self.make();r=s.append(self.seed(),expected_receipt=s.receipt());s.close()
        self.assertEqual(self.crash(p,q,r,'post'),72)
        with TypedReceiptStore(p,q) as reopened:
            self.assertEqual(reopened.receipt(),r)
            result=reopened.recover(expected_receipt=r)
            self.assertEqual(result['outcome'],'committed')
            self.assertEqual(result['receipt']['count'],r['count']+1)
            with self.assertRaises(ValueError):reopened.recover(expected_receipt=r)
    def test_cached_journal_external_advance_fails_closed(self):
        s,p,q=self.make();r=s.append(self.seed(),expected_receipt=s.receipt())
        with TypedFixtureJournal(p,receipt=r) as j:j.append_many([('fixture_clock',{'at':10})],expected_receipt=r)
        with self.assertRaises(ValueError):s.append([('fixture_clock',{'at':12})],expected_receipt=r)
        self.assertEqual(s.receipt(),r)
    def test_repeated_cached_appends_and_cold_replay(self):
        s,p,q=self.make();r=s.append(self.seed(),expected_receipt=s.receipt());j=s._journal
        for i in range(1,51):
            r=s.append([('fixture_clock',{'at':i})],expected_receipt=r)
            self.assertIs(s._journal,j)
        s.close()
        with TypedFixtureJournal(p,receipt=r) as cold:
            self.assertEqual(cold.state()['at'],50)
            self.assertEqual(cold.verify_full(),r)
    def test_concurrent_receipt_conflict_one_winner(self):
        s,p,q=self.make();r=s.append(self.seed(),expected_receipt=s.receipt());s.close()
        def work(at):
            try:
                with TypedReceiptStore(p,q) as worker:return worker.append([('fixture_clock',{'at':at})],expected_receipt=r)
            except ValueError:return None
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(work,(12,13)))
        self.assertEqual(sum(x is not None for x in results),1)
        self.assertEqual(s.receipt()['count'],r['count']+1)

    def test_cached_file_replacement_refuses_detached_writer(self):
        import shutil
        s,p,q=self.make();r=s.append(self.seed(),expected_receipt=s.receipt())
        replacement=p.with_name('replacement.sqlite')
        shutil.copyfile(p,replacement);replacement.replace(p)
        with self.assertRaisesRegex(ValueError,'path replaced'):s.append([('fixture_clock',{'at':12})],expected_receipt=r)
        self.assertEqual(s.receipt(),r)
        with TypedFixtureJournal(p,receipt=r) as verify:self.assertEqual(verify.verify_full(),r)

    def test_backup_restore_exact_pair_rejects_older_or_overwrite(self):
        s,p,q=self.make();r=s.append(self.seed(),expected_receipt=s.receipt())
        with TemporaryDirectory() as other:
            base=Path(other);snap=base/'snap';rest=base/'restored'
            result=s.backup(snap,expected_receipt=r)
            self.assertEqual(result['receipt'],r)
            with self.assertRaises(ValueError):s.backup(snap,expected_receipt=r)
            advanced=s.append([('fixture_clock',{'at':12})],expected_receipt=r)
            with self.assertRaises(ValueError):TypedReceiptStore.restore_snapshot(snap,base/'old',expected_receipt=advanced)
            copy=TypedReceiptStore.restore_snapshot(snap,rest,expected_receipt=r)
            self.assertEqual(copy['receipt'],r)
            with TypedFixtureJournal(Path(copy['journal']),receipt=r) as j:self.assertEqual(j.verify_full(),r)
    def test_pending_or_unknown_receipt_disallows_backup(self):
        s,p,q=self.make();r=s.append(self.seed(),expected_receipt=s.receipt())
        self.pending(s,q,[('fixture_clock',{'at':12})])
        with TemporaryDirectory() as other:
            dest=Path(other)/'copy'
            with self.assertRaises(ValueError):s.backup(dest,expected_receipt=r)
            self.assertFalse(dest.exists())
