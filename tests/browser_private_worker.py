"""Opt-in CLI/browser smoke for the fictional loopback worker/viewer."""
import os
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright

def main():
    env={**os.environ, "MONSTERA_VIEW_TOKEN":secrets.token_urlsafe(48)}
    token=env["MONSTERA_VIEW_TOKEN"]
    api_port=viewer_port=0
    with tempfile.TemporaryDirectory() as root:
        cmd=[sys.executable,"-m","monstera.cli"]
        for kind in ("paper","research"):
            r=subprocess.run(cmd+["private-worker","--state-dir",root,"--kind",kind,"--cycles","1"],env=env,capture_output=True,text=True,check=True,timeout=90)
            assert '"status":"complete"' in r.stdout and token not in r.stdout
        api=subprocess.Popen(cmd+["private-snapshot","--state-dir",root,"--port",str(api_port)],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        viewer=None
        try:
            info=api.stdout.readline()
            assert "read-only, loopback" in info and token not in info, (api.poll(),info)
            origin=info.split(" on ",1)[1].split(" ",1)[0]
            viewer=subprocess.Popen(cmd+["private-viewer","--origin",origin,"--port",str(viewer_port)],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            url=viewer.stdout.readline().strip()
            assert url.startswith("http://127.0.0.1:") and "/?key=" in url and token not in url
            viewer_origin=url.split("/?key=",1)[0]
            with sync_playwright() as p:
                binary=os.environ.get("MONSTERA_TEST_CHROMIUM")
                browser=p.chromium.launch(**({"executable_path":binary} if binary else {}),args=["--no-sandbox","--disable-gpu"])
                page=browser.new_page(viewport={"width":1280,"height":900})
                page.goto(url,timeout=15000)
                assert page.url==viewer_origin+"/"
                body=page.locator("body").inner_text()
                assert "FICTIONAL FIXTURE" in body and "NOT READY" in body
                assert "Committed fictional sessions: 1" in body
                assert "Independent research batches" in body and "committed workflow #1" in body
                assert token not in page.content()
                page.screenshot(path=str(Path("docs/screenshots/private-viewer.png")),full_page=False)
                page.set_viewport_size({"width":390,"height":844})
                assert page.locator("h1").is_visible()
                assert page.evaluate("() => document.documentElement.scrollWidth<=document.documentElement.clientWidth")
                api.terminate();api.wait(timeout=5)
                page.reload(timeout=15000)
                assert "Offline / unavailable" in page.locator("body").inner_text()
                assert "committed workflow #1" not in page.locator("body").inner_text()
                browser.close()
            print("CLI: paper + research; authenticated Chromium viewer; desktop/mobile; offline fail-closed: PASS")
        finally:
            for proc in (viewer,api):
                if proc is not None and proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=5)

if __name__=="__main__":main()
