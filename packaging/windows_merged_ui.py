"""Browser acceptance of the two installed fictional applications on actual Windows.
No external data, orders, production state, or artifact uploads. Test-only.
"""
import hashlib, os, secrets, subprocess, sys, tempfile, time, threading
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'packaging'))
import viewer_package as lab_package, trader_package as trader_package
from monstera import governed_report as governed, governed_snapshot as snapshot
from monstera.reconciliation import integrated_fixture
from monstera.strategy_catalog import run_fixture
from monstera.trader_viewer import TABS

def state_hash(root): return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*.sqlite3')}
def install(pkg, p, name):
    data=pkg.build(ROOT); art=p/(name+'.pyz');art.write_bytes(data);i=(pkg.Installation if name=='lab' else pkg.TraderInstallation)(p/(name+'-install')); d=pkg.sha(data);i.activate(art,d);return i,i.artifact(d)
def launch(artifact,args,env=None):
    proc=subprocess.Popen([sys.executable,'-I','-S',str(artifact),*map(str,args)],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,env=env);url=proc.stdout.readline().strip();assert url.startswith('http://127.0.0.1:');return proc,url
def end(proc):
    if proc.poll() is None:proc.terminate();proc.wait(timeout=10)
    proc.stdout.close()
def fit(page):
    assert page.evaluate('document.documentElement.scrollWidth<=document.documentElement.clientWidth'), 'page-wide horizontal overflow'

def main():
    assert sys.platform=='win32'; edge=os.environ['MONSTERA_TEST_CHROMIUM']; token=secrets.token_urlsafe(40);out=Path(os.environ['MONSTERA_QA_OUTPUT']);out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='monstera-e2e-') as d:
        root=Path(d);trader=root/'trader';integrated_fixture(trader);run_fixture(trader/'catalog');trader_before=state_hash(trader)
        _,tr=install(trader_package,root,'trader');_,la=install(lab_package,root,'lab')
        tp,tu=launch(tr,['--state-dir',trader,'--port',0]); variants={'budget_variant':'profile-review-cap','restart_variant':'restart-after-issue'}
        state=root/'governed';governed.run(state,**variants);lab_before=state_hash(state)
        try:
            with snapshot.GovernedServer(state,token,0,**variants) as api:
                t=threading.Thread(target=api.serve_forever,daemon=True);t.start();lp,lu=launch(la,['--mode','governed','--origin','http://'+api.expected_host,'--port',0],{**os.environ,'MONSTERA_VIEW_TOKEN':token})
                try:
                    with sync_playwright() as pw:
                        browser=pw.chromium.launch(executable_path=edge,headless=True,args=['--disable-gpu','--disable-background-networking','--no-first-run','--no-default-browser-check']);
                        errors=[]; page=browser.new_page(viewport={'width':1280,'height':960});page.on('pageerror',lambda error:errors.append(str(error)));page.goto(tu);expect(page.locator('body')).to_contain_text('APPROVED ONLY');expect(page.locator('body')).not_to_contain_text('FIXTURE_X');page.get_by_role('link',name='Open fictional workspace').click()
                        markers={'overview':'999.80','portfolio':'FIXTURE_X','strategies':'Recorded validation decisions','risk':'Independent crisis protection','allocation':'Recorded scaling plans','actions':'Historical model actions','reconcile':'Immutable review and correction history','history':'Confirmed fictional fill evidence','mis':'Version / horizon attribution','health':'Encrypted backup status'}
                        for width,height in [(1280,960),(390,844)]:
                            page.set_viewport_size({'width':width,'height':height});
                            for tab,label in TABS:
                                page.locator('nav').get_by_role('link',name=label,exact=True).click();expect(page.locator('nav [aria-current=page]')).to_have_text(label);expect(page.locator('body')).to_contain_text(markers[tab]);expect(page.locator('body')).to_contain_text('FICTIONAL FIXTURE');fit(page)
                                shot=page.screenshot(path=str(out/f'trader-{tab}-{width}.png'),full_page=False);print(f'PASS Trader visible tab {tab}, width={width}, bytes={len(shot)}, screenshot_sha256={hashlib.sha256(shot).hexdigest()}',flush=True)
                        page.locator('nav').get_by_role('link',name='Model actions',exact=True).click();f=page.locator('form.filters');f.locator('[name=symbol]').fill('FIXTURE_X');f.locator('[name=horizon]').select_option('swing');f.locator('[name=status]').select_option('filled');f.locator('button').click();expect(page.locator('body')).to_contain_text('FIXTURE_X');expect(page.locator('body')).not_to_contain_text('FIXTURE_Y');fit(page)
                        page.locator('nav').get_by_role('link',name='Fill history',exact=True).click();f=page.locator('form.filters');f.locator('[name=symbol]').fill('FIXTURE_Y');f.locator('[name=from_tick]').fill('103');f.locator('[name=to_tick]').fill('103');f.locator('button').click();expect(page.locator('body')).to_contain_text('FIXTURE_Y');expect(page.locator('body')).not_to_contain_text('FIXTURE_X');fit(page)
                        page.get_by_role('link',name='Return to approved-only view').click();expect(page.locator('body')).to_contain_text('No approved portfolio');expect(page.locator('body')).not_to_contain_text('FIXTURE_X');print('PASS Trader actual filter and approved-only navigation',flush=True)
                        lab=browser.new_page(viewport={'width':1280,'height':960});lab.on('pageerror',lambda error:errors.append(str(error)));lab.goto(lu);expect(lab.locator('body')).to_contain_text('Governed research control room');expect(lab.locator('body')).to_contain_text('7/8');expect(lab.locator('body')).to_contain_text('Coverage incomplete');expect(lab.locator('body')).to_contain_text('NOT_READY');assert token not in lab.content()
                        for width,height in [(1280,960),(390,844)]:
                            lab.set_viewport_size({'width':width,'height':height});fit(lab);shot=lab.screenshot(path=str(out/f'lab-governed-{width}.png'));print(f'PASS Lab governed view, width={width}, screenshot_sha256={hashlib.sha256(shot).hexdigest()}',flush=True)
                        assert not errors,errors;browser.close()
                finally:end(lp);api.shutdown();t.join(10)
        finally:end(tp)
        assert state_hash(trader)==trader_before and state_hash(state)==lab_before;print('PASS installed Lab and Trader, all ten tabs twice, live UI filters, approved-only return, governed safety gates and unchanged fixture source',flush=True)
if __name__=='__main__':main()
