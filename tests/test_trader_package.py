import ast,hashlib,io,json,shutil,subprocess,sys,tempfile,unittest,zipfile
from pathlib import Path
from http.cookiejar import CookieJar
from urllib.request import build_opener,ProxyHandler,HTTPCookieProcessor,Request
from urllib.error import HTTPError
from monstera.reconciliation import integrated_fixture
from monstera.strategy_catalog import run_fixture
from monstera.fixture_backup import ALLOWLIST
from monstera.trader_viewer import TABS

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"packaging"))
try:
    import trader_package as pkg
    import viewer_package as lab
finally:sys.path.pop(0)

class TraderPackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=pkg.build(ROOT);cls.digest=pkg.sha(cls.data)
        cls.lab=lab.build(ROOT)
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.base=Path(t.name)
        self.app=self.base/"trader.pyz";self.app.write_bytes(self.data)
        self.install=pkg.TraderInstallation(self.base/"trader-program")
    def candidate(self,entry):
        root=self.base/"candidate";shutil.copytree(ROOT/"monstera",root/"monstera",ignore=shutil.ignore_patterns("__pycache__"))
        (root/"packaging").mkdir()
        (root/"packaging/trader_entry.py").write_text(entry)
        b=pkg.build(root);p=self.base/"candidate.pyz";p.write_bytes(b)
        return p,pkg.sha(b)
    def test_reproducible_dependency_closure_and_no_general_cli(self):
        self.assertEqual(self.data,pkg.build(ROOT))
        self.assertNotEqual(self.data,self.lab)
        with zipfile.ZipFile(io.BytesIO(self.data)) as z:
            self.assertEqual(set(z.namelist()),set(pkg.FILES)|{pkg.MANIFEST})
            self.assertEqual(json.loads(z.read(pkg.MANIFEST))["product"],pkg.PRODUCT)
            for name in pkg.FILES:
                for n in ast.walk(ast.parse(z.read(name))):
                    if isinstance(n,ast.ImportFrom) and n.level==1 and n.module:
                        self.assertIn("monstera/"+n.module+".py",pkg.FILES)
            self.assertNotIn("monstera/cli.py",z.namelist())
            self.assertFalse(any(n.endswith((".sqlite3",".env",".key",".mfb")) for n in z.namelist()))
    def test_cross_product_package_and_root_rejected(self):
        l=self.base/"lab.pyz";l.write_bytes(self.lab)
        with self.assertRaises(ValueError):self.install.activate(l,lab.sha(self.lab))
        self.assertFalse(self.install.root.exists())
        self.install.activate(self.app,self.digest)
        with self.assertRaises(ValueError):lab.Installation(self.install.root).activate(l,lab.sha(self.lab))
        self.assertFalse((self.install.root/"activation.json").exists())
        other=lab.Installation(self.base/"lab-program");other.activate(l,lab.sha(self.lab))
        before=other.pointer.read_bytes()
        with self.assertRaises(ValueError):pkg.TraderInstallation(other.root).activate(self.app,self.digest)
        self.assertEqual(other.pointer.read_bytes(),before)
    def test_unapproved_or_foreign_members_do_not_write(self):
        with self.assertRaises(ValueError):self.install.activate(self.app,"0"*64)
        self.assertFalse(self.install.root.exists())
        out=io.BytesIO(self.data)
        with zipfile.ZipFile(out,"a") as z:z.writestr("../foreign.txt","refuse")
        b=out.getvalue();self.app.write_bytes(b)
        with self.assertRaises(ValueError):self.install.activate(self.app,pkg.sha(b))
        self.assertFalse(self.install.root.exists())
    def test_upgrade_rollback_deactivate_private_state_preservation(self):
        private=self.base/"state";private.mkdir();marker=private/"keep";marker.write_bytes(b"fictional")
        self.install.activate(self.app,self.digest)
        p,d=self.candidate((ROOT/"packaging/trader_entry.py").read_text()+"\n# reviewed revision B\n")
        status=self.install.activate(p,d)
        self.assertEqual(status["previous"],self.digest)
        self.assertEqual(self.install.rollback()["active"],self.digest)
        self.assertIsNone(self.install.deactivate()["active"])
        with self.assertRaises(ValueError):self.install.launch(["--self-test"])
        self.assertEqual(self.install.rollback()["active"],self.digest)
        self.assertEqual(marker.read_bytes(),b"fictional")
        self.assertEqual(len(list(self.install.versions.glob("*.pyz"))),2)
    def test_broken_upgrade_preserves_old_pointer_and_lock(self):
        self.install.activate(self.app,self.digest)
        p,d=self.candidate("raise RuntimeError('broken candidate')")
        with self.assertRaises(ValueError):self.install.activate(p,d)
        self.assertEqual(self.install.status()["active"],self.digest)
        with self.install._lock():
            with self.assertRaises(FileExistsError):self.install.deactivate()
        self.install.artifact(self.digest).write_bytes(b"tampered")
        with self.assertRaises(ValueError):self.install.launch(["--self-test"])
    def test_actual_installer_cli_and_entry_restrictions(self):
        script=ROOT/"packaging/trader_package.py";app=self.base/"cli.pyz";root=self.base/"cli-install"
        def call(*args):
            return subprocess.check_output([sys.executable,str(script),*map(str,args)],text=True,timeout=30)
        d=call("build","--source",ROOT,"--output",app).strip()
        self.assertEqual(d,self.digest)
        self.assertEqual(json.loads(call("install","--root",root,"--package",app,"--approved-sha256",d))["active"],d)
        self.assertIn("private Trader viewer self-test OK",call("launch","--root",root,"--","--self-test"))
        artifact=root/"trader-versions"/(d+".pyz")
        for args in (["integrated-fixture"],["--state-dir",str(root)],["--state-dir",str(self.base)],
                ["--state-dir",str(self.base/"fixture"),"--backup","fake"],["--state-dir",str(self.base/"fixture"),"--backup","fake","--fixture-id","FIXTURE_TEST"]):
            r=subprocess.run([sys.executable,"-I","-S",str(artifact),*args],stdin=subprocess.DEVNULL,capture_output=True,timeout=10)
            self.assertNotEqual(r.returncode,0)
        self.assertIsNone(json.loads(call("deactivate","--root",root))["active"])
        self.assertEqual(json.loads(call("rollback","--root",root))["active"],d)
    def test_all_ten_actual_installed_routes_and_state_hashes(self):
        self.install.activate(self.app,self.digest)
        source=self.base/"fictional";integrated_fixture(source);run_fixture(source/"catalog")
        digest=lambda:{rel:hashlib.sha256((source/rel).read_bytes()).hexdigest() for rel in ALLOWLIST}
        before=digest()
        proc=subprocess.Popen([sys.executable,"-I","-S",str(self.install.artifact(self.digest)),
            "--state-dir",str(source),"--port","0"],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            url=proc.stdout.readline().strip();self.assertTrue(url.startswith("http://127.0.0.1:"))
            opener=build_opener(ProxyHandler({}),HTTPCookieProcessor(CookieJar()))
            with opener.open(url,timeout=5) as r:body=r.read().decode();base=r.url.rstrip("/")
            self.assertNotIn("999.80",body)
            for tab,_ in TABS:
                with opener.open(base+"/fixture?tab="+tab,timeout=5) as r:
                    body=r.read().decode();self.assertIn("FICTIONAL FIXTURE",body)
                    self.assertIn('aria-current="page"',body)
            with self.assertRaises(HTTPError) as bad:opener.open(Request(base+"/fixture",method="POST"),timeout=5)
            self.assertEqual(bad.exception.code,405)
            with self.assertRaises(HTTPError) as bad:build_opener(ProxyHandler({})).open(base+"/fixture",timeout=5)
            self.assertEqual(bad.exception.code,401)
        finally:
            proc.terminate();proc.communicate(timeout=10)
        self.assertEqual(before,digest())
