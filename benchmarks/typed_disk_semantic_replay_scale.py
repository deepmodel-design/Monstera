"""Actual typed risk fixture events and isolated cold disk/reference replay RSS."""
import json,sys,tempfile,time,subprocess,resource
from pathlib import Path
from decimal import Decimal as D
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tests'))
from test_typed_risk_multiposition import multi_cycle
from monstera.trader_risk import ProfileRegistry,proposal,fixture_answers
from monstera.typed_fixture_journal import NAME,TypedFixtureJournal
from monstera.typed_fixture_receipt_store import RECEIPT_NAME, TypedReceiptStore
from monstera.typed_risk_fixture_ledger import TypedRiskFixtureLedger
from monstera.typed_disk_semantic_replay import verify_disk_replay,semantic_summary

def cold(p,mode):
    p=Path(p);r=json.loads((p/'independent.json').read_text());t=time.monotonic();cpu=time.process_time()
    if mode=='disk':
        with TypedReceiptStore(p/NAME,p/'authority'/RECEIPT_NAME) as st:
            result=verify_disk_replay(st,expected_receipt=r)
    else:
        with TypedFixtureJournal(p/NAME,receipt=r) as j:
            result={'receipt':j.receipt(),**semantic_summary(j._state)}
    # Linux process-local VmHWM avoids inherited pre-exec rusage ambiguity.
    status=Path('/proc/self/status')
    hwm=int(next(x.split()[1] for x in status.read_text().splitlines() if x.startswith('VmHWM:'))) if status.is_file() else None
    return {'semantic_sha256':result['semantic_sha256'],'snapshot':result['snapshot'],'receipt':result['receipt'],
            **({'scratch':result['scratch']} if 'scratch' in result else {}),
            'counts':result['counts'],'cold_seconds':round(time.monotonic()-t,3),'cpu_seconds':round(time.process_time()-cpu,3),'process_vmhwm_kib':hwm,'peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}

def bench(p,n):
    p=Path(p);a=p/'authority';a.mkdir();reg=ProfileRegistry(p/'profiles')
    key=reg.submit(proposal(fixture_answers(),'very_high'));reg.select_fixture(key,1,'FIXTURE_SELECTION')
    expected=D(100000);t=time.monotonic()
    with TypedReceiptStore(p/NAME,a/RECEIPT_NAME,create=True) as st:
        l=TypedRiskFixtureLedger(st,expected_receipt=st.receipt());l.init(expected)
        for i in range(n):
            for f in multi_cycle(l,reg,key,i):
                expected+=(f.quantity*f.price if f.direction=='reduce' else -f.quantity*f.price)-f.fees
            assert l.snapshot()['nav']==expected
            if i%500==499:print('PROGRESS',i+1,flush=True)
        r=l.receipt()
    (p/'independent.json').write_text(json.dumps(r))
    warm=time.monotonic()-t
    results={}
    for mode in ('reference','disk'):
        result=json.loads(subprocess.check_output([sys.executable,__file__,'cold',str(p),mode]))
        results[mode]=result
    disk,ref=results['disk'],results['reference']
    for k in ('semantic_sha256','snapshot','receipt','counts'):assert disk[k]==ref[k]
    assert D(disk['snapshot']['nav'])==expected and disk['counts']['applied']==n*5
    return {'cycles':n,'confirmed_fills':n*5,'actual_event_records':r['count'],'journal_bytes':(p/NAME).stat().st_size,
            'warm_generation_seconds':round(warm,3),'independently_recomputed_nav':str(expected),'exact_semantic_parity':True,
            'reference':ref,'disk':disk,'limitations':'ordinary non-integrated fictional semantic replay; active cap 1000; no installed or production path; no checkpoint trust shortcut'}

if __name__=='__main__':
    if sys.argv[1]=='cold':print(json.dumps(cold(sys.argv[2],sys.argv[3])))
    else:
        out=Path(sys.argv[2])
        with tempfile.TemporaryDirectory(dir=out.parent,prefix='disk-qa-') as p:r=bench(p,int(sys.argv[1]))
        out.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r),flush=True)
