"""Actual mixed overlapping fictional positions, batch admission, partial exits, cold replay."""
import json,time,tempfile,sys,resource
from pathlib import Path
from decimal import Decimal as D
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tests'))
from test_typed_risk_multiposition import multi_cycle
from monstera.contracts import canonical
from monstera.trader_risk import ProfileRegistry,proposal,fixture_answers
from monstera.reconciliation import accounting
from monstera.typed_fixture_receipt_store import TypedReceiptStore,RECEIPT_NAME
from monstera.typed_fixture_journal import TypedFixtureJournal,NAME
from monstera.typed_risk_fixture_ledger import TypedRiskFixtureLedger
from monstera.fixture_semantic_checkpoint import restore_payload

def go(p,n):
    p=Path(p);a=p/'authority';a.mkdir();reg=ProfileRegistry(p/'profiles')
    key=reg.submit(proposal(fixture_answers(),'very_high'));reg.select_fixture(key,1,'FIXTURE_SELECTION')
    initial=D(100000);expected=initial;by_strategy={};start=time.monotonic()
    with TypedReceiptStore(p/NAME,a/RECEIPT_NAME,create=True) as st:
        l=TypedRiskFixtureLedger(st,expected_receipt=st.receipt());l.init(initial)
        for k in range(n):
            fills=multi_cycle(l,reg,key,k)
            for f in fills:
                cash=(f.quantity*f.price if f.direction=='reduce' else -f.quantity*f.price)-f.fees
                expected+=cash;name=f'{f.strategy}:v{f.version}:{f.horizon.value}';by_strategy[name]=by_strategy.get(name,D(0))+cash
            assert l.snapshot()['nav']==expected
            if k%100==99:print('PROGRESS',k+1,flush=True)
        receipt=l.receipt();semantic=l.semantic();snap=l.snapshot();warm=time.monotonic()-start
        assert not snap['holdings'] and snap['cash']==expected==initial-D('3.25')*n
        assert {k:v['realized'] for k,v in snap['attribution'].items()}==by_strategy
    start=time.monotonic()
    with TypedFixtureJournal(p/NAME,receipt=receipt) as j:assert j.state()==semantic
    cold=time.monotonic()-start
    s=restore_payload(semantic);ref=accounting(s.opening,tuple((s.imports[k],v) for k,v in s.applied.items()),s.actions)
    assert canonical(ref)==canonical(snap) and not s.exceptions and len(s.applied)==5*n and receipt['count']==1+8*n
    return dict(cycles=n,positions_completed=2*n,confirmed_fills=5*n,records=receipt['count'],peak_overlapping_positions=2,partial_reductions=n,risk_admission_batches=3*n,nav=str(expected),realized_by_strategy={k:str(v) for k,v in by_strategy.items()},warm_seconds=round(warm,3),cold_seconds=round(cold,3),peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,exact_independent_cash_attribution=True,exact_legacy_accounting_comparison=True,exact_cold_replay=True,limits='fictional two registered strategy/horizon pairs, 2 symbols, max 2 overlapping positions, 1 partial split per cycle; no production or installed app')
if __name__=='__main__':
    out=Path(sys.argv[2])
    with tempfile.TemporaryDirectory(prefix='multiposition-',dir=out.parent) as p:r=go(p,int(sys.argv[1]))
    out.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r),flush=True)
