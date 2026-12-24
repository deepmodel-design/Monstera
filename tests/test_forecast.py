import unittest
from dataclasses import replace
from datetime import datetime,timedelta,timezone
from decimal import Decimal as D
from tempfile import TemporaryDirectory
from pathlib import Path
import subprocess,sys,json,shutil
from monstera.access import Rights,Use
from monstera.contracts import Evidence,Horizon,digest
from monstera.forecast import Forecast,Scenario,ForecastJournal,fixture_rights

class ForecastTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.now=datetime(2026,1,5,9,tzinfo=timezone.utc)
        self.end=self.now+timedelta(hours=1)
        self.rights=fixture_rights()
        self.j=ForecastJournal(self.root,"bheema",self.rights)
        self.f=Forecast("bheema","FIXTURE_A",Horizon.INTRADAY,self.now,self.end,"v1",(
            Scenario(D(".2"),D("-.1")),Scenario(D(".5"),D("0")),Scenario(D(".3"),D(".2"))))
    def evidence(self,t):
        return Evidence("fictional","fixture:test",t,t,t,digest("test"),self.rights.id,True)
    def issue(self):
        return self.j.freeze(self.f,self.evidence(self.now),self.now)
    def score(self,key,**kw):
        args=dict(key=key,target=self.f.target,horizon=self.f.horizon,observed_at=self.end,
            realized_return=D(".03"),evidence=self.evidence(self.end),now=self.end)
        args.update(kw);return self.j.observe(**args)
    def test_scope_denies_claimed_kite_permissions(self):
        r=Rights("kite","kite",frozenset(Use),True)
        for use in (Use.PAPER,Use.STORAGE,Use.DISPLAY,Use.TELEGRAM,Use.FORECAST,Use.OUTCOME,Use.EXTERNAL_AI):
            self.assertFalse(r.allows(use))
        with self.assertRaises(PermissionError):ForecastJournal(self.root,"arjuna",r)
    def test_fake_synthetic_https_is_rejected(self):
        with self.assertRaises(ValueError):replace(self.evidence(self.now),url="https://api.kite.trade/quote")
    def test_rights_before_write(self):
        malformed=replace(self.evidence(self.now),rights_id="foreign")
        with self.assertRaises(PermissionError):self.j.freeze(self.f,malformed,self.now)
        self.assertFalse(self.j.path.exists())
    def test_no_real_data(self):
        e=replace(self.evidence(self.now),synthetic=False,url="https://api.kite.trade/quote")
        with self.assertRaises(PermissionError):self.j.freeze(self.f,e,self.now)
        with self.assertRaises(PermissionError):replace(self.f,target="RELIANCE")
    def test_prospective_maturation(self):
        key=self.issue()
        self.assertEqual(self.j.summary()["pending"],1)
        with self.assertRaises((PermissionError,ValueError)):self.score(key,now=self.now)
        with self.assertRaises(ValueError):self.score(key,target="FIXTURE_B")
        with self.assertRaises(ValueError):self.score(key,horizon=Horizon.SWING)
        with self.assertRaises(ValueError):self.score(key,observed_at=self.end+timedelta(minutes=1))
        self.score(key)
        s=self.j.summary()
        self.assertEqual(s["matured"],1);self.assertFalse(s["promotion_allowed"])
        self.assertEqual(s["scores"][0]["absolute_error"],D(".01"))
        self.assertEqual(s["scores"][0]["directional_brier"],D(".49"))
        with self.assertRaises(ValueError):self.score(key)
        with self.assertRaises(ValueError):self.issue()
    def test_no_backdate_or_future_inputs(self):
        with self.assertRaises(ValueError):self.j.freeze(self.f,self.evidence(self.now),self.end)
        with self.assertRaises(PermissionError):self.j.freeze(self.f,self.evidence(self.end),self.now)
    def test_independent_profile(self):
        key=self.issue()
        a=ForecastJournal(self.root,"arjuna",self.rights)
        with self.assertRaises(ValueError):a.freeze(self.f,self.evidence(self.now),self.now)
        shutil.copyfile(self.j.path,a.path)
        with self.assertRaises(ValueError):a.summary()
    def test_no_positions_or_raw_prices(self):
        key=self.issue();self.score(key)
        from monstera.journal import Journal
        j=Journal(self.j.path)
        try:
            from monstera.ledger import rows
            for _,kind,p,_ in rows(j):
                self.assertNotIn("cash",p);self.assertNotIn("qty",p);self.assertNotIn("price",p)
                self.assertNotIn("pnl",p);self.assertNotIn("body",p)
        finally:j.close()
    def test_foreign_raw_payload_rejected_even_with_valid_chain(self):
        key=self.issue()
        from monstera.journal import Journal
        j=Journal(self.j.path)
        try:
            j.append("outcome",{"key":key,"profile":"bheema","observed_at":self.end,
                "realized_return":"0.1","evidence_hash":digest("test"),"raw_price":"100"})
        finally:j.close()
        with self.assertRaises(ValueError):self.j.summary()
    def test_actual_cli(self):
        result=subprocess.run([sys.executable,"-m","monstera.cli","forecast-fixture","--state-dir",str(self.root/"demo")],check=True,capture_output=True,text=True)
        self.assertEqual(len(json.loads(result.stdout)["profiles"]),5)
        result=subprocess.run([sys.executable,"-m","monstera.cli","forecast-status","--profile","bheema","--state-dir",str(self.root/"demo")],check=True,capture_output=True,text=True)
        self.assertEqual(json.loads(result.stdout)["matured"],1)
