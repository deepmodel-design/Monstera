"""Actual typed-risk admission benchmark across both registered fictional strategies.
No invented unsupported competitor approvals and no actual data or orders.
"""
import json,time,tempfile,sys,resource
from pathlib import Path
from decimal import Decimal as D
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tests'))
from test_typed_risk_fixture_ledger import trade
from monstera.contracts import Horizon,canonical
from monstera.central_risk import FIXTURE_VERSIONS
from monstera.trader_risk import ProfileRegistry,proposal,fixture_answers
from monstera.reconciliation import accounting
from monstera.typed_fixture_receipt_store import TypedReceiptStore,RECEIPT_NAME
from monstera.typed_fixture_journal import TypedFixtureJournal,NAME
from monstera.typed_risk_fixture_ledger import TypedRiskFixtureLedger
from monstera.fixture_semantic_checkpoint import restore_payload
def run(root,n):
    root=Path(root);authority=root/'authority';authority.mkdir()
    reg=ProfileRegistry(root/'profiles');key=reg.submit(proposal(fixture_answers(),'very_high'));reg.select_fixture(key,1,'FIXTURE_SELECTION')
    initial=D(100_000);start=time.monotonic();expected=initial
    counts={};price_cases={}
    with TypedReceiptStore(root/NAME,authority/RECEIPT_NAME,create=True) as store:
        ledger=TypedRiskFixtureLedger(store,expected_receipt=store.receipt());ledger.init(initial)
        for i in range(n):
            strategy,_,horizon=tuple(FIXTURE_VERSIONS)[i%len(FIXTURE_VERSIONS)]
            price=(D(9),D(10),D(11))[i%3]
            f,g=trade(ledger,reg,key,i,px=price,strategy=strategy,horizon=horizon)
            expected+=(g.price-f.price)*f.quantity-f.fees-g.fees
            counts[strategy+':'+horizon.value]=counts.get(strategy+':'+horizon.value,0)+1
            price_cases[str(price)]=price_cases.get(str(price),0)+1
            if (i+1)%250==0:print('PROGRESS',i+1,flush=True)
        receipt=ledger.receipt();semantic=ledger.semantic();assert ledger.snapshot()['nav']==expected
        warm=time.monotonic()-start
    start=time.monotonic()
    with TypedFixtureJournal(root/NAME,receipt=receipt) as j:
        assert j.state()==semantic
        cold=time.monotonic()-start
    s=restore_payload(semantic);ref=accounting(s.opening,tuple((s.imports[k],v) for k,v in s.applied.items()),s.actions)
    assert canonical(ref)==canonical(s.snapshot()) and ref['nav']==expected and len(s.applied)==2*n and not ref['holdings'] and not s.exceptions
    return dict(round_trips=n,confirmed_fills=2*n,records=receipt['count'],strategies=counts,exit_quotes=price_cases,expected_nav=str(expected),warm_seconds=round(warm,3),cold_seconds=round(cold,3),exact_independent_accounting=True,exact_durable_replay=True,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,limits='only two actually registered fictional strategy/horizon pairs, one fictional security, sequential positions, no installed app or million-scale changing fills')
if __name__=='__main__':
    out=Path(sys.argv[2]);out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='risk-admitted-',dir=out.parent) as root:r=run(root,int(sys.argv[1]))
    out.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r),flush=True)
