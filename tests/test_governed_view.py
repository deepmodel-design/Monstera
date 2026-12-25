import hashlib,importlib.util,json,os,secrets,shutil,subprocess,sys,tempfile,threading,unittest,sqlite3
from copy import deepcopy
from pathlib import Path
from urllib.request import Request,build_opener,ProxyHandler,HTTPCookieProcessor
from urllib.error import HTTPError
from http.cookiejar import CookieJar
from monstera import governed_report as governed,governed_snapshot as snap,governed_view as view

ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("viewer_package", ROOT/"packaging/viewer_package.py")
pkg=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(pkg)

class GovernedViewerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.root=Path(cls.tmp.name)
        cls.complete=cls.root/"complete";cls.constrained=cls.root/"constrained"
        cls.r1=governed.run(cls.complete)
        cls.r2=governed.run(cls.constrained,budget_variant="profile-review-cap",restart_variant="restart-after-issue")
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def hashes(self,root):return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob("*") if p.is_file()}
    def test_projection_and_source_unchanged(self):
        old=self.hashes(self.complete);w=snap.Worker(self.complete)
        r=w.snapshot();self.assertEqual(r,w.snapshot());self.assertEqual(old,self.hashes(self.complete))
        self.assertEqual(r["valid_role_work"],8)
        self.assertEqual(r["native_notices"],0);self.assertEqual(r["report_digest"],snap.digest(self.r1["report"]))
        self.assertEqual(r["shared_resources"]["consumed_fixture"]["input_tokens"],5040)
        self.assertNotIn("forecast_digest",json.dumps(r));self.assertNotIn("model_version",json.dumps(r))
        self.assertNotIn("budget_plan",json.dumps(r))
        self.assertIn("NOT_READY",view.render(r))
    def test_constrained_view_and_reject_forged_projection(self):
        w=snap.Worker(self.constrained,budget_variant="profile-review-cap",restart_variant="restart-after-issue")
        r=w.snapshot();self.assertEqual(r["valid_role_work"],7)
        html=view.render(r);self.assertIn("Coverage incomplete",html);self.assertIn("forecast predates restart",html)
        self.assertIn("profile_cap",html);self.assertIn("7/8",html)
        for op in ("raw","count","actual","notice","cap"):
            x=deepcopy(r)
            if op=="raw":x["profiles"][0]["raw_price"]=123
            elif op=="count":x["valid_role_work"]=8
            elif op=="actual":x["actual_bill"]=0
            elif op=="notice":x["native_notices"]=1
            else:x["shared_resources"]["held_fixture"]["input_tokens"]+=1
            with self.assertRaises(ValueError):view.validate(x)
    def test_missing_corrupt_and_cache_invalidation(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);w=snap.Worker(root)
            self.assertEqual(w.snapshot()["availability"],"not_started")
            self.assertNotIn("valid_role_work",w.snapshot())
            shutil.copytree(self.complete,root,dirs_exist_ok=True)
            self.assertEqual(w.snapshot()["valid_role_work"],8)
            p=root/"budget/budget-governor.sqlite3";p.write_bytes(b"corrupt")
            with self.assertRaises((ValueError,sqlite3.Error)):w.snapshot()
            self.assertIsNone(w.cached)
            self.assertIn("No figures displayed",view.render())
            self.assertNotIn("8/8",view.render())
    def test_http_auth_readonly_cross_mode(self):
        token=secrets.token_urlsafe(40)
        old=self.hashes(self.complete)
        with snap.GovernedServer(self.complete,token,0) as api:
            t=threading.Thread(target=api.serve_forever,daemon=True);t.start()
            try:
                base="http://"+api.expected_host
                opener=build_opener(ProxyHandler({}))
                with self.assertRaises(HTTPError) as ex:opener.open(base+"/v1/snapshot")
                self.assertEqual(ex.exception.code,401)
                req=Request(base+"/v1/snapshot",headers={"Authorization":"Bearer "+token},method="POST")
                with self.assertRaises(HTTPError) as ex:opener.open(req)
                self.assertEqual(ex.exception.code,405)
                self.assertEqual(view.GovernedClient(base,token).fetch()["valid_role_work"],8)
                with view.GovernedViewer(view.GovernedClient(base,token),0) as ui:
                    tt=threading.Thread(target=ui.serve_forever,daemon=True);tt.start()
                    try:
                        with self.assertRaises(HTTPError) as ex:opener.open("http://"+ui.expected_host+"/")
                        self.assertEqual(ex.exception.code,401)
                        browser=build_opener(ProxyHandler({}),HTTPCookieProcessor(CookieJar()))
                        with browser.open(ui.launch_url,timeout=12) as response:html=response.read().decode()
                        self.assertIn("Governed research control room",html);self.assertIn("8/8",html)
                        self.assertNotIn(token,html);self.assertNotIn(ui.session,html)
                    finally:ui.shutdown();tt.join()
            finally:api.shutdown();t.join()
        self.assertEqual(old,self.hashes(self.complete))
    def test_actual_packaged_governed_mode(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"viewer.pyz";data=pkg.build(ROOT);path.write_bytes(data)
            install=pkg.Installation(Path(d)/"install");approved=pkg.sha(data);install.activate(path,approved)
            token=secrets.token_urlsafe(40)
            with snap.GovernedServer(self.constrained,token,0,budget_variant="profile-review-cap",restart_variant="restart-after-issue") as api:
                thread=threading.Thread(target=api.serve_forever,daemon=True);thread.start()
                proc=subprocess.Popen([sys.executable,"-I","-S",str(install.artifact(approved)),
                    "--mode","governed","--origin","http://"+api.expected_host,"--port","0"],
                    env={**os.environ,"MONSTERA_VIEW_TOKEN":token},stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
                try:
                    launch=proc.stdout.readline().strip();self.assertTrue(launch.startswith("http://127.0.0.1:"))
                    client=build_opener(ProxyHandler({}),HTTPCookieProcessor(CookieJar()))
                    with client.open(launch,timeout=12) as response:html=response.read().decode()
                    self.assertIn("Coverage incomplete",html);self.assertIn("7/8",html);self.assertNotIn(token,html)
                finally:proc.terminate();proc.communicate(timeout=10);api.shutdown();thread.join()

if __name__=="__main__":unittest.main()
