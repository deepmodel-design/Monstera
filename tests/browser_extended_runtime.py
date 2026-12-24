"""Optional Chromium check of an already completed isolated fixture league.
Set MONSTERA_TEST_CHROMIUM to installed executable; requires Playwright only
for development QA. The given state-dir must be a dashboard root containing
a league/ child created from the fictional runner, not real personal records.
"""
from pathlib import Path
from threading import Thread
from argparse import ArgumentParser
import os
from playwright.sync_api import sync_playwright,expect
from monstera.dashboard import DashboardServer,Workspace

def main():
    p=ArgumentParser();p.add_argument("--state-dir",required=True);p.add_argument("--sessions",type=int,default=60);p.add_argument("--output",required=True);a=p.parse_args()
    workspace=Workspace(a.state_dir);s=workspace.league().status()
    assert s["completed"]==a.sessions and s["actual_data"] is False and s["paper_requirement_met"] is False
    assert not workspace.actual.snapshot()["history"]
    server=DashboardServer(workspace,0);Thread(target=server.serve_forever,daemon=True).start()
    out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    try:
        with sync_playwright() as pw:
            executable=os.environ.get("MONSTERA_TEST_CHROMIUM")
            browser=pw.chromium.launch(**({"executable_path":executable} if executable else {}),headless=True,args=["--no-sandbox","--disable-gpu"])
            page=browser.new_page(viewport={"width":1440,"height":1000});errors=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.goto(server.launch_url);expect(page.locator("#profile-cards .card")).to_have_count(5)
            page.locator('[data-page="league"]').click()
            expect(page.locator("#league-cards .card")).to_have_count(5)
            expect(page.locator("#league-meta")).to_contain_text("Complete sessions  "+str(a.sessions))
            expect(page.locator("#league-chart svg polyline")).to_have_count(5)
            expect(page.locator("#league-table tr")).to_have_count(5)
            assert "NOT MET" in page.locator("#league-meta").inner_text()
            # Find a completed fictional exit and verify its actual audit row is visible.
            exit_cycle=None;profile=None
            for row in s["profiles"]:
                if row["profile"]=="vidura":continue
                recs,_=workspace.league()._profile_records(row["profile"])
                for rec in recs:
                    if any(x["kind"]=="paper_exit" for x in rec["result"]["events"]):
                        exit_cycle,profile=rec["cycle"],row["profile"];break
                if exit_cycle:break
            assert exit_cycle is not None,"at least one real fixture exit expected"
            page.locator("#league-profile").select_option(profile);page.locator("#league-cycle").fill(str(exit_cycle));page.locator("#league-audit").click()
            expect(page.locator("#league-audit-data")).to_contain_text("paper_exit",timeout=15000)
            page.evaluate("() => window.scrollTo(0,0)");page.wait_for_timeout(200)
            page.screenshot(path=str(out/"extended-league-desktop.png"),full_page=True)
            page.set_viewport_size({"width":390,"height":844});page.wait_for_timeout(300)
            assert page.evaluate("() => document.documentElement.scrollWidth<=document.documentElement.clientWidth")
            page.screenshot(path=str(out/"extended-league-mobile.png"),full_page=True)
            assert not errors,errors
            browser.close();print(f"PASS: {a.sessions} synthetic sessions, 5 profile cards/curves, exit audit cycle {exit_cycle}, mobile width and no page errors.")
    finally:server.shutdown();server.server_close()
if __name__=="__main__":main()
