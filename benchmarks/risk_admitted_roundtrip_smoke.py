"""Actual Ledger risk admission + typed durable replay smoke, not arithmetic-only."""
import sys,time,tempfile,json
from pathlib import Path
from decimal import Decimal as D
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tests'))
from test_reconciliation import ReconciliationTests
from monstera.typed_fixture_receipt_store import TypedReceiptStore,RECEIPT_NAME
from monstera.typed_fixture_journal import NAME
from monstera.fixture_semantic_checkpoint import state_payload
from monstera.reconciliation import accounting
from monstera.contracts import canonical
def run(roundtrips):
    f=ReconciliationTests();f.setUp()
    try:
        start=time.monotonic();last=0
        for n in range(roundtrips):
            at=100+20*n
            buy,=f.batch(at=at,ref=f'FIXTURE_RISK_BUY_{n}',value=D(40),quote=D(10))
            fill=f.f(buy,ref=f'FIXTURE_RISK_FILL_{n}',n=buy.quantity,executed=at+3,fee=D('.05'));assert f.l.import_fill(fill,at+4)
            # Do not force a profitable exit where actual risk logic refuses.
            px=D(11) if n%2 else D(10)
            qty=buy.quantity
            sell,=f.batch(at=at+7,ref=f'FIXTURE_RISK_SELL_{n}',direction='reduce',lot_id=fill.ref,value=px*qty,quote=px)
            assert sell.quantity==qty,(n,sell.quantity,qty)
            close=f.f(sell,ref=f'FIXTURE_RISK_CLOSE_{n}',n=sell.quantity,price=px,executed=at+10,fee=D('.05'));assert f.l.import_fill(close,at+11)
            last=n+1
        es,state=f.l.inspect();assert len(state.applied)==roundtrips*2
        expected=accounting(state.opening,tuple((state.imports[k],v) for k,v in state.applied.items()),state.actions)
        assert canonical(state.snapshot())==canonical(expected)
        assert not expected['holdings'];assert expected['nav']==D(1000)+D(4)*(roundtrips//2)-D('.10')*roundtrips
        root=f.root; authority=root/'typed-authority';authority.mkdir()
        with TypedReceiptStore(root/NAME,authority/RECEIPT_NAME,create=True) as s:
            r=s.append([(k,p) for _,k,p,_ in es],expected_receipt=s.receipt());assert s._journal.state()==state_payload(state)
        with TypedReceiptStore(root/NAME,authority/RECEIPT_NAME) as s:
            assert s.receipt()==r
            assert s._journal_for(r).state()==state_payload(state)
        return dict(round_trips=last,fills=last*2,records=len(es),expected_nav=str(expected['nav']),full_risk_admission=True,typed_persistent_replay=True,seconds=round(time.monotonic()-start,3))
    finally:f.doCleanups()
if __name__=='__main__':
    print(json.dumps(run(int(sys.argv[1]))),flush=True)
