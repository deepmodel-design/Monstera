from pathlib import Path
from tempfile import TemporaryDirectory
from decimal import Decimal as D
from unittest.mock import patch
import json,sqlite3,subprocess,sys,unittest
from monstera.contracts import canonical
from monstera.reconciliation import integrated_fixture,Ledger
from monstera.strategy_catalog import run_fixture,Catalog
from monstera.trader_risk import ProfileRegistry
from monstera.fixture_backup import (backup,restore,preview_backup,capture,encrypt,decrypt,
    verify_bundle,read_blob,NAME,ALLOWLIST,MODE,bounded_fixture_tree,entry_manifest)
from monstera.journal import Journal

class FixtureBackupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        except ImportError:raise unittest.SkipTest("optional cryptography dependency unavailable")
        cls.tmp=TemporaryDirectory();cls.base=Path(cls.tmp.name)
        cls.source=cls.base/"source"
        integrated_fixture(cls.source);run_fixture(cls.source/"catalog")
        cls.secret=b"fixture secret only for tests"
        cls.id="FIXTURE_BACKUP_TEST"
        cls.cached=capture(cls.source,cls.id)
        cls.blob=encrypt(cls.cached,cls.secret)
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()

    def setUp(self):
        t=TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)

    def write_blob(self,blob=None):
        p=self.root/NAME;p.write_bytes(self.blob if blob is None else blob);return p

    def test_roundtrip_restore_all_three_and_exact_history(self):
        dest=self.root/"backup";r=backup(self.source,dest,self.secret,self.id)
        self.assertTrue(r["verified"]);self.assertEqual(set(r["journal_counts"]),set(ALLOWLIST))
        p=preview_backup(dest/NAME,self.secret,self.id)
        self.assertEqual(p["journal_counts"],r["journal_counts"])
        target=self.root/"replacement"
        self.assertTrue(restore(dest/NAME,target,self.secret,self.id)["verified"])
        self.assertTrue((target/"fixture-restore-verified.json").is_file())
        self.assertEqual(Ledger(target).status(),Ledger(self.source).status())
        self.assertEqual(ProfileRegistry(target/"profiles").status(),ProfileRegistry(self.source/"profiles").status())
        self.assertEqual(Catalog(target/"catalog").status(True),Catalog(self.source/"catalog").status(True))
        self.assertEqual(set(x.relative_to(target).as_posix() for x in target.rglob("*") if x.is_file()),
                         set(ALLOWLIST)|{"fixture-restore-verified.json"})

    def test_ciphertext_randomized_and_no_plaintext(self):
        b=encrypt(self.cached,self.secret)
        self.assertNotEqual(b,self.blob)
        self.assertNotIn(self.secret,b);self.assertNotIn(b"FIXTURE_INTEGRATED_FILL",b)
        self.assertEqual(decrypt(b,self.secret,self.id)[0],self.cached)

    def test_wrong_secret_identity_tamper_and_truncation(self):
        for blob,secret,identity in ((self.blob,b"wrong recovery secret and long",self.id),
            (self.blob,self.secret,"FIXTURE_WRONG"),(self.blob[:-1]+bytes([self.blob[-1]^1]),self.secret,self.id),
            (self.blob[:20],self.secret,self.id),(b"X"+self.blob[1:],self.secret,self.id)):
            with self.assertRaises(ValueError):decrypt(blob,secret,identity)

    def test_restore_non_destructive_existing_destination(self):
        p=self.write_blob();target=self.root/"existing";target.mkdir()
        marker=target/"keep.txt";marker.write_text("fixture keep")
        with self.assertRaises(ValueError):restore(p,target,self.secret,self.id)
        self.assertEqual(marker.read_text(),"fixture keep")

    def test_wrong_secret_restore_creates_no_destination(self):
        p=self.write_blob();target=self.root/"new"
        with self.assertRaises(ValueError):restore(p,target,b"wrong secret fixture long",self.id)
        self.assertFalse(target.exists())

    def test_rolling_replace_one_file_and_no_history_loss(self):
        import shutil
        source=self.root/"state";shutil.copytree(self.source,source)
        dest=self.root/"backup"
        first=backup(source,dest,self.secret,self.id)
        Ledger(source).advance_clock(300)
        second=backup(source,dest,self.secret,self.id)
        self.assertNotEqual(first["ciphertext_sha256"],second["ciphertext_sha256"])
        self.assertEqual(second["journal_counts"]["fixture-reconciliation.sqlite3"],first["journal_counts"]["fixture-reconciliation.sqlite3"]+1)
        self.assertEqual([p.name for p in dest.iterdir()],[NAME])
        old=(dest/NAME).read_bytes()
        with self.assertRaises(ValueError):backup(self.source,dest,self.secret,self.id)
        self.assertEqual((dest/NAME).read_bytes(),old)

    def test_interrupted_replacement_preserves_last_verified_file(self):
        dest=self.root/"backup";backup(self.source,dest,self.secret,self.id)
        target=dest/NAME;old=target.read_bytes()
        with patch("monstera.fixture_backup.os.replace",side_effect=OSError("fixture interruption")):
            with self.assertRaises(OSError):backup(self.source,dest,self.secret,self.id)
        self.assertEqual(target.read_bytes(),old)
        self.assertEqual([p.name for p in dest.iterdir()],[NAME])
        self.assertTrue(preview_backup(target,self.secret,self.id)["summary"])

    def test_preexisting_corrupt_or_wrong_identity_not_replaced(self):
        dest=self.root/"backup";dest.mkdir();target=dest/NAME;target.write_bytes(b"damaged-fixture")
        with self.assertRaises(ValueError):backup(self.source,dest,self.secret,self.id)
        self.assertEqual(target.read_bytes(),b"damaged-fixture")
        target.write_bytes(self.blob)
        with self.assertRaises(ValueError):backup(self.source,dest,self.secret,"FIXTURE_OTHER")
        self.assertEqual(target.read_bytes(),self.blob)

    def test_strict_manifest_and_paths(self):
        import copy
        for mode in ("path","schema","app","hash","actual","extra"):
            b=copy.deepcopy(self.cached)
            if mode=="path":b["journals"]["../escape"]=b["journals"].pop("fixture-reconciliation.sqlite3")
            elif mode=="schema":b["schema"]=99
            elif mode=="app":b["app_version"]="0.1-foreign"
            elif mode=="hash":b["journals"]["fixture-reconciliation.sqlite3"]["head"]="0"*64
            elif mode=="actual":b["actual_data"]=True
            else:b["unknown"]=1
            with self.assertRaises(ValueError):decrypt(encrypt(b,self.secret),self.secret,self.id)

    def test_missing_foreign_schema_and_unrelated_file_exclusion(self):
        import shutil
        source=self.root/"state";shutil.copytree(self.source,source)
        (source/"fixture-unrelated.txt").write_text("FIXTURE_EXCLUDE_ME")
        b=capture(source,self.id)
        self.assertNotIn("FIXTURE_EXCLUDE_ME",canonical(b))
        foreign=source/"fixture-reconciliation.sqlite3"
        db=sqlite3.connect(foreign)
        db.execute("CREATE TABLE fixture_foreign(x TEXT)");db.commit();db.close()
        with self.assertRaises(ValueError):capture(source,self.id)
        (source/"catalog/fixture-strategy-catalog.sqlite3").unlink()
        with self.assertRaises(ValueError):capture(source,self.id)

    def test_reject_unknown_report_values_keys_and_nested_secret(self):
        for value in ({"foreign":"FIXTURE_X"},{"source":"arbitrary private string"},
            {"source":{"mode":"FICTIONAL_CENTRAL_RISK","secret":"FIXTURE_X"}}):
            with self.assertRaises(ValueError):bounded_fixture_tree(value)
        # Even if a fixture hash chain is recomputed, unallowlisted fields fail.
        import copy
        b=copy.deepcopy(self.cached);m=b["journals"]["fixture-reconciliation.sqlite3"]
        events=m["events"];row=events[-1];p=json.loads(row[3]);p["unexpected"]="FIXTURE_X"
        row[3]=canonical(p);row[5]=Journal._hash(row[0],row[1],row[2],row[3],row[4])
        b["journals"]["fixture-reconciliation.sqlite3"]=entry_manifest(events)
        with self.assertRaises(ValueError):verify_bundle(b,self.id)

    def test_concurrent_head_change_and_lock_fail_closed(self):
        from monstera.fixture_backup import head
        def changed(path):
            seq,h=head(path);return seq+1,h
        with patch("monstera.fixture_backup.head",side_effect=changed):
            with self.assertRaises(ValueError):capture(self.source,self.id)
        dest=self.root/"backup";dest.mkdir()
        (dest/".monstera-fixture-backup.lock").write_text("fixture")
        with self.assertRaises(FileExistsError):backup(self.source,dest,self.secret,self.id)
        self.assertFalse((dest/NAME).exists())

    def test_source_symlink_and_destination_overlap_rejected(self):
        import shutil
        source=self.root/"state";shutil.copytree(self.source,source)
        p=source/"catalog/fixture-strategy-catalog.sqlite3";p.unlink()
        try:p.symlink_to(self.source/"catalog/fixture-strategy-catalog.sqlite3")
        except OSError:self.skipTest("symlinks unsupported")
        with self.assertRaises(ValueError):capture(source,self.id)
        with self.assertRaises(ValueError):backup(self.source,self.source/"nested",self.secret,self.id)

    def test_missing_crypto_or_short_secret_no_destination(self):
        dest=self.root/"backup"
        with patch("monstera.fixture_backup.crypto",side_effect=RuntimeError("no crypto")):
            with self.assertRaises(RuntimeError):backup(self.source,dest,self.secret,self.id)
        with self.assertRaises(ValueError):backup(self.source,dest,b"short",self.id)
        self.assertFalse(dest.exists())

    def test_five_year_history_and_void_correction_preserved(self):
        import shutil
        source=self.root/"history";shutil.copytree(self.source,source)
        # Synthetic timestamp fixture only: make an old catalog event and
        # reseal its unchanged payload chain, then verify no history is pruned.
        path=source/"catalog/fixture-strategy-catalog.sqlite3"
        j=Journal(path)
        try:
            events=j.db.execute("SELECT seq,ts,kind,payload,prev,hash FROM journal ORDER BY seq").fetchall()
            j.db.execute("DROP TRIGGER journal_no_update")
            prev="0"*64
            for n,ts,k,p,_,_ in events:
                ts="2021-12-24T00:00:00+00:00" if n==1 else ts
                h=Journal._hash(n,ts,k,p,prev)
                j.db.execute("UPDATE journal SET ts=?,prev=?,hash=? WHERE seq=?",(ts,prev,h,n));prev=h
            j.db.commit()
        finally:j.close()
        j=Journal(path);j.close() # restore append-only schema
        l=Ledger(source)
        f=l.status()["confirmed_fictional_fills"][0]["fill"]
        l.void(f.ref,"FIXTURE_VOID","FIXTURE_MANUAL_CORRECTION",205)
        dest=self.root/"backup";backup(source,dest,self.secret,self.id)
        target=self.root/"replacement";restore(dest/NAME,target,self.secret,self.id)
        self.assertEqual(Ledger(target).status(),Ledger(source).status())
        b,_=decrypt(read_blob(dest/NAME),self.secret,self.id)
        self.assertEqual(b["journals"]["catalog/fixture-strategy-catalog.sqlite3"]["events"][0][1],"2021-12-24T00:00:00+00:00")

    def test_restore_publish_failure_never_marks_complete(self):
        p=self.write_blob();target=self.root/"replacement"
        import os
        if os.name!="posix":self.skipTest("POSIX directory atomic replace fixture")
        with patch("monstera.fixture_backup.os.replace",side_effect=OSError("fixture restore interruption")):
            with self.assertRaises(OSError):restore(p,target,self.secret,self.id)
        self.assertFalse((target/"fixture-restore-verified.json").exists())
        self.assertEqual(p.read_bytes(),self.blob)

    def test_cli_demo_and_no_secret_args_or_pipes(self):
        r=subprocess.check_output([sys.executable,"-m","monstera.cli","fixture-backup-demo","--state-dir",str(self.root/"demo")])
        v=json.loads(r);self.assertTrue(v["exact_state_match"]);self.assertFalse(v["persistent_demo_secret_or_backup"])
        self.assertEqual(list((self.root/"demo").iterdir()),[])
        r=subprocess.run([sys.executable,"-m","monstera.cli","fixture-backup-create","--state-dir",str(self.source),
            "--destination",str(self.root/"out"),"--fixture-id",self.id],input=b"not allowed\n",capture_output=True)
        self.assertNotEqual(r.returncode,0);self.assertFalse((self.root/"out").exists())
        self.assertNotIn(b"not allowed",r.stdout+r.stderr)
