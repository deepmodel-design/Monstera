"""Optional UI QA: pip install playwright; install Chromium or set MONSTERA_TEST_CHROMIUM.
Only fictional records and an ephemeral loopback server. Not a runtime dependency.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import os,sys
from playwright.sync_api import sync_playwright,expect
from monstera.dashboard import DashboardServer,Workspace

def main():
    output=Path(os.environ.get("MONSTERA_QA_OUTPUT","/tmp/monstera-ui-qa"));output.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory() as d:
        server=DashboardServer(Workspace(d),0);Thread(target=server.serve_forever,daemon=True).start()
        try:
            with sync_playwright() as p:
                executable=os.environ.get("MONSTERA_TEST_CHROMIUM")
                browser=p.chromium.launch(**({"executable_path":executable} if executable else {}),headless=True,args=["--no-sandbox","--disable-gpu"])
                page=browser.new_page(viewport={"width":1440,"height":1000});errors=[]
                page.on("pageerror",lambda error:errors.append(str(error)))
                page.goto(server.launch_url);page.wait_for_selector("#profile-cards .card:nth-child(5)",timeout=15000)
                assert page.locator("#chart svg polyline").count()==5
                assert page.locator("#error").is_hidden()
                page.screenshot(path=str(output/"arena-desktop.png"),full_page=True)
                page.locator('[data-page="workflow"]').click();page.locator("#run").click()
                expect(page.locator("#run-status")).to_have_text("COMPLETE",timeout=30000)
                expect(page.locator("#event-count")).to_have_text("17 events",timeout=15000)
                assert page.locator("#graph .node.complete").count()==9
                page.screenshot(path=str(output/"workflow-desktop.png"),full_page=True)
                page.locator('[data-page="ideas"]').click();page.wait_for_selector("#idea-list .panel",timeout=10000)
                assert "EXPIRED" in page.locator("#idea-list").inner_text()
                page.locator('[data-page="portfolio"]').click();f=page.locator("#fill-form")
                for name,value in {"reference":"qa-test-1","isin":"INE000A01001","symbol":"FICTIONAL","at":"2020-01-06T10:00","qty":"10","price":"100","fees":"2"}.items():
                    f.locator('[name='+name+']').fill(value)
                f.locator("[name=confirmed]").check();page.once("dialog",lambda dialog:dialog.accept());f.locator("button").click()
                expect(page.locator("#holdings")).to_contain_text("FICTIONAL",timeout=10000)
                page.locator('[data-page="validation"]').click();page.locator("#pause").click()
                expect(page.locator("#pause")).to_have_text("Resume demo")
                page.locator('[data-page="workflow"]').click();assert page.locator("#run").is_disabled()
                page.locator('[data-page="league"]').click()
                expect(page.locator("#league-cards .card")).to_have_count(5)
                expect(page.locator("#league-meta")).to_contain_text("Virtual starting capital")
                expect(page.locator("#league-table").locator("tr").last).to_contain_text("Benchmark")
                assert page.locator("#league-table").locator("tr").first.locator("td").count()==11
                page.locator("#league-tick").click()
                expect(page.locator("#league-meta")).to_contain_text("Complete sessions  1",timeout=30000)
                page.locator("#league-tick").click()
                expect(page.locator("#league-meta")).to_contain_text("Complete sessions  2",timeout=30000)
                expect(page.locator("#league-positions")).to_contain_text("FIXTURE_",timeout=10000)
                page.locator("#league-cycle").fill("2");page.locator("#league-audit").click()
                expect(page.locator("#league-audit-data")).to_contain_text("Cycle 2",timeout=10000)
                page.evaluate("() => window.scrollTo(0,0)");page.wait_for_timeout(200);page.screenshot(path=str(output/"league-desktop.png"),full_page=True)
                page.set_viewport_size({"width":390,"height":844});page.locator('[data-page="arena"]').click();page.wait_for_timeout(300)
                assert page.evaluate("() => document.documentElement.scrollWidth<=document.documentElement.clientWidth")
                page.screenshot(path=str(output/"arena-mobile.png"),full_page=True)
                assert not errors,errors
                browser.close()
                print("PASS: 5 cards/curves, 17 genuine streamed events, 9 completed nodes, expired idea, manual fill, persistent pause, integrated paper league cycle/audit, mobile width; no page errors.")
        finally:server.shutdown();server.server_close()
if __name__=="__main__":main()
