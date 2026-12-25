from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import shutil, subprocess, sys, unittest
from monstera.fixture_backup import (backup, capture, decrypt, encrypt, freshness,
    local_day, NAME, DailySession, ALLOWLIST)
from monstera.reconciliation import integrated_fixture,Ledger
from monstera.strategy_catalog import run_fixture

class DailyBackupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        except ImportError:raise unittest.SkipTest("optional cryptography unavailable")
        cls.tmp=TemporaryDirectory()
        cls.source=Path(cls.tmp.name)/"source"
        integrated_fixture(cls.source);run_fixture(cls.source/"catalog")
        cls.secret=b"fictional daily test secret only"
        cls.identity="FIXTURE_DAILY_TEST"
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def setUp(self):
        t=TemporaryDirectory();self.addCleanup(t.cleanup)
        self.base=Path(t.name);self.state=self.base/"state"
        shutil.copytree(self.source,self.state)
        self.dest=self.base/"backup";self.target=self.dest/NAME
    def check(self,**kwargs):
        return backup(self.state,self.dest,self.secret,self.identity,daily=True,**kwargs)
    def old_archive(self,stamp):
        b=capture(self.state,self.identity);b["created_at"]=stamp
        self.dest.mkdir(exist_ok=True)
        self.target.write_bytes(encrypt(b,self.secret));return self.target.read_bytes()
    def test_first_daily_and_same_day_idempotence(self):
        first=self.check();raw=self.target.read_bytes();stat=self.target.stat().st_mtime_ns
        self.assertEqual(first["decision"],"first_daily_backup")
        second=self.check()
        self.assertEqual(second["decision"],"already_current")
        self.assertFalse(second["replaced"]);self.assertTrue(second["journal_heads_match"])
        self.assertEqual(raw,self.target.read_bytes());self.assertEqual(stat,self.target.stat().st_mtime_ns)
        self.assertEqual(list(self.dest.iterdir()),[self.target])
    def test_same_day_changed_requires_explicit_refresh(self):
        self.check();before=self.target.read_bytes()
        Ledger(self.state).advance_clock(300)
        skip=self.check()
        self.assertEqual(skip["decision"],"same_day_refresh_available")
        self.assertFalse(skip["journal_heads_match"])
        self.assertEqual(self.target.read_bytes(),before)
        fresh=self.check(refresh_changed=True)
        self.assertEqual(fresh["decision"],"same_day_refresh")
        self.assertEqual(self.check(refresh_changed=True)["decision"],"already_current")
        self.assertNotEqual(self.target.read_bytes(),before)
    def test_catchup_many_days_one_archive(self):
        old=self.old_archive("2021-12-24T00:00:00+00:00")
        Ledger(self.state).advance_clock(300)
        first=self.check()
        self.assertEqual(first["decision"],"daily_catch_up")
        self.assertEqual(list(self.dest.iterdir()),[self.target])
        old_bundle,_=decrypt(old,self.secret,self.identity)
        new,_=decrypt(self.target.read_bytes(),self.secret,self.identity)
        for rel in ALLOWLIST:
            previous=old_bundle["journals"][rel]["events"]
            self.assertEqual(new["journals"][rel]["events"][:len(previous)],previous)
        self.assertEqual(self.check()["decision"],"already_current")
    def test_ist_midnight_and_future_timestamp(self):
        a="2026-12-24T18:29:59+00:00";b="2026-12-24T18:30:00+00:00"
        self.assertNotEqual(local_day(a),local_day(b))
        self.assertEqual(freshness(a,b,True),"daily_due")
        self.assertEqual(freshness(b,a,True),"clock_before_archive")
        original=self.old_archive("2099-01-01T00:00:00+00:00")
        with self.assertRaises(ValueError):self.check()
        self.assertEqual(original,self.target.read_bytes())
    def test_corrupt_wrong_secret_and_rollback_not_overwritten(self):
        old=self.old_archive("2021-12-24T00:00:00+00:00")
        with self.assertRaises(ValueError):
            backup(self.state,self.dest,b"wrong generated fixture secret",self.identity,daily=True)
        self.assertEqual(old,self.target.read_bytes())
        self.target.write_bytes(b"corrupt")
        with self.assertRaises(ValueError):self.check()
        self.assertEqual(self.target.read_bytes(),b"corrupt")
        self.target.write_bytes(old)
        Ledger(self.state).advance_clock(300);self.check()
        current=self.target.read_bytes()
        with self.assertRaises(ValueError):backup(self.source,self.dest,self.secret,self.identity,daily=True)
        self.assertEqual(current,self.target.read_bytes())
    def test_parent_traversal_does_not_bypass_disjoint_path(self):
        target=self.state/"catalog"/".."/"backup"
        with self.assertRaises(ValueError):
            backup(self.state,target,self.secret,self.identity,daily=True)
        self.assertFalse((self.state/"backup").exists())
    def test_interruption_and_lock_preserve_archive(self):
        old=self.old_archive("2021-12-24T00:00:00+00:00")
        with patch("monstera.fixture_backup.os.replace",side_effect=OSError("interrupted")):
            with self.assertRaises(OSError):self.check()
        self.assertEqual(old,self.target.read_bytes())
        (self.dest/".monstera-fixture-backup.lock").touch()
        with self.assertRaises(FileExistsError):self.check()
        self.assertEqual(old,self.target.read_bytes())
    def test_session_retries_without_duplicate_failure_notifications(self):
        session=DailySession(self.state,self.dest,self.identity)
        now="2026-12-24T22:00:00+00:00"
        # Simulated failure does not mark the day checked.
        with patch("monstera.fixture_backup.backup",side_effect=ValueError("private fixture detail")) as fail:
            self.assertEqual(session.tick(self.secret,now)["decision"],"daily_backup_failed")
            self.assertIsNone(session.tick(self.secret,now))
            self.assertEqual(fail.call_count,2)
        with patch("monstera.fixture_backup.backup",return_value={"created_at":now,"decision":"first_daily_backup"}) as ok:
            self.assertEqual(session.tick(self.secret,now)["decision"],"first_daily_backup")
            self.assertIsNone(session.tick(self.secret,now))
            self.assertEqual(ok.call_count,1)
            session.tick(self.secret,"2026-12-25T19:00:00+00:00")
            self.assertEqual(ok.call_count,2)
        self.assertNotIn(self.secret,session.__dict__.values())
    def test_cli_rejects_piped_secret_and_conflicting_watch_refresh(self):
        args=[sys.executable,"-m","monstera.cli","fixture-backup-daily","--state-dir",str(self.state),
              "--destination",str(self.dest),"--fixture-id",self.identity]
        for extra in ([],["--watch"],["--watch","--refresh-changed"]):
            r=subprocess.run(args+extra,input=b"test should not be read\n",capture_output=True)
            self.assertNotEqual(r.returncode,0);self.assertFalse(self.dest.exists())
            self.assertNotIn(b"test should not be read",r.stdout+r.stderr)
