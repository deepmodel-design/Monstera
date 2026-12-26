"""Real authenticated local HTTP and installed portable package, synthetic fixtures only."""
import hashlib,json,subprocess,sys,tempfile,threading,unittest,re,html
from pathlib import Path
from decimal import Decimal as D
from urllib.request import build_opener,ProxyHandler,HTTPCookieProcessor,Request
from urllib.error import HTTPError
from http.cookiejar import CookieJar
from monstera.trader_viewer import TraderServer,TypedHistoryProjection
from monstera.typed_fixture_receipt_store import TypedReceiptStore,RECEIPT_NAME
from monstera.typed_fixture_journal import NAME
from monstera.typed_risk_fixture_ledger import TypedRiskFixtureLedger
from monstera.trader_risk import ProfileRegistry,proposal,fixture_answers
from test_typed_risk_multiposition import multi_cycle
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'packaging'))
try:import trader_package as pkg
finally:sys.path.pop(0)

class TypedTraderViewerTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.p=Path(tmp.name)
        a=self.p/'authority';a.mkdir();self.jp=self.p/NAME;self.ap=a/RECEIPT_NAME;self.rp=self.p/'caller-receipt.json'
        self.reg=ProfileRegistry(self.p/'profiles');self.key=self.reg.submit(proposal(fixture_answers(),'very_high'));self.reg.select_fixture(self.key,1,'FIXTURE_SELECTION')
        with TypedReceiptStore(self.jp,self.ap,create=True) as st:
            l=TypedRiskFixtureLedger(st,expected_receipt=st.receipt());l.init(D(100000))
            for n in range(3):multi_cycle(l,self.reg,self.key,n)
            self.receipt=l.receipt()
        self.rp.write_text(json.dumps(self.receipt))
    def hashes(self):return {p:hashlib.sha256(p.read_bytes()).hexdigest() for p in (self.jp,self.ap,self.rp)}
    def test_installed_explicit_route_actual_http_no_source_writes(self):
        data=pkg.build(ROOT);artifact=self.p/'candidate.pyz';artifact.write_bytes(data);install=pkg.TraderInstallation(self.p/'program');sha=pkg.sha(data);install.activate(artifact,sha)
        before=self.hashes()
        proc=subprocess.Popen([sys.executable,'-I','-S',str(install.artifact(sha)),'--state-dir',str(self.p/'nonexistent-legacy'),'--typed-journal',str(self.jp),'--typed-authority',str(self.ap),'--typed-receipt',str(self.rp),'--port','0'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            u=proc.stdout.readline().strip();self.assertTrue(u.startswith('http://127.0.0.1:'),u)
            op=build_opener(ProxyHandler({}),HTTPCookieProcessor(CookieJar()))
            with op.open(u,timeout=5) as r:
                base=r.url.rstrip('/');self.assertIn('Open pinned typed fictional history',r.read().decode())
            path=base+'/fixture-typed-history?symbol=FIXTURE_X&limit=2'
            with op.open(path,timeout=5) as r:
                body=r.read().decode();self.assertIn('Matching confirmed fills: 9',body);self.assertIn('Next page',body);self.assertIn('FIXTURE_X',body);self.assertNotIn('FIXTURE_Y',body)
                self.assertIn("form-action 'self'",r.headers['Content-Security-Policy'])
            pages=[body]
            while True:
                m=re.search(r'href="([^"]+)">Next page</a>',pages[-1])
                if not m:break
                with op.open(base+html.unescape(m.group(1)),timeout=5) as r:pages.append(r.read().decode())
                self.assertLessEqual(len(pages),5)
            self.assertEqual(len(pages),5)
            refs=[ref for page in pages for ref in re.findall(r'<td>(FIXTURE_(?:BUY|CLOSE|REST)_\d+(?:_\d+)?)</td><td>FIXTURE_ACTION_',page)]
            self.assertEqual(len(refs),9);self.assertEqual(len(set(refs)),9)
            with op.open(base+'/fixture-typed-history?limit=101',timeout=5) as r:self.assertIn('Typed history unavailable',r.read().decode())

            with self.assertRaises(HTTPError) as bad:build_opener(ProxyHandler({})).open(path,timeout=5)
            self.assertEqual(bad.exception.code,401)
            with self.assertRaises(HTTPError) as bad:op.open(Request(path,method='POST'),timeout=5)
            self.assertEqual(bad.exception.code,405)
        finally:proc.terminate();proc.communicate(timeout=10)
        self.assertEqual(before,self.hashes());self.assertFalse((self.p/'nonexistent-legacy').exists())
    def test_default_absent_and_stale_receipt_refused(self):
        for projection in (None,TypedHistoryProjection(self.jp,self.ap,self.receipt)):
            if projection:
                with TypedReceiptStore(self.jp,self.ap) as st:
                    l=TypedRiskFixtureLedger(st,expected_receipt=self.receipt);multi_cycle(l,self.reg,self.key,3)
            with TraderServer(self.p/'missing',0,typed_history=projection) as server:
                t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
                try:
                    op=build_opener(ProxyHandler({}),HTTPCookieProcessor(CookieJar()))
                    with op.open(server.launch_url,timeout=5) as r:base=r.url.rstrip('/')
                    if projection is None:
                        with self.assertRaises(HTTPError) as bad:op.open(base+'/fixture-typed-history',timeout=5)
                        self.assertEqual(bad.exception.code,404)
                    else:
                        with op.open(base+'/fixture-typed-history',timeout=5) as r:body=r.read().decode()
                        self.assertIn('Typed history unavailable',body);self.assertNotIn('FIXTURE_BUY_',body)
                finally:server.shutdown();t.join(5)
    def test_installed_warm_cache_refuses_advanced_source(self):
        data=pkg.build(ROOT);artifact=self.p/'candidate.pyz';artifact.write_bytes(data)
        install=pkg.TraderInstallation(self.p/'program');sha=pkg.sha(data);install.activate(artifact,sha)
        proc=subprocess.Popen([sys.executable,'-I','-S',str(install.artifact(sha)),'--state-dir',str(self.p/'nonexistent-legacy'),
            '--typed-journal',str(self.jp),'--typed-authority',str(self.ap),'--typed-receipt',str(self.rp),'--port','0'],
            stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            u=proc.stdout.readline().strip();self.assertTrue(u.startswith('http://127.0.0.1:'),u)
            op=build_opener(ProxyHandler({}),HTTPCookieProcessor(CookieJar()))
            with op.open(u,timeout=5) as r:base=r.url.rstrip('/')
            path=base+'/fixture-typed-history?symbol=FIXTURE_X&limit=2'
            with op.open(path,timeout=5) as r:
                body=r.read().decode();self.assertIn('Matching confirmed fills: 9',body)
            next_path=base+html.unescape(re.search(r'href="([^"]+)">Next page</a>',body).group(1))
            with op.open(next_path,timeout=5) as r:self.assertIn('Matching confirmed fills: 9',r.read().decode())
            # Real external fixture source change, not a mocked stale flag.
            with TypedReceiptStore(self.jp,self.ap) as st:
                ledger=TypedRiskFixtureLedger(st,expected_receipt=self.receipt)
                multi_cycle(ledger,self.reg,self.key,3)
            updated=self.hashes()
            for path in (next_path,base+'/fixture-typed-history'):
                with op.open(path,timeout=5) as r:
                    body=r.read().decode()
                    self.assertIn('Typed history unavailable',body);self.assertNotIn('FIXTURE_BUY_',body)
            self.assertEqual(updated,self.hashes())
        finally:proc.terminate();proc.communicate(timeout=10)
        self.assertFalse((self.p/'nonexistent-legacy').exists())
