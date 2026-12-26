"""Actual multi-position central-risk and typed receipt admission, fictional only."""
import unittest
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
from monstera.contracts import Horizon,digest,canonical
from monstera.trader_risk import ProfileRegistry,proposal,fixture_answers
from monstera.central_risk import Intent,Observation,FIXTURE_VERSIONS
from monstera.reconciliation import Ledger,Fill
from monstera.typed_fixture_journal import TypedFixtureJournal,NAME
from monstera.typed_fixture_receipt_store import TypedReceiptStore,RECEIPT_NAME
from monstera.typed_risk_fixture_ledger import TypedRiskFixtureLedger
from monstera.fixture_semantic_checkpoint import state_payload

PAIRS=(('FIXTURE_A',Horizon.SWING,'FIXTURE_X','FIXTURE_SEC_X','FIXTURE_GROUP_X'),
       ('FIXTURE_B',Horizon.INTRADAY,'FIXTURE_Y','FIXTURE_SEC_Y','FIXTURE_GROUP_Y'))

def multi_cycle(ledger,registry,key,n,*,legacy=False):
    snap=lambda:ledger.state().snapshot() if legacy else ledger.snapshot()
    start=100+50*n
    def batch(t,specs,quotes):
        o=Observation(t,digest(snap()['pool']),True,True,D('.01'),D(1),D('.95'))
        intents=[]
        for j,direction,value,risk,lot,label in specs:
            strategy,horizon,sym,sector,group=PAIRS[j]
            intents.append(Intent(f'FIXTURE_{label}_{n}_{j}',strategy,1,horizon,sym,sector,group,D(50000),direction,value,risk,key,FIXTURE_VERSIONS[(strategy,1,horizon)],digest(o),t+40,lot))
        return ledger.batch(registry,o,t+1,tuple(intents),quotes)
    a=batch(start,[(0,'increase',D(40),D(2),None,'BUY'),(1,'increase',D(60),D(3),None,'BUY')],{'FIXTURE_X':D(10),'FIXTURE_Y':D(20)})
    assert len(a)==2
    opens={}
    for pos,x in enumerate(sorted(a,key=lambda q:q.intent.symbol)):
        j=0 if x.intent.symbol=='FIXTURE_X' else 1
        assert x.quantity==(4,3)[j]
        f=Fill(f'FIXTURE_BUY_{n}_{j}',x.ref,x.intent.symbol,x.intent.strategy,1,x.intent.horizon,'increase',x.quantity,x.quote,D('.05'),start+3+pos)
        assert ledger.import_fill(f,start+4+pos)
        opens[j]=f
    assert len(snap()['holdings'])==2
    # Partial X at a profit, full Y at a loss, same risk batch.
    exits=batch(start+8,[(0,'reduce',D(22),D(0),opens[0].ref,'PART'),(1,'reduce',D(57),D(0),opens[1].ref,'CLOSE')],{'FIXTURE_X':D(11),'FIXTURE_Y':D(19)})
    assert len(exits)==2
    closed=[]
    for pos,x in enumerate(sorted(exits,key=lambda q:q.intent.symbol)):
        j=0 if x.intent.symbol=='FIXTURE_X' else 1
        assert x.quantity==(2,3)[j]
        f=Fill(f'FIXTURE_CLOSE_{n}_{j}',x.ref,x.intent.symbol,x.intent.strategy,1,x.intent.horizon,'reduce',x.quantity,x.quote,D('.05'),start+11+pos)
        assert ledger.import_fill(f,start+12+pos);closed.append(f)
    hold=snap()['holdings'];assert len(hold)==1 and hold[0]['lot_id']==opens[0].ref and hold[0]['quantity']==2
    # Remaining two X units at lower quote: no old notional cap or oversell.
    a,=batch(start+16,[(0,'reduce',D(18),D(0),opens[0].ref,'REST')],{'FIXTURE_X':D(9)})
    assert a.quantity==2
    f=Fill(f'FIXTURE_REST_{n}',a.ref,a.intent.symbol,a.intent.strategy,1,a.intent.horizon,'reduce',a.quantity,a.quote,D('.05'),start+19)
    assert ledger.import_fill(f,start+20);closed.append(f)
    assert snap()['holdings']==[]
    return tuple(opens.values())+tuple(closed)

class MultiPositionTests(unittest.TestCase):
    def test_multi_position_exact_legacy_and_typed_cold(self):
        with TemporaryDirectory() as d:
            p=Path(d);authority=p/'authority';authority.mkdir()
            reg=ProfileRegistry(p/'profiles');key=reg.submit(proposal(fixture_answers(),'very_high'));reg.select_fixture(key,1,'FIXTURE_SELECTION')
            old=Ledger(p);old.init(D(100000))
            with TypedReceiptStore(p/NAME,authority/RECEIPT_NAME,create=True) as st:
                l=TypedRiskFixtureLedger(st,expected_receipt=st.receipt());l.init(D(100000))
                for n in range(12):
                    multi_cycle(l,reg,key,n);multi_cycle(old,reg,key,n,legacy=True)
                    self.assertEqual(canonical(l.snapshot()),canonical(old.state().snapshot()))
                    self.assertEqual(l.snapshot()['nav'],D(100000)-D('3.25')*(n+1))
                r=l.receipt();s=l.semantic();self.assertEqual(s,state_payload(old.state()))
                self.assertEqual(r['count'],1+12*8)
            with TypedFixtureJournal(p/NAME,receipt=r) as j:self.assertEqual(j.state(),s)
