import hashlib
import http.client
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from monstera.fixture_history import build
from monstera.reconciliation import Ledger, integrated_fixture
from monstera.strategy_catalog import run_fixture
from monstera.trader_viewer import TraderServer, table

class IndexedViewerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/"state"
        integrated_fixture(self.root);run_fixture(self.root/"catalog")
        self.path=self.root/"fixture-confirmed-history.sqlite3"
        self.server=TraderServer(self.root,0)
        self.thread=Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.addCleanup(self.stop)
    def stop(self):
        self.server.shutdown();self.server.server_close();self.thread.join(2)
    def get(self,url,cookie=None,method="GET"):
        c=http.client.HTTPConnection("127.0.0.1",self.server.server_port,timeout=10)
        try:
            c.request(method,url,headers={"Cookie":cookie} if cookie else {})
            r=c.getresponse();return r.status,dict(r.getheaders()),r.read().decode()
        finally:c.close()
    def auth(self):
        status,headers,_=self.get("/?key="+self.server.session)
        self.assertEqual(status,303)
        return headers["Set-Cookie"].split(";",1)[0]
    def hashes(self):
        return {p:hashlib.sha256(p.read_bytes()).digest() for p in self.root.rglob("*.sqlite3")}
    def test_actual_http_source_integrity_and_filters(self):
        self.assertEqual(self.get("/fixture-index")[0],401)
        h=self.auth()
        before=self.hashes()
        code,_,body=self.get("/fixture-index",h)
        self.assertEqual(code,200);self.assertIn("Indexed history unavailable",body)
        self.assertEqual(before,self.hashes())
        build(Ledger(self.root),self.path);before=self.hashes()
        code,headers,body=self.get("/fixture-index",h)
        self.assertEqual(code,200);self.assertIn("Verified indexed fictional fill history",body)
        self.assertIn("Matching confirmed fills: 2",body)
        self.assertIn("Original action ref",body);self.assertIn("Effective action ref",body)
        self.assertIn("FIXTURE_X",body);self.assertIn("FIXTURE_Y",body)
        self.assertIn("no-store",headers["Cache-Control"])
        _,_,body=self.get("/fixture-index?symbol=FIXTURE_X",h)
        self.assertIn("Matching confirmed fills: 1",body);self.assertNotIn("FIXTURE_Y",body)
        _,_,body=self.get("/fixture-index?symbol=FIXTURE_UNKNOWN",h)
        self.assertIn("Matching confirmed fills: 0",body)
        for qs in ("cursor=%5B%5D","symbol=%3Cscript%3E","symbol=FIXTURE_X&symbol=FIXTURE_Y","foo=x"):
            _,_,body=self.get("/fixture-index?"+qs,h)
            self.assertIn("Indexed history unavailable",body);self.assertNotIn("FIXTURE_INTEGRATED_FILL",body)
        self.assertEqual(self.get("/fixture-index",h,method="POST")[0],405)
        self.assertEqual(before,self.hashes())
    def test_stale_and_tampered_cache_fails_closed(self):
        h=self.auth();build(Ledger(self.root),self.path)
        with sqlite3.connect(self.path) as c:c.execute("UPDATE confirmed SET effective_action_ref='FIXTURE_FORGED'")
        _,_,body=self.get("/fixture-index",h)
        self.assertIn("Indexed history unavailable",body);self.assertNotIn("FIXTURE_FORGED",body)
        build(Ledger(self.root),self.path)
        Ledger(self.root).advance_clock(250)
        _,_,body=self.get("/fixture-index",h)
        self.assertIn("Indexed history unavailable",body)
    def test_streaming_table_count_bound_and_escaping(self):
        body=table(("record",),((f"<{i}>",) for i in range(1001)))
        self.assertIn("Showing 100 of 1001",body)
        self.assertIn("&lt;99&gt;",body);self.assertNotIn("&lt;100&gt;",body)
