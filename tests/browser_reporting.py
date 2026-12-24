"""Actual fictional funnel and MIS browser acceptance, no live market inputs."""
from tempfile import TemporaryDirectory
from threading import Thread
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from monstera.dashboard import DashboardServer,Workspace
import os

def main():
    with TemporaryDirectory() as d:
        server=DashboardServer(Workspace(d),0);Thread(target=server.serve_forever,daemon=True).start()
        try:
            with sync_playwright() as p:
                binary=os.environ.get("MONSTERA_TEST_CHROMIUM")
                b=p.chromium.launch(**({"executable_path":binary} if binary else {}),headless=True,args=["--no-sandbox","--disable-gpu"])
                page=b.new_page(viewport={"width":1440,"height":1000},accept_downloads=True);errors=[]
                page.on("pageerror",lambda e:errors.append(str(e)))
                page.goto(server.launch_url);page.wait_for_selector("#profile-cards .card:nth-child(5)")
                page.locator('[data-page="funnel"]').click()
                expect(page.locator("#funnel-bars")).to_contain_text("No recorded fixture cycle")
                page.locator('[data-page="league"]').click()
                page.locator("#league-tick").click()
                expect(page.locator("#league-meta")).to_contain_text("Complete sessions  1",timeout=30000)
                page.locator("#league-tick").click()
                expect(page.locator("#league-meta")).to_contain_text("Complete sessions  2",timeout=30000)
                page.locator('[data-page="funnel"]').click()
                page.locator("#funnel-mode").select_option("latest")
                expect(page.locator("#funnel-status")).to_have_text("COMMITTED",timeout=10000)
                expect(page.locator("#funnel-bars")).to_contain_text("4 stocks / 4 candidates")
                assert page.locator("#funnel-table tr").count()==11
                page.locator("#funnel-candidates details").first.locator("summary").click()
                expect(page.locator("#funnel-candidates details").first).to_contain_text("evidence")
                if os.environ.get("MONSTERA_FUNNEL_SHOT"):
                    page.evaluate("window.scrollTo(0,0)");page.screenshot(path=os.environ["MONSTERA_FUNNEL_SHOT"],full_page=True)
                page.locator('[data-page="mis"]').click()
                expect(page.locator("#mis-status")).to_have_text("RECONCILED",timeout=15000)
                assert page.locator("#mis-daily tr").count()==2
                expect(page.locator("#mis-trades")).to_contain_text("ENTRY")
                expect(page.locator("#mis-breakdown")).to_contain_text("ridge_v1")
                if os.environ.get("MONSTERA_MIS_SHOT"):
                    page.evaluate("window.scrollTo(0,0)");page.screenshot(path=os.environ["MONSTERA_MIS_SHOT"],full_page=True)
                with page.expect_download(timeout=10000) as di:page.locator("#mis-export").click()
                text=Path(di.value.path()).read_text();assert "FICTIONAL_NOT_READY" in text and "portfolio_nav_change" in text
                page.locator("#mis-profile").select_option("vidura")
                expect(page.locator("#mis-trades")).to_contain_text("No selected virtual fills",timeout=10000)
                page.locator("#mis-profile").select_option("bheema")
                expect(page.locator("#mis-trades")).to_contain_text("ENTRY",timeout=10000)
                page.set_viewport_size({"width":390,"height":844});page.wait_for_timeout(300)
                assert page.evaluate("() => document.documentElement.scrollWidth<=document.documentElement.clientWidth")
                page.locator('[data-page="funnel"]').click();page.wait_for_timeout(400)
                assert page.evaluate("() => document.documentElement.scrollWidth<=document.documentElement.clientWidth")
                assert not errors,errors
                b.close()
                print("PASS: actual committed funnel, recorded event drilldown, MIS reconciliation, blotter, passive benchmark, CSV download, mobile layout; no page errors.")
        finally:server.shutdown();server.server_close()
if __name__=="__main__":main()
