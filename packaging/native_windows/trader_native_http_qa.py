"""Exercise actual embedded Python installed Trader read-only HTTP on Windows."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from http.cookiejar import CookieJar
from urllib.request import build_opener, HTTPCookieProcessor, ProxyHandler, Request
from urllib.error import HTTPError

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from monstera.reconciliation import integrated_fixture
from monstera.strategy_catalog import run_fixture
from monstera.trader_viewer import ALLOWLIST, TABS

def main():
    if sys.platform!="win32" or len(sys.argv)!=2:raise RuntimeError("Windows native fixture root required")
    app=Path(sys.argv[1]).absolute()
    state=app/"program"
    pointer=json.loads((state/"trader-activation.json").read_text())
    approved=pointer["active"]
    archive=state/"trader-versions"/(approved+".pyz")
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=approved:raise RuntimeError("installed candidate hash mismatch")
    with tempfile.TemporaryDirectory(prefix="monstera-trader-native-state-") as tmp:
        fixture=Path(tmp)/"fictional";integrated_fixture(fixture);run_fixture(fixture/"catalog")
        hashes=lambda:{rel:hashlib.sha256((fixture/rel).read_bytes()).hexdigest() for rel in ALLOWLIST}
        before=hashes()
        proc=subprocess.Popen([str(app/"runtime/python.exe"),"-I","-S",str(archive),
            "--state-dir",str(fixture),"--port","0"],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
        try:
            url=proc.stdout.readline().strip()
            if not url.startswith("http://127.0.0.1:"):raise RuntimeError("native Trader viewer didn't launch")
            browser=build_opener(ProxyHandler({}),HTTPCookieProcessor(CookieJar()))
            with browser.open(url,timeout=8) as response:
                body=response.read().decode();base=response.url.rstrip("/")
            if "999.80" in body:raise RuntimeError("approved-only view leaked fixture")
            for tab,_ in TABS:
                with browser.open(base+"/fixture?tab="+tab,timeout=8) as response:body=response.read().decode()
                if "FICTIONAL FIXTURE" not in body or 'aria-current="page"' not in body:
                    raise RuntimeError("fixture tab did not render")
            for opener,request,code in ((browser,Request(base+"/fixture",method="POST"),405),
                (build_opener(ProxyHandler({})),base+"/fixture",401)):
                try:opener.open(request,timeout=8)
                except HTTPError as exc:
                    if exc.code!=code:raise
                else:raise RuntimeError("read-only/private route failed to reject")
        finally:
            proc.terminate();proc.communicate(timeout=15)
        if hashes()!=before:raise RuntimeError("fictional source journals changed")
    print("Actual native Trader bundled-runtime ten-tab private read-only HTTP smoke passed.")

if __name__=="__main__":main()
