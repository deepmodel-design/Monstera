"""Opt-in real Chromium smoke of forecast CLI / private authenticated viewer."""
import os,secrets,subprocess,sys,tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright

def main():
    env={**os.environ,"MONSTERA_VIEW_TOKEN":secrets.token_urlsafe(48)}
    token=env["MONSTERA_VIEW_TOKEN"];cmd=[sys.executable,"-m","monstera.cli"]
    with tempfile.TemporaryDirectory() as root:
        def phase(name):
            r=subprocess.run(cmd+["forecast-worker","--state-dir",root,"--phase",name],env=env,capture_output=True,text=True,check=True,timeout=60)
            assert token not in r.stdout
        phase("freeze")
        api=subprocess.Popen(cmd+["forecast-snapshot","--state-dir",root,"--port","0"],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        viewer=None
        try:
            info=api.stdout.readline()
            assert "read-only, loopback" in info and token not in info
            origin=info.split(" on ",1)[1].split(" ",1)[0]
            viewer=subprocess.Popen(cmd+["forecast-viewer","--origin",origin,"--port","0"],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            url=viewer.stdout.readline().strip();assert "/?key=" in url and token not in url
            with sync_playwright() as p:
                binary=os.environ.get("MONSTERA_TEST_CHROMIUM")
                browser=p.chromium.launch(**({"executable_path":binary} if binary else {}),args=["--no-sandbox","--disable-gpu"])
                page=browser.new_page(viewport={"width":1280,"height":900})
                page.goto(url,timeout=15000)
                body=page.locator("body").inner_text()
                assert "FICTIONAL FORECAST" in body and "NOT READY" in body and "Matched: 0" in body
                assert "Virtual NAV" not in body and token not in page.content()
                phase("mature");page.reload(timeout=15000)
                body=page.locator("body").inner_text()
                assert "Matched: 1" in body and "Vidura is a fictional passive reference" in body and "0.002" in body
                page.screenshot(path="docs/screenshots/forecast-viewer.png",full_page=False)
                page.set_viewport_size({"width":390,"height":844})
                assert page.locator("h1").is_visible()
                assert page.evaluate("() => document.documentElement.scrollWidth<=document.documentElement.clientWidth")
                api.terminate();api.wait(timeout=5)
                page.reload(timeout=15000)
                assert "Offline / unavailable" in page.locator("body").inner_text()
                assert "Matched: 1" not in page.locator("body").inner_text()
                browser.close()
            print("Forecast CLI freeze→mature; private desktop/mobile Chromium; offline fail-closed: PASS")
        finally:
            for proc in (viewer,api):
                if proc is not None and proc.poll() is None:
                    proc.terminate();proc.wait(timeout=5)
if __name__=="__main__":main()
