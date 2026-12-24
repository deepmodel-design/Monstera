import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from urllib.request import build_opener, HTTPCookieProcessor
from http.cookiejar import CookieJar
import zipfile

from monstera.forecast_research import run_fixture
from monstera.research_viewer import ResearchServer

ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("viewer_package", ROOT/"packaging/viewer_package.py")
pkg=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(pkg)

class ViewerPackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=pkg.build(ROOT);cls.digest=pkg.sha(cls.data)
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.path=self.root/"viewer.pyz"
        self.path.write_bytes(self.data);self.install=pkg.Installation(self.root/"app")
    def modified(self, suffix):
        source=self.root/"reviewed"
        shutil.copytree(ROOT/"monstera",source/"monstera",ignore=shutil.ignore_patterns("__pycache__"))
        (source/"packaging").mkdir()
        entry=(ROOT/"packaging/viewer_entry.py").read_text()+suffix
        (source/"packaging/viewer_entry.py").write_text(entry)
        data=pkg.build(source)
        path=self.root/"new.pyz";path.write_bytes(data)
        return path,pkg.sha(data)
    def test_deterministic_strict_contents(self):
        self.assertEqual(self.data,pkg.build(ROOT))
        with zipfile.ZipFile(io.BytesIO(self.data)) as z:
            self.assertEqual(set(z.namelist()),set(pkg.FILES)|{pkg.MANIFEST})
            self.assertNotIn("monstera/cli.py",z.namelist())
            self.assertFalse(any(n.endswith((".sqlite3",".env",".key")) for n in z.namelist()))
    def test_approved_hash_required_before_writes(self):
        with self.assertRaises(ValueError):self.install.activate(self.path,"0"*64)
        self.assertFalse(self.install.root.exists())
    def test_foreign_member_even_with_matching_archive_digest(self):
        b=io.BytesIO(self.data)
        with zipfile.ZipFile(b,"a") as z:
            z.writestr("../private.txt","unapproved")
        data=b.getvalue()
        with self.assertRaises(ValueError):pkg.validate(data,pkg.sha(data))
    def test_inner_manifest_mismatch(self):
        out=io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(self.data)) as src,zipfile.ZipFile(out,"w") as dest:
            for info in src.infolist():
                dest.writestr(info,b"bad" if info.filename=="monstera/__init__.py" else src.read(info))
        data=out.getvalue()
        with self.assertRaises(ValueError):pkg.validate(data,pkg.sha(data))
    def test_install_upgrade_rollback_deactivate_preserve_state(self):
        private=self.root/"private-state";private.mkdir()
        marker=private/"history";marker.write_bytes(b"private data")
        one=self.install.activate(self.path,self.digest)
        self.assertEqual(one["active"],self.digest)
        self.assertEqual(one,self.install.activate(self.path,self.digest))
        path,second=self.modified("\n# independently reviewed build B\n")
        two=self.install.activate(path,second)
        self.assertEqual(two["active"],second);self.assertEqual(two["previous"],self.digest)
        self.assertEqual(self.install.rollback()["active"],self.digest)
        self.assertIsNone(self.install.deactivate()["active"])
        self.assertEqual(self.install.status()["previous"],self.digest)
        self.assertEqual(marker.read_bytes(),b"private data")
        self.assertEqual(len(list(self.install.versions.glob("*.pyz"))),2)
        with self.assertRaises(ValueError):self.install.launch(["--self-test"])
        self.assertEqual(self.install.rollback()["active"],self.digest)
    def test_approved_but_broken_upgrade_never_activates(self):
        self.install.activate(self.path,self.digest)
        source=self.root/"broken";shutil.copytree(ROOT/"monstera",source/"monstera",ignore=shutil.ignore_patterns("__pycache__"))
        (source/"packaging").mkdir()
        (source/"packaging/viewer_entry.py").write_text("raise RuntimeError('broken')\n")
        data=pkg.build(source);p=self.root/"broken.pyz";p.write_bytes(data)
        with self.assertRaises(ValueError):self.install.activate(p,pkg.sha(data))
        self.assertEqual(self.install.status()["active"],self.digest)
    def test_tampered_installed_artifact_blocks_launch_and_rollback(self):
        self.install.activate(self.path,self.digest)
        path,second=self.modified("\n# build B\n")
        self.install.activate(path,second)
        old=self.install.versions/(self.digest+".pyz");old.write_bytes(b"modified")
        with self.assertRaises(ValueError):self.install.rollback()
        self.assertEqual(self.install.status()["active"],second)
        (self.install.versions/(second+".pyz")).write_bytes(b"modified")
        with self.assertRaises(ValueError):self.install.launch(["--self-test"])
    def test_lock_blocks_concurrent_activation(self):
        with self.install._lock():
            with self.assertRaises(FileExistsError):self.install.activate(self.path,self.digest)
        self.assertIsNone(self.install.status()["active"])
    def test_pointer_injection_refused(self):
        self.install.activate(self.path,self.digest)
        self.install.pointer.write_text(json.dumps({"schema":1,"active":"../malicious","previous":None}))
        with self.assertRaises(ValueError):self.install.launch(["--self-test"])
    def test_installer_cli_build_install_launch_and_deactivate(self):
        script=ROOT/"packaging/viewer_package.py"
        app=self.root/"cli.pyz";root=self.root/"cli-install"
        def call(*args):
            return subprocess.check_output([sys.executable,str(script),*map(str,args)],text=True,timeout=30)
        approved=call("build","--source",ROOT,"--output",app).strip()
        self.assertEqual(approved,self.digest)
        self.assertEqual(json.loads(call("install","--root",root,"--package",app,"--approved-sha256",approved))["active"],approved)
        self.assertIn("self-test OK",call("launch","--root",root,"--","--self-test"))
        self.assertIsNone(json.loads(call("deactivate","--root",root))["active"])
        self.assertEqual(json.loads(call("rollback","--root",root))["active"],approved)
    def test_noninteractive_missing_token_fails_without_prompting(self):
        env={k:v for k,v in os.environ.items() if k!="MONSTERA_VIEW_TOKEN"}
        run=subprocess.run([sys.executable,"-I","-S",str(self.path)],env=env,
            stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=10)
        self.assertNotEqual(run.returncode,0)
        self.assertIn("requires an interactive terminal",run.stderr)
        self.assertNotIn("Private viewer token:",run.stderr)
    def test_cli_actual_zipapp_viewer(self):
        self.install.activate(self.path,self.digest)
        fixture=self.root/"research";run_fixture(fixture,1)
        token=secrets.token_urlsafe(40)
        with ResearchServer(fixture,token,0) as api:
            thread=threading.Thread(target=api.serve_forever,daemon=True);thread.start()
            proc=subprocess.Popen([sys.executable,"-I","-S",str(self.install.artifact(self.digest)),
                "--origin","http://"+api.expected_host,"--port","0"],
                env={**os.environ,"MONSTERA_VIEW_TOKEN":token},stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                launch=proc.stdout.readline().strip()
                self.assertTrue(launch.startswith("http://127.0.0.1:"))
                opener=build_opener(HTTPCookieProcessor(CookieJar()))
                with opener.open(launch,timeout=5) as r:html=r.read().decode()
                self.assertIn("16 actual screen decisions",html)
                self.assertIn("FICTIONAL MODEL RESEARCH",html)
                self.assertNotIn(token,html)
            finally:
                proc.terminate();proc.communicate(timeout=10)
                api.shutdown();thread.join()
