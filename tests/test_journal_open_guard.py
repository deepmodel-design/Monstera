"""Constructor failure releases corrupt journal handles even if traceback lives."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from monstera import journal

class JournalOpenGuardTests(unittest.TestCase):
    def test_corrupt_open_closes_real_connection_and_allows_cleanup(self):
        # Retain the connection and the traceback deliberately. A deleted
        # reference or garbage collection is not a reliable cleanup mechanism.
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"damaged.sqlite3"
            original=b"not a SQLite database";path.write_bytes(original)
            connect=sqlite3.connect
            opened=[]
            def tracked(*args,**kwargs):
                db=connect(*args,**kwargs);opened.append(db);return db
            with patch.object(journal.sqlite3,"connect",side_effect=tracked):
                with self.assertRaises(sqlite3.DatabaseError) as err:
                    journal.Journal(path)
            self.assertEqual(len(opened),1)
            with self.assertRaises(sqlite3.ProgrammingError):
                opened[0].execute("SELECT 1")
            self.assertIsNotNone(err.exception)
            self.assertEqual(path.read_bytes(),original)
            path.unlink()
            self.assertFalse(path.exists())

    def test_valid_open_remains_usable_and_append_only(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"valid.sqlite3"
            db=journal.Journal(path)
            try:
                db.append("fixture",{"local":True})
                self.assertTrue(db.verify())
                with self.assertRaises(sqlite3.IntegrityError):
                    db.db.execute("DELETE FROM journal")
            finally:db.close()
            path.unlink()

if __name__=="__main__":unittest.main()
