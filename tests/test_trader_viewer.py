import http.client
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from decimal import Decimal as D
from unittest.mock import patch
import hashlib,json,sqlite3,subprocess,sys,unittest
from monstera.reconciliation import integrated_fixture,Ledger,Fill
from monstera.strategy_catalog import run_fixture
from monstera.fixture_backup import backup,NAME
from monstera.trader_viewer import TraderProjection,TraderServer,VerifiedBackup,approved,render,parse_filter,table,TABS

class TraderViewerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=TemporaryDirectory();cls.root=Path(cls.tmp.name)/"state"
        integrated_fixture(cls.root);run_fixture(cls.root/"catalog")
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()

    def setUp(self):
        self.server=TraderServer(self.root,0);self.thread=Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.addCleanup(self.stop)

    def stop(self):
        self.server.shutdown();self.server.server_close();self.thread.join(2)

    def get(self,path="/",headers=None,method="GET"):
        client=http.client.HTTPConnection("127.0.0.1",self.server.server_port,timeout=5)
        try:
            client.request(method,path,headers=headers or {})
            r=client.getresponse();return r.status,dict(r.getheaders()),r.read().decode()
        finally:client.close()

    def auth(self):
        status,headers,_=self.get("/?key="+self.server.session)
        self.assertEqual(status,303);self.assertEqual(headers["Location"],"/")
        self.assertIn("HttpOnly",headers["Set-Cookie"]);self.assertIn("SameSite=Strict",headers["Set-Cookie"])
        return {"Cookie":headers["Set-Cookie"].split(";",1)[0]}

    def test_approved_default_no_fixture_state_access(self):
        h=self.auth()
        with patch.object(self.server.projection,"snapshot",side_effect=AssertionError("default should not inspect fixture")):
            status,headers,body=self.get("/",h)
        self.assertEqual(status,200);self.assertIn("APPROVED ONLY",body)
        self.assertIn("No approved portfolio",body);self.assertNotIn("FIXTURE_X",body)
        self.assertIn("no-store",headers["Cache-Control"]);self.assertIn("frame-ancestors 'none'",headers["Content-Security-Policy"])

    def test_auth_and_loopback_origin(self):
        self.assertEqual(self.get("/")[0],401)
        self.assertEqual(self.get("/fixture?tab=overview")[0],401)
        self.assertEqual(self.get("/?key=wrong")[0],401)
        h=self.auth()
        for x in ({"Host":"evil.invalid"},{"Origin":"https://evil.invalid"},{"Sec-Fetch-Site":"cross-site"},{"Sec-Fetch-Site":"same-site"}):
            self.assertEqual(self.get("/fixture?tab=overview",{**h,**x})[0],403)
        self.assertEqual(self.get("/fixture?tab=overview",{**h,"Origin":"http://"+self.server.expected_host})[0],200)

    def test_all_fixture_tabs_and_verified_numeric_data(self):
        h=self.auth()
        markers={"overview":"999.80","portfolio":"FIXTURE_X","strategies":"Recorded validation decisions","risk":"Independent crisis protection",
            "allocation":"Recorded scaling plans","actions":"Historical model actions","reconcile":"Immutable review and correction history",
            "history":"Confirmed fictional fill evidence","mis":"Version / horizon attribution","health":"Encrypted backup status"}
        for tab,label in TABS:
            status,headers,body=self.get("/fixture?tab="+tab,h)
            self.assertEqual(status,200)
            self.assertIn("FICTIONAL FIXTURE",body);self.assertIn(markers[tab],body)
            self.assertIn('aria-current="page"',body)
            self.assertNotIn(self.server.session,body)
            self.assertNotIn("raw candles",body)
            self.assertIn("form-action 'self'",headers["Content-Security-Policy"])

    def test_filter_model_and_fills(self):
        h=self.auth()
        _,_,body=self.get("/fixture?tab=actions&symbol=FIXTURE_X&horizon=swing&status=filled",h)
        self.assertIn("FIXTURE_X",body);self.assertNotIn("FIXTURE_Y",body)
        _,_,body=self.get("/fixture?tab=history&symbol=FIXTURE_Y&from_tick=103&to_tick=103",h)
        self.assertIn("FIXTURE_Y",body);self.assertNotIn("FIXTURE_X",body)
        _,_,body=self.get("/fixture?tab=history&from_tick=999",h)
        self.assertIn("No recorded entries match",body)
        self.assertIn('form class="filters"',body)
        _,_,body=self.get("/fixture?tab=portfolio&symbol=FIXTURE_X",h)
        self.assertIn("Full-pool",body)
        self.assertIn("FIXTURE_X",body)
        _,_,body=self.get("/fixture?tab=mis&strategy=FIXTURE_A&horizon=swing",h)
        self.assertIn("FIXTURE_A:v1:swing",body);self.assertNotIn("FIXTURE_B:v1:intraday",body)

    def test_invalid_filter_routes_and_read_only(self):
        h=self.auth()
        for path in ("/fixture?tab=foo","/fixture?tab=portfolio&status=filled","/fixture?tab=history&status=filled",
                     "/fixture?tab=actions&symbol=%3Cscript%3E","/fixture?tab=actions&from_tick=10&to_tick=1",
                     "/fixture?tab=actions&tab=history","/fixture?tab=actions&foo=x"):
            self.assertEqual(self.get(path,h)[0],400,path)
        for path in ("/v1/state","/actual","/fixture-reconciliation.sqlite3","/.."):
            self.assertEqual(self.get(path,h)[0],404)
        for method in ("POST","PUT","DELETE","PATCH","OPTIONS","HEAD"):
            self.assertEqual(self.get("/fixture",h,method)[0],405)

    def test_escaping_every_table_cell(self):
        x=table(("<script>",),[("<img src=x onerror=alert(1)>",)])
        self.assertIn("&lt;script&gt;",x);self.assertIn("&lt;img",x);self.assertNotIn("<script>",x);self.assertNotIn("<img",x)

    def test_source_journals_unchanged_by_all_views(self):
        db=list(self.root.rglob("*.sqlite3"))
        before={p:hashlib.sha256(p.read_bytes()).digest() for p in db}
        h=self.auth()
        for tab,_ in TABS:self.get("/fixture?tab="+tab,h)
        self.assertEqual(before,{p:hashlib.sha256(p.read_bytes()).digest() for p in db})

    def test_missing_and_corrupt_do_not_show_values(self):
        import shutil
        with TemporaryDirectory() as t:
            root=Path(t)/"missing"
            x=TraderProjection(root).snapshot()
            self.assertEqual(x["availability"],"missing")
            self.assertFalse(root.exists())
            self.assertIn("Workspace unavailable",render(x,"overview",{}))
            shutil.copytree(self.root,root)
            db=sqlite3.connect(root/"fixture-reconciliation.sqlite3")
            db.execute("DROP TRIGGER journal_no_update");db.execute("UPDATE journal SET payload='{}' WHERE seq=2");db.commit();db.close()
            x=TraderProjection(root).snapshot()
            self.assertEqual(x["availability"],"unavailable")
            self.assertNotIn("999.80",render(x,"overview",{}))

    def test_backup_status_genuine_and_changed(self):
        try:import cryptography
        except ImportError:self.skipTest("optional crypto missing")
        with TemporaryDirectory() as t:
            dest=Path(t)/"backup";key=b"fixture temporary secret";fid="FIXTURE_VIEW_BACKUP"
            backup(self.root,dest,key,fid)
            v=VerifiedBackup(dest/NAME,key,fid)
            data=TraderProjection(self.root,v).snapshot()
            self.assertEqual(data["backup"]["status"],"verified")
            self.assertTrue(data["backup"]["matches_viewed_journal_heads"])
            self.assertEqual(data["backup"]["freshness"],"today_current")
            self.assertIn("Daily freshness (IST)",render(data,"health",{}))
            self.assertIn("Verified during this local session",render(data,"health",{}))
            (dest/NAME).write_bytes(b"damaged")
            self.assertEqual(TraderProjection(self.root,v).snapshot()["backup"]["status"],"changed_or_unavailable")

    def test_actual_cli_entry_point_and_session(self):
        proc=subprocess.Popen([sys.executable,"-m","monstera.cli","trader-viewer","--state-dir",str(self.root),"--port","0"],
                              stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            url=proc.stdout.readline().strip()
            from urllib.parse import urlsplit
            u=urlsplit(url);self.assertEqual(u.hostname,"127.0.0.1")
            c=http.client.HTTPConnection(u.hostname,u.port,timeout=5)
            c.request("GET",u.path+"?"+u.query);r=c.getresponse();r.read();self.assertEqual(r.status,303)
            cookie=r.getheader("Set-Cookie").split(";",1)[0];c.close()
            c=http.client.HTTPConnection(u.hostname,u.port,timeout=5)
            c.request("GET","/fixture?tab=overview",headers={"Cookie":cookie})
            r=c.getresponse();self.assertEqual(r.status,200);self.assertIn("999.80",r.read().decode());c.close()
        finally:
            proc.terminate();proc.wait(5);proc.stdout.close();proc.stderr.close()
