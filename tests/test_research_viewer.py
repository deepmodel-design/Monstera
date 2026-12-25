import secrets,tempfile,threading,unittest
from decimal import Decimal as D
from datetime import timedelta
from pathlib import Path
from urllib.request import urlopen,build_opener,HTTPCookieProcessor
from urllib.error import HTTPError
from http.cookiejar import CookieJar
from monstera.forecast_research import run_fixture
from monstera.forecast_worker import ForecastClient,Worker
from monstera.research_viewer import ResearchWorker,ResearchServer,ResearchClient,ResearchViewer,render,now
from monstera.dashboard import read_json,write_json

class ResearchViewerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/"research";self.worker=ResearchWorker(self.root)
    def run_fixture(self):return run_fixture(self.root,2)
    def test_empty_and_incomplete_workspace(self):
        self.assertEqual(self.worker.snapshot()["availability"],"not_started")
        self.assertFalse(self.root.exists())
        self.root.mkdir();(self.root/"paper.sqlite3").touch()
        with self.assertRaises(ValueError):self.worker.snapshot()
    def test_verified_funnel_and_staleness(self):
        r=self.run_fixture()
        before={str(p):p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        data=self.worker.snapshot()
        self.assertEqual(data["screened"],32)
        self.assertEqual(data["shortlisted"],r["shortlisted"])
        self.assertEqual(data["availability"],"available")
        self.assertEqual(self.worker.snapshot(now()+timedelta(minutes=10))["availability"],"stale")
        html=render(data)
        self.assertIn("FICTIONAL MODEL RESEARCH",html)
        self.assertIn("32 actual screen decisions",html)
        self.assertIn("MAE not better",html)
        self.assertIn("Passive Brier",html)
        self.assertNotIn("Virtual NAV",html)
        self.assertEqual(before,{str(p):p.read_bytes() for p in self.root.rglob("*") if p.is_file()})
    def test_report_tamper_even_if_gate_unchanged(self):
        self.run_fixture();s=read_json(self.worker.path)
        # Small change that does not affect the shortlist gate must still fail.
        row=s["model_reports"][0]
        row["holdout_mae"]=str(D(row["holdout_mae"])+D(".000000000001"))
        write_json(self.worker.path,s)
        with self.assertRaises(ValueError):self.worker.snapshot()
    def test_count_and_raw_field_rejection(self):
        self.run_fixture();s=read_json(self.worker.path)
        s["screened"]+=1;write_json(self.worker.path,s)
        with self.assertRaises(ValueError):self.worker.snapshot()
        s["screened"]-=1;s["model_reports"][0]["candles"]=[100]
        write_json(self.worker.path,s)
        with self.assertRaises(ValueError):self.worker.snapshot()
    def test_summary_cohort_mismatch(self):
        self.run_fixture();s=read_json(self.worker.path)
        s["cohort_comparison"]["horizons"][0]["profiles"][0]["mae"]="0"
        write_json(self.worker.path,s)
        with self.assertRaises(ValueError):self.worker.snapshot()
    def test_static_mode_is_separate(self):
        Worker(self.root).run("freeze")
        with self.assertRaises(ValueError):self.worker.snapshot()
    def test_http_auth_cross_mode_and_viewer(self):
        self.run_fixture();token=secrets.token_urlsafe(40)
        with ResearchServer(self.root,token,0) as api:
            th=threading.Thread(target=api.serve_forever,daemon=True);th.start()
            origin="http://"+api.expected_host
            with ResearchViewer(ResearchClient(origin,token),0) as viewer:
                tv=threading.Thread(target=viewer.serve_forever,daemon=True);tv.start()
                try:
                    with self.assertRaises(HTTPError) as err:urlopen(origin+"/v1/snapshot")
                    self.assertEqual(err.exception.code,401)
                    with self.assertRaises(ValueError):ForecastClient(origin,token).fetch()
                    self.assertEqual(ResearchClient(origin,token).fetch()["screened"],32)
                    with self.assertRaises(HTTPError) as err:urlopen("http://"+viewer.expected_host+"/")
                    self.assertEqual(err.exception.code,401)
                    opener=build_opener(HTTPCookieProcessor(CookieJar()))
                    with opener.open(viewer.launch_url) as res:html=res.read().decode()
                    self.assertIn("32 actual screen decisions",html)
                    self.assertNotIn(token,html)
                    s=read_json(self.worker.path);s["screened"]=3000;write_json(self.worker.path,s)
                    with self.assertRaises(HTTPError) as err:ResearchClient(origin,token).fetch()
                    self.assertEqual(err.exception.code,503)
                    with opener.open("http://"+viewer.expected_host+"/") as res:html=res.read().decode()
                    self.assertIn("Offline / unavailable",html)
                    self.assertNotIn("32 actual screen decisions",html)
                finally:
                    viewer.shutdown();tv.join();api.shutdown();th.join()
