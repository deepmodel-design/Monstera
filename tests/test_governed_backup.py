import hashlib, os, secrets, shutil, sqlite3, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from monstera import governed_backup as b, governed_report as g, governed_snapshot as s

class GovernedBackupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.root=Path(cls.tmp.name)
        cls.complete=cls.root/"complete"
        cls.constrained=cls.root/"constrained"
        cls.default=dict(zip(b.VKEYS,b.DEFAULTS))
        cls.limited={**cls.default,"budget_variant":"profile-review-cap",
                     "restart_variant":"restart-after-issue"}
        cls.id="FIXTURE_GOVERNED"
        cls.secret=secrets.token_bytes(32)
        cls.expected=s.project(g.run(cls.complete,**cls.default))
        cls.expected_limited=s.project(g.run(cls.constrained,**cls.limited))
        cls.complete_archive=cls.root/"initial"
        cls.result=b.backup(cls.complete,cls.complete_archive,cls.secret,cls.id,cls.default)
        cls.archive=cls.complete_archive/b.NAME
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def test_round_trip_exact_report_and_unchanged_source(self):
        before=s.inventory(self.constrained)
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/"archive";target=dest/b.NAME
            result=b.backup(self.constrained,dest,self.secret,self.id,self.limited,daily=True)
            self.assertEqual(result["projection"],self.expected_limited)
            self.assertEqual(result["projection"]["valid_role_work"],7)
            self.assertEqual(result["projection"]["native_notices"],0)
            self.assertFalse(result["actual_data"]);self.assertFalse(result["external_upload"])
            self.assertIsNone(result["projection"]["actual_bill"])
            encrypted=target.read_bytes()
            self.assertNotIn(b'"role_roster"',encrypted)
            new=Path(d)/"restored"
            restored=b.restore(target,new,self.secret,self.id,self.limited)
            self.assertEqual(restored["projection"],self.expected_limited)
            self.assertEqual(s.Worker(new,**self.limited).snapshot(),self.expected_limited)
            for rel in s.FILES:
                self.assertEqual(b.fb.capture_entries(new/rel),b.fb.capture_entries(self.constrained/rel))
            self.assertEqual(s.inventory(self.constrained),before)
            with self.assertRaises(ValueError):b.restore(target,new,self.secret,self.id,self.limited)
            self.assertEqual(target.read_bytes(),encrypted)
    def test_wrong_key_tampered_scope_partial_and_no_overwrite(self):
        blob=self.archive.read_bytes()
        with tempfile.TemporaryDirectory() as d:
            tmp=Path(d);broken=tmp/"broken.mgb"
            for data in (blob[:-3],blob[:-1]+bytes([blob[-1]^1]),b"damaged"):
                broken.write_bytes(data)
                with self.assertRaises(ValueError):b.restore(broken,tmp/"new",self.secret,self.id,self.default)
                self.assertFalse((tmp/"new").exists())
            for key,identity,variants in ((secrets.token_bytes(32),self.id,self.default),
                (self.secret,"FIXTURE_FOREIGN",self.default),(self.secret,self.id,self.limited)):
                with self.assertRaises(ValueError):b.preview(self.archive,key,identity,variants)
            bundle=b.decode(blob,self.secret,self.id,self.default)
            bundle["journals"].pop(s.FILES[0])
            broken.write_bytes(b.encrypt(bundle,self.secret))
            with self.assertRaises(ValueError):b.restore(broken,tmp/"new",self.secret,self.id,self.default)
            self.assertFalse((tmp/"new").exists())
            self.assertEqual(self.archive.read_bytes(),blob)
    def test_daily_rolling_and_failed_replace_preserves_verified_copy(self):
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/"archive";dest.mkdir()
            target=dest/b.NAME
            old=b.decode(self.archive.read_bytes(),self.secret,self.id,self.default)
            old["created_at"]="2026-12-01T00:00:00+00:00"
            target.write_bytes(b.encrypt(old,self.secret))
            original=target.read_bytes()
            with patch.object(b.os,"replace",side_effect=OSError("fixture interruption")):
                with self.assertRaises(OSError):b.backup(self.complete,dest,self.secret,self.id,self.default,daily=True)
            self.assertEqual(target.read_bytes(),original)
            self.assertEqual(set(p.name for p in dest.iterdir()),{b.NAME,".monstera-governed-backup.lock"})
            done=b.backup(self.complete,dest,self.secret,self.id,self.default,daily=True)
            self.assertEqual(done["decision"],"daily_catch_up")
            self.assertEqual(done["projection"],self.expected)
            new=target.read_bytes()
            self.assertNotEqual(original,new)
            quiet=b.backup(self.complete,dest,self.secret,self.id,self.default,daily=True)
            self.assertEqual(quiet["decision"],"already_current")
            self.assertEqual(target.read_bytes(),new)
            # Independently recreated sealed fixture is *not* the same history.
            with self.assertRaises(ValueError):b.backup(self.constrained,dest,self.secret,self.id,self.limited)
            self.assertEqual(target.read_bytes(),new)
    def test_reject_source_missing_linked_foreign_and_corrupt(self):
        before=s.inventory(self.complete)
        with tempfile.TemporaryDirectory() as d:
            tmp=Path(d);dest=tmp/"archive"
            for what in ("missing","foreign","corrupt","schema","hardlink"):
                state=tmp/what;shutil.copytree(self.complete,state)
                p=state/s.FILES[0]
                if what=="missing":p.unlink()
                elif what=="foreign":(state/"unknown.dat").write_bytes(b"secret")
                elif what=="corrupt":p.write_bytes(b"broken")
                elif what=="schema":
                    with sqlite3.connect(p) as c:c.execute("CREATE TABLE foreign_info(test TEXT)")
                elif what=="hardlink":
                    p.unlink();os.link(self.complete/s.FILES[0],p)
                with self.assertRaises((ValueError,sqlite3.Error)):
                    b.backup(state,dest,self.secret,self.id,self.default)
                self.assertFalse(dest.exists())
                shutil.rmtree(state)
            if os.name=="posix":
                state=tmp/"linked";shutil.copytree(self.complete,state)
                p=state/s.FILES[0];p.unlink();p.symlink_to(self.complete/s.FILES[0])
                with self.assertRaises(ValueError):b.backup(state,dest,self.secret,self.id,self.default)
        self.assertEqual(s.inventory(self.complete),before)
    def test_validly_encrypted_wrong_report_and_unsafe_destination(self):
        blob=self.archive.read_bytes();bundle=b.decode(blob,self.secret,self.id,self.default)
        bundle["report_digest"]="0"*64
        with tempfile.TemporaryDirectory() as d:
            tmp=Path(d);bad=tmp/"bad.mgb";bad.write_bytes(b.encrypt(bundle,self.secret))
            with self.assertRaises(ValueError):b.restore(bad,tmp/"restored",self.secret,self.id,self.default)
            self.assertFalse((tmp/"restored").exists())
            with self.assertRaises(ValueError):b.backup(self.complete,self.complete/"archive",self.secret,self.id,self.default)
            with self.assertRaises(ValueError):b.restore(self.archive,self.complete,self.secret,self.id,self.default)
            self.assertEqual(self.archive.read_bytes(),blob)

if __name__=="__main__":unittest.main()
