"""Actual local Edge layout smoke test of the installed fictional governed viewer.

No extra packages, public listener, external website, credentials, screenshot
upload or user state. Intended for a clean Windows CI VM with Edge + EdgeDriver.
"""
import base64
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from urllib.error import URLError
from urllib.request import Request, build_opener, ProxyHandler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from monstera import governed_report as governed, governed_snapshot as snapshot


def launch(port, driver):
    log = subprocess.DEVNULL
    return subprocess.Popen([driver, f"--port={port}", "--allowed-ips=127.0.0.1"],
                            stdout=log, stderr=log)


def port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main():
    if sys.platform != "win32":
        raise RuntimeError("real Windows browser acceptance required")
    driver = shutil.which("msedgedriver.exe")
    if not driver:
        raise RuntimeError("preinstalled EdgeDriver is unavailable")
    token = secrets.token_urlsafe(40)
    opener = build_opener(ProxyHandler({}))
    with tempfile.TemporaryDirectory(prefix="monstera-fixture-windows-") as d:
        root = Path(d)
        state = root/"governed"
        variants = {"budget_variant":"profile-review-cap", "restart_variant":"restart-after-issue"}
        governed.run(state, **variants)
        hashes = snapshot.inventory(state)
        spec = importlib.util.spec_from_file_location("viewer_package", ROOT/"packaging/viewer_package.py")
        package = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(package)
        data = package.build(ROOT)
        artifact = root/"approved.pyz"
        artifact.write_bytes(data)
        installation = package.Installation(root/"program")
        approved = package.sha(data)
        installation.activate(artifact, approved)
        with snapshot.GovernedServer(state,token,0,**variants) as api:
            worker = threading.Thread(target=api.serve_forever,daemon=True)
            worker.start()
            viewer = subprocess.Popen([sys.executable,"-I","-S",str(installation.artifact(approved)),
                "--mode","governed","--origin","http://"+api.expected_host,"--port","0"],
                env={**os.environ,"MONSTERA_VIEW_TOKEN":token}, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,text=True)
            driver_port=port()
            edge=launch(driver_port,driver)
            session=None
            def call(method,route,body=None,timeout=20):
                payload=json.dumps(body).encode() if body is not None else None
                url=f"http://127.0.0.1:{driver_port}"+route
                with opener.open(Request(url,data=payload,method=method,
                    headers={"Content-Type":"application/json"}),timeout=timeout) as response:
                    parsed=json.load(response)
                result=parsed.get("value")
                if isinstance(result,dict) and "error" in result:
                    raise RuntimeError("EdgeDriver request failed")
                return result
            try:
                handoff=viewer.stdout.readline().strip()
                if not handoff.startswith("http://127.0.0.1:"):
                    raise RuntimeError("Viewer did not launch locally")
                end=time.monotonic()+15
                while True:
                    try:
                        status=call("GET","/status",timeout=1)
                        if status.get("ready"):break
                    except (URLError,OSError):pass
                    if time.monotonic()>end:raise RuntimeError("EdgeDriver unavailable")
                    time.sleep(.3)
                result=call("POST","/session",{"capabilities":{"alwaysMatch":{
                    "browserName":"MicrosoftEdge",
                    "ms:edgeOptions":{"args":["--headless=new","--disable-gpu","--no-first-run",
                        "--disable-background-networking","--disable-sync","--no-default-browser-check",
                        "--window-size=1280,960","--user-data-dir="+str(root/"edge-profile")]}}}},timeout=45)
                session=result["sessionId"]
                prefix="/session/"+session
                call("POST",prefix+"/url",{"url":handoff})
                for name,width,height in (("desktop",1280,960),("narrow",390,840)):
                    call("POST",prefix+"/window/rect",{"width":width,"height":height,"x":0,"y":0})
                    # Chromium may enforce a minimum outer window width.
                    # Set the actual emulated CSS viewport, not merely the outer
                    # window dimensions, and verify it below.
                    call("POST",prefix+"/ms/cdp/execute",{
                        "cmd":"Emulation.setDeviceMetricsOverride",
                        "params":{"width":width,"height":height,"deviceScaleFactor":1,
                                  "mobile":name=="narrow"}})
                    metrics=call("POST",prefix+"/execute/sync",{"script":"""
const body=document.body, root=document.documentElement;
return {title:document.title, viewport:window.innerWidth, content_width:root.clientWidth, page:root.scrollWidth,
        cards:document.querySelectorAll('section.card').length,
        hasCoverage:body.innerText.includes('7/8'),
        hasVeto:body.innerText.includes('NOT_READY') && body.innerText.includes('Coverage incomplete'),
        hasNoBill:body.innerText.includes('Unknown'),
        visible:body.getBoundingClientRect().height>200,
        textLeak:body.innerText.includes('MONSTERA_VIEW_TOKEN')};
""","args":[]})
                    # Log narrowly allowlisted renderer measurements even
                    # on a failing check, never the page URL or session token.
                    print(json.dumps({"viewport_case":name,**metrics},sort_keys=True),flush=True)
                    if (not metrics["hasCoverage"] or not metrics["hasVeto"] or not metrics["hasNoBill"]
                        or not metrics["visible"] or metrics["textLeak"] or metrics["cards"]!=4
                        or abs(metrics["viewport"]-width)>2 or metrics["page"]>metrics["content_width"]+2):
                        raise RuntimeError(f"Layout or verified fixture content failed: {name}")
                    # Screenshot is actual browser output, not a synthetic image.
                    # No PNG upload or artifact storage; log hash/length only.
                    png=base64.b64decode(call("GET",prefix+"/screenshot"),validate=True)
                    if not png.startswith(b"\x89PNG\r\n\x1a\n") or len(png)<5000:
                        raise RuntimeError("Missing rendered browser screenshot")
                    print(json.dumps({"viewport_case":name,**metrics,"png_bytes":len(png),
                                     "png_sha256":hashlib.sha256(png).hexdigest()},sort_keys=True),flush=True)
            finally:
                if session:
                    try:call("DELETE","/session/"+session)
                    except Exception:pass
                edge.terminate();edge.wait(timeout=15)
                viewer.terminate();viewer.communicate(timeout=15)
                api.shutdown();worker.join(timeout=10)
        if snapshot.inventory(state)!=hashes:
            raise RuntimeError("Fixture source changed")
        print("Actual Windows Edge governed viewer smoke test passed; fictional and read-only.",flush=True)


if __name__=="__main__":main()
