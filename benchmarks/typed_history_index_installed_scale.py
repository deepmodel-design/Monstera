"""Actual packaged authenticated indexed fixture route; all/filter readback, no real data."""
import hashlib,html,json,re,resource,subprocess,sys,tempfile,time
from pathlib import Path
from decimal import Decimal as D
from urllib.request import build_opener,ProxyHandler,HTTPCookieProcessor
from http.cookiejar import CookieJar
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tests'),str(ROOT/'packaging')]
from test_typed_risk_multiposition import multi_cycle
from monstera.trader_risk import ProfileRegistry,proposal,fixture_answers
from monstera.typed_fixture_journal import NAME
from monstera.typed_fixture_receipt_store import TypedReceiptStore,RECEIPT_NAME
from monstera.typed_risk_fixture_ledger import TypedRiskFixtureLedger
import trader_package as pkg

def run(p,n):
    a=p/'authority';a.mkdir();jp=p/NAME;ap=a/RECEIPT_NAME;rp=p/'caller-receipt.json'
    reg=ProfileRegistry(p/'profiles');key=reg.submit(proposal(fixture_answers(),'very_high'));reg.select_fixture(key,1,'FIXTURE_SELECTION')
    truth=[];start=time.monotonic()
    with TypedReceiptStore(jp,ap,create=True) as st:
        l=TypedRiskFixtureLedger(st,expected_receipt=st.receipt());l.init(D(100000))
        for i in range(n):
            truth.extend(multi_cycle(l,reg,key,i))
            if i%100==99:print('generated',i+1,flush=True)
        receipt=l.receipt()
    generated=time.monotonic()-start;rp.write_text(json.dumps(receipt))
    hashes=lambda:{str(q.relative_to(p)):hashlib.sha256(q.read_bytes()).hexdigest() for q in (jp,ap,rp)}
    before=hashes();truth=sorted(truth,key=lambda f:(f.executed_at,f.ref))
    data=pkg.build(ROOT);sha=pkg.sha(data);artifact=p/'candidate.pyz';artifact.write_bytes(data)
    install=pkg.TraderInstallation(p/'program');install.activate(artifact,sha)
    proc=subprocess.Popen([sys.executable,'-I','-S',str(install.artifact(sha)),
        '--state-dir',str(p/'nonexistent-legacy'),'--typed-journal',str(jp),'--typed-authority',str(ap),'--typed-receipt',str(rp),'--port','0'],
        stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    results={}
    try:
        u=proc.stdout.readline().strip();assert u.startswith('http://127.0.0.1:'),u
        op=build_opener(ProxyHandler({}),HTTPCookieProcessor(CookieJar()))
        with op.open(u,timeout=30) as r:base=r.url.rstrip('/');assert 'Open pinned typed fictional history' in r.read().decode()
        for label,symbol in (('all',None),('filtered_X','FIXTURE_X')):
            expected=[f.ref for f in truth if symbol is None or f.symbol==symbol]
            path=base+'/fixture-typed-history?limit=100'+('&symbol='+symbol if symbol else '')
            times=[];seen=[];start=time.monotonic()
            while path:
                t=time.monotonic()
                with op.open(path,timeout=60) as r:
                    body=r.read().decode()
                times.append(time.monotonic()-t)
                assert f'Matching confirmed fills: {len(expected)}' in body,body[:300]
                rows=re.findall(r'<td>(FIXTURE_(?:BUY|CLOSE|REST)_\d+(?:_\d+)?)</td><td>FIXTURE_ACTION_',body)
                assert 0<len(rows)<=100;seen.extend(rows)
                m=re.search(r'href="([^"]+)">Next page</a>',body)
                path=base+html.unescape(m.group(1)) if m else None
                if len(times)%10==0:print(label,'pages',len(times),flush=True)
                assert len(times)<len(expected)//100+2
            assert seen==expected and len(set(seen))==len(expected)
            results[label]={'rows':len(seen),'pages':len(times),'elapsed_seconds':round(time.monotonic()-start,4),
                            'first_seconds':round(times[0],4),'warm_max_seconds':round(max(times[1:],default=0),4),
                            'warm_median_seconds':round(sorted(times[1:])[len(times[1:])//2],4) if len(times)>1 else None,
                            'exact_independent_refs_no_duplicates':True}
    finally:proc.terminate();proc.communicate(timeout=10)
    assert before==hashes() and not (p/'nonexistent-legacy').exists()
    return {'cycles':n,'confirmed_fills':len(truth),'generation_seconds':round(generated,4),
            'installed_portable_sha256':sha,'results':results,'source_hashes_unchanged':True,'legacy_state_not_created':True,
            'scope':'actual installed portable authenticated HTTP fictional fixture route; private session-derived cache; not native Windows or 2M changing fills'}

if __name__=='__main__':
    n=int(sys.argv[1]);out=Path(sys.argv[2])
    with tempfile.TemporaryDirectory(prefix='typed-history-index-',dir=out.parent) as tmp:r=run(Path(tmp),n)
    out.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r),flush=True)
