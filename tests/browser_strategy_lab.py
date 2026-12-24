"""Browser acceptance for actual local strategy-lab view (fictional data only)."""
from tempfile import TemporaryDirectory
from threading import Thread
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
                page=b.new_page(viewport={"width":1440,"height":1000});errors=[]
                page.on("pageerror",lambda e:errors.append(str(e)))
                page.goto(server.launch_url);page.wait_for_selector("#profile-cards .card:nth-child(5)")
                page.locator('[data-page="lab"]').click()
                expect(page.locator("#lab-results")).to_contain_text("No completed strategy trial")
                page.locator("#lab-run").click()
                expect(page.locator("#lab-job-status")).to_have_text("COMPLETE",timeout=30000)
                expect(page.locator("#lab-results")).to_contain_text("Profile-local regime blend")
                expect(page.locator("#lab-graveyard")).to_contain_text("REJECTED")
                expect(page.locator("#lab-meta")).to_contain_text("Operational promotion  BLOCKED")
                page.locator("#lab-results details").first.locator("summary").click()
                expect(page.locator("#lab-results")).to_contain_text("Base weights")
                expect(page.locator("#lab-results")).to_contain_text("stressed")
                if os.environ.get("MONSTERA_LAB_SHOT"):page.screenshot(path=os.environ["MONSTERA_LAB_SHOT"],full_page=True)
                page.locator("#lab-profile").select_option("arjuna")
                expect(page.locator("#lab-results")).to_contain_text("No completed strategy trial",timeout=10000)
                page.locator("#lab-profile").select_option("bheema")
                expect(page.locator("#lab-results")).to_contain_text("Profile-local regime blend",timeout=10000)
                page.set_viewport_size({"width":390,"height":844});page.wait_for_timeout(300)
                assert page.evaluate("() => document.documentElement.scrollWidth<=document.documentElement.clientWidth")
                assert not errors,errors
                b.close()
                print("PASS: actual strategy generation, readable cards, graveyard, profile isolation, mobile layout; no page errors.")
        finally:server.shutdown();server.server_close()
if __name__=="__main__":main()
