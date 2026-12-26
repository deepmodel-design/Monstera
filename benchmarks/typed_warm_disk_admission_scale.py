"""Review-only actual warm fictional admission benchmark; no external data."""
import hashlib,json,resource,subprocess,sys,tempfile,time,sqlite3
from decimal import Decimal as D
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tests'))
from test_typed_risk_multiposition import multi_cycle
from test_typed_warm_disk_admission import batched_cycle
from monstera.contracts import canonical
from monstera.trader_risk import ProfileRegistry,proposal,fixture_answers
from monstera.typed_fixture_journal import NAME
from monstera.typed_fixture_receipt_store import TypedReceiptStore,RECEIPT_NAME
from monstera.typed_risk_fixture_ledger import TypedRiskFixtureLedger
from monstera.typed_disk_semantic_replay import DiskState,verify_disk_replay

def hwm():
    p=Path('/proc/self/status')
    return int(next(x.split()[1] for x in p.read_text().splitlines() if x.startswith('VmHWM:'))) if p.is_file() else None

def generate(root,n,mode):
    p=Path(root);a=p/'authority';a.mkdir()
    reg=ProfileRegistry(p/'profiles');key=reg.submit(proposal(fixture_answers(),'very_high'));reg.select_fixture(key,1,'FIXTURE_SELECTION')
    expected=D(100000);start=time.monotonic();cpu=time.process_time()
    with TypedReceiptStore(p/NAME,a/RECEIPT_NAME,create=True,disk_state=(mode=='disk_batch')) as st:
        l=TypedRiskFixtureLedger(st,expected_receipt=st.receipt());l.init(expected)
        warm=st._journal._state
        assert isinstance(warm,DiskState)==(mode=='disk_batch')
        for i in range(n):
            cycle=batched_cycle if mode.endswith('_batch') else multi_cycle
            for f in cycle(l,reg,key,i):
                expected+=(f.quantity*f.price if f.direction=='reduce' else -f.quantity*f.price)-f.fees
            assert l.snapshot()['nav']==expected and st._journal._state is warm
            if i%500==499:print(mode,'PROGRESS',i+1,file=sys.stderr,flush=True)
        actual=l.receipt();warm_seconds=time.monotonic()-start;warm_cpu=time.process_time()-cpu
        assert actual['count']==1+8*n
        warm_hwm=hwm()
        summary=l.semantic_summary()
        assert summary['counts']['applied']==5*n and D(summary['snapshot']['nav'])==expected
        scratch=None
        if mode=='disk_batch':
            scratch={'allocated_page_bytes':warm.db.execute("PRAGMA page_count").fetchone()[0]*warm.db.execute("PRAGMA page_size").fetchone()[0],
                     'cache_size_kib':-warm.db.execute("PRAGMA cache_size").fetchone()[0]}
        h=hashlib.sha256()
        with sqlite3.connect(p/NAME) as db:
            for kind,body in db.execute("SELECT kind,body FROM events ORDER BY seq"):
                h.update(canonical([kind,body]).encode());h.update(b'\n')
        out={'mode':mode,'cycles':n,'confirmed_fills':5*n,'actual_event_records':actual['count'],
             'authority_append_operations':1+n*(3 if mode.endswith('_batch') else 8),
             'authority_write_commits':2*(1+n*(3 if mode.endswith('_batch') else 8)),
             'receipt':actual,'journal_bytes':(p/NAME).stat().st_size,'event_bodies_sha256':h.hexdigest(),
             'semantic_sha256':summary['semantic_sha256'],'counts':summary['counts'],'snapshot':summary['snapshot'],
             'independent_nav':str(expected),'warm_seconds':round(warm_seconds,3),'warm_cpu_seconds':round(warm_cpu,3),
             'warm_process_vmhwm_kib':warm_hwm,'including_semantic_summary_vmhwm_kib':hwm(),
             'rusage_maxrss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
             'scratch':scratch,'same_warm_state_throughout':True}
    (p/'independent.json').write_text(json.dumps(actual))
    return out

def cold(root):
    p=Path(root);r=json.loads((p/'independent.json').read_text());start=time.monotonic()
    with TypedReceiptStore(p/NAME,p/'authority'/RECEIPT_NAME) as st:got=verify_disk_replay(st,expected_receipt=r)
    return {'receipt':got['receipt'],'semantic_sha256':got['semantic_sha256'],'snapshot':got['snapshot'],
            'seconds':round(time.monotonic()-start,3),'process_vmhwm_kib':hwm()}

def benchmark(root,n):
    p=Path(root);results={}
    for mode in ('reference_unbatched','reference_batch','disk_batch'):
        q=p/mode;q.mkdir()
        results[mode]=json.loads(subprocess.check_output([sys.executable,__file__,'generate',str(q),str(n),mode]))
        (p/(mode+'.json')).write_text(json.dumps(results[mode],indent=2))
    ref=results['reference_unbatched'];disk=results['disk_batch']
    for v in results.values():
        for k in ('semantic_sha256','event_bodies_sha256','snapshot','counts','actual_event_records','independent_nav'):
            assert v[k]==ref[k],(v['mode'],k)
    verified=json.loads(subprocess.check_output([sys.executable,__file__,'cold',str(p/'disk_batch')]))
    for k in ('receipt','semantic_sha256','snapshot'):assert verified[k]==disk[k]
    return {'exact_event_body_and_semantic_parity':True,'exact_cold_receipt_parity':True,'results':results,
            'disk_cold':verified,'limitations':'ordinary non-integrated fictional risk admission; bounded active state, no persistent checkpoint trust or installed product'}
if __name__=='__main__':
    if sys.argv[1]=='generate':print(json.dumps(generate(sys.argv[2],int(sys.argv[3]),sys.argv[4])))
    elif sys.argv[1]=='cold':print(json.dumps(cold(sys.argv[2])))
    else:
        output=Path(sys.argv[2])
        with tempfile.TemporaryDirectory(dir=output.parent,prefix='warm-disk-qa-') as root:r=benchmark(root,int(sys.argv[1]))
        output.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r),flush=True)
