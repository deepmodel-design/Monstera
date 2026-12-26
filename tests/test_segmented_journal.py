import unittest,sqlite3
from tempfile import TemporaryDirectory
from pathlib import Path
from monstera.segmented_journal import SegmentedFixtureJournal, MODE, NAME, SEGMENT_SIZE
from monstera.journal import GENESIS
def fixture(i):
    return ('fixture_scale_event',{'ref':f'FIXTURE_{i}','mode':MODE,'value':i})
class SegmentTests(unittest.TestCase):
    def setUp(self):
        self.t=TemporaryDirectory();self.addCleanup(self.t.cleanup);self.p=Path(self.t.name)/NAME
    def test_checkpoint_reopen_and_batch_guard(self):
        with SegmentedFixtureJournal(self.p,create=True) as j:
            n,h=j.append_many([fixture(i) for i in range(SEGMENT_SIZE)],expected_prev=GENESIS)
            self.assertEqual(n,SEGMENT_SIZE);self.assertEqual(j.verify_full(),(n,h))
            with self.assertRaises(ValueError):j.append_many([fixture(999),('real_trade',{})])
            self.assertEqual(j.verify_full(),(n,h))
            with self.assertRaises(ValueError):j.append_many([fixture(1)],expected_prev=GENESIS)
        with SegmentedFixtureJournal(self.p) as j:
            self.assertEqual(j.verify_full(),(n,h))
            n2,h2=j.append_many([fixture(8000)],expected_prev=h)
            self.assertEqual(n2,n+1);self.assertNotEqual(h,h2)
    def test_external_writer_reverify_and_stale(self):
        with SegmentedFixtureJournal(self.p,create=True) as a, SegmentedFixtureJournal(self.p) as b:
            n,h=a.append_many([fixture(1)])
            with self.assertRaises(ValueError):b.append_many([fixture(2)],expected_prev=GENESIS)
            self.assertEqual(b.append_many([fixture(2)],expected_prev=h)[0],2)
            self.assertEqual(a.verify_full()[0],2)
    def test_tampered_payload_and_anchor_fail_closed(self):
        with SegmentedFixtureJournal(self.p,create=True) as j:
            j.append_many([fixture(i) for i in range(SEGMENT_SIZE)])
            with sqlite3.connect(self.p) as db:
                db.execute('DROP TRIGGER events_no_update');db.execute("UPDATE events SET payload='{}' WHERE seq=1")
            with self.assertRaises(ValueError):j.append_many([fixture(9000)])
        with self.assertRaises(ValueError):SegmentedFixtureJournal(self.p)
    def test_foreign_file_refused(self):
        with self.assertRaises(ValueError):SegmentedFixtureJournal(self.p.parent/'other.sqlite3',create=True)
