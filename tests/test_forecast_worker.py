import unittest,tempfile,json,secrets,threading
from pathlib import Path
from datetime import timedelta
from decimal import Decimal as D
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from monstera.forecast_worker import (Worker,ForecastSnapshotServer,ForecastClient,comparison,
    plan,evidence,PROFILES,validate_snapshot,render,now)
from monstera.forecast import ForecastJournal,fixture_rights
from monstera.dashboard import write_json

class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/"forecast";self.w=Worker(self.root)
    def freeze(self):return self.w.run("freeze")
    def mature(self):self.freeze();return self.w.run("mature")
    def test_read_before_start_no_write(self):
        self.assertEqual(self.w.snapshot()["availability"],"not_started")
        self.assertFalse(self.root.exists())
    def test_freeze_and_mature(self):
        f=self.freeze()
        self.assertTrue(all(r["pending"]==4 for r in f["counts"]))
        self.assertTrue(all(r["matched"]==0 and r["unmatched"]==1 for r in f["horizons"]))
        self.assertTrue(all(v["mae"] is None for r in f["horizons"] for v in r["profiles"]))
        self.freeze()
        r=self.w.run("mature")
        self.assertTrue(all(c["matured"]==4 for c in r["counts"]))
        self.assertTrue(all(h["matched"]==1 for h in r["horizons"]))
        self.assertEqual(r["horizons"][0]["profiles"][0]["mae"],"0.002")
        self.assertFalse(r["actual_data"]);self.assertFalse(r["promotion_allowed"])
        r2=self.w.run("mature");self.assertEqual(r2["counts"],r["counts"])
        with self.assertRaises(ValueError):self.freeze()
    def test_mature_before_freeze(self):
        with self.assertRaises(ValueError):self.w.run("mature")
        self.assertFalse(self.w.path.exists())
    def test_only_matched_cohorts(self):
        self.freeze()
        p="bheema";x=next(plan(p));j=ForecastJournal(self.root,p,fixture_rights())
        j.observe(x.key,x.target,x.horizon,x.maturity,D(".01"),evidence(x.maturity,"outcome-"+x.target),x.maturity)
        r=comparison(self.root);self.assertEqual(r["counts"][0]["matured"],1)
        self.assertEqual(r["horizons"][0]["matched"],0)
        self.assertEqual(self.w.run("mature")["horizons"][0]["matched"],1)
    def test_conflicting_reference(self):
        self.freeze()
        for p in PROFILES:
            x=next(plan(p));j=ForecastJournal(self.root,p,fixture_rights())
            actual=D(".02") if p=="arjuna" else D(".01")
            j.observe(x.key,x.target,x.horizon,x.maturity,actual,evidence(x.maturity,"outcome-"+x.target),x.maturity)
        with self.assertRaises(ValueError):comparison(self.root)
        with self.assertRaises(ValueError):self.w.run("mature")
        self.assertEqual(self.w.snapshot()["phase"],"frozen")
    def test_foreign_workspace(self):
        self.root.mkdir();(self.root/"league").mkdir()
        with self.assertRaises(PermissionError):self.freeze()
        self.assertFalse(self.w.path.exists())
    def test_wrong_schema_or_raw_leak_blocked(self):
        r=self.mature();r["horizons"][0]["profiles"][0]["cash"]="100"
        write_json(self.w.path,r)
        with self.assertRaises(ValueError):self.w.snapshot()
    def test_stale_and_no_paper_fields(self):
        self.mature();r=self.w.snapshot(now()+timedelta(minutes=10))
        self.assertEqual(r["availability"],"stale");html=render(r)
        self.assertIn("Stale fixture",html);self.assertNotIn("Virtual NAV",html)
        self.assertNotIn("Net profit",html)
    def test_http_viewer_cookie_and_offline(self):
        from monstera.forecast_worker import ForecastViewerServer
        from urllib.request import build_opener,HTTPCookieProcessor
        from http.cookiejar import CookieJar
        self.freeze();token=secrets.token_urlsafe(40)
        with ForecastSnapshotServer(self.root,token,0) as api:
            ta=threading.Thread(target=api.serve_forever,daemon=True);ta.start()
            client=ForecastClient("http://"+api.expected_host,token)
            with ForecastViewerServer(client,0) as viewer:
                tv=threading.Thread(target=viewer.serve_forever,daemon=True);tv.start()
                try:
                    with self.assertRaises(HTTPError) as error:urlopen("http://"+viewer.expected_host+"/")
                    self.assertEqual(error.exception.code,401)
                    opener=build_opener(HTTPCookieProcessor(CookieJar()))
                    with opener.open(viewer.launch_url) as r:html=r.read().decode()
                    self.assertIn("FICTIONAL FORECAST",html);self.assertIn("Matched: 0",html)
                    self.assertNotIn(token,html);self.assertNotIn("Virtual NAV",html)
                    self.w.run("mature")
                    with opener.open("http://"+viewer.expected_host+"/") as r:html=r.read().decode()
                    self.assertIn("Matched: 1",html)
                    api.shutdown();ta.join();api.server_close()
                    with opener.open("http://"+viewer.expected_host+"/") as r:html=r.read().decode()
                    self.assertIn("Offline / unavailable",html);self.assertNotIn("Matched: 1",html)
                finally:viewer.shutdown();tv.join();api.shutdown();ta.join()
    def test_transport_auth_and_cross_mode(self):
        self.mature();token=secrets.token_urlsafe(40)
        with ForecastSnapshotServer(self.root,token,0) as server:
            th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
            url="http://"+server.expected_host
            try:
                with self.assertRaises(HTTPError) as error:urlopen(url+"/v1/snapshot")
                self.assertEqual(error.exception.code,401)
                c=ForecastClient(url,token);r=c.fetch();self.assertEqual(r["phase"],"matured")
                for method,host,code in (("POST",server.expected_host,405),("GET","wrong",403)):
                    q=Request(url+"/v1/snapshot",method=method,headers={"Authorization":"Bearer "+token,"Host":host})
                    with self.assertRaises(HTTPError) as error:urlopen(q)
                    self.assertEqual(error.exception.code,code)
                from monstera.private_worker import SnapshotClient
                with self.assertRaises(ValueError):SnapshotClient(url,token).fetch()
            finally:server.shutdown();th.join()
