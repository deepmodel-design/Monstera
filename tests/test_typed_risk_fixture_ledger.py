import unittest
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
from monstera.contracts import Horizon,digest,canonical
from monstera.trader_risk import ProfileRegistry,proposal,fixture_answers
from monstera.central_risk import Intent,Observation,FIXTURE_VERSIONS
from monstera.reconciliation import Ledger,Fill,accounting
from monstera.typed_fixture_journal import TypedFixtureJournal,NAME
from monstera.typed_fixture_receipt_store import TypedReceiptStore,RECEIPT_NAME
from monstera.typed_risk_fixture_ledger import TypedRiskFixtureLedger
from monstera.fixture_semantic_checkpoint import state_payload

def trade(ledger,registry,key,n,*,legacy=False,px=D(11),strategy='FIXTURE_A',horizon=Horizon.SWING):
    def snap():return ledger.state().snapshot() if legacy else ledger.snapshot()
    def issue(at,direction,value,quote,lot=None):
        pool=snap()['pool'];obs=Observation(at,digest(pool),True,True,D('.01'),D(1),D('.95'))
        i=Intent(f'FIXTURE_{direction.upper()}_{n}',strategy,1,horizon,'FIXTURE_X','FIXTURE_SEC','FIXTURE_GROUP',D(50000),
                 direction,value,D(2) if direction=='increase' else D(0),key,FIXTURE_VERSIONS[(strategy,1,horizon)],digest(obs),at+40,lot)
        a,=ledger.batch(registry,obs,at+1,(i,),{i.symbol:quote});return a
    at=100+20*n
    a=issue(at,'increase',D(40),D(10))
    f=Fill(f'FIXTURE_BUY_{n}',a.ref,a.intent.symbol,strategy,1,horizon,'increase',a.quantity,D(10),D('.05'),at+3)
    assert ledger.import_fill(f,at+4)
    b=issue(at+7,'reduce',px*a.quantity,px,f.ref)
    assert b.quantity==a.quantity
    g=Fill(f'FIXTURE_CLOSE_{n}',b.ref,b.intent.symbol,strategy,1,horizon,'reduce',b.quantity,px,D('.05'),at+10)
    assert ledger.import_fill(g,at+11);return f,g

class RiskFixtureTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.reg=ProfileRegistry(self.root/'profiles');self.key=self.reg.submit(proposal(fixture_answers(),'very_high'));self.reg.select_fixture(self.key,1,'FIXTURE_SELECTION')
        a=self.root/'authority';a.mkdir();self.store=TypedReceiptStore(self.root/NAME,a/RECEIPT_NAME,create=True);self.addCleanup(self.store.close)
        self.typed=TypedRiskFixtureLedger(self.store,expected_receipt=self.store.receipt());self.typed.init(D(1000))
    def test_exact_actual_legacy_risk_results(self):
        old=Ledger(self.root);old.init(D(1000))
        for n in range(8):
            px=D(11) if n%2 else D(10)
            trade(self.typed,self.reg,self.key,n,px=px);trade(old,self.reg,self.key,n,legacy=True,px=px)
            self.assertEqual(canonical(self.typed.snapshot()),canonical(old.state().snapshot()))
        self.assertEqual(self.typed.semantic(),state_payload(old.state()))
        with TypedFixtureJournal(self.root/NAME,receipt=self.typed.receipt()) as j:self.assertEqual(j.state(),state_payload(old.state()))
    def test_stale_owner_fails_closed_and_new_source_not_retried(self):
        old=TypedRiskFixtureLedger(self.store,expected_receipt=self.typed.receipt())
        trade(self.typed,self.reg,self.key,0)
        with self.assertRaisesRegex(ValueError,'stale receipt'):old.snapshot()
        with self.assertRaisesRegex(ValueError,'stale receipt'):trade(old,self.reg,self.key,1)
        self.assertEqual(self.typed.receipt()['count'],5)
    def test_detached_snapshot_and_exact_duplicate(self):
        f,g=trade(self.typed,self.reg,self.key,0)
        s=self.typed.snapshot();s['holdings'].append({'lot_id':'INVALID'});s['cash']=D(0)
        self.assertTrue(self.typed.snapshot()['cash']>0);self.assertEqual(self.typed.snapshot()['holdings'],[])
        receipt=self.typed.receipt();self.assertFalse(self.typed.import_fill(g,115));self.assertEqual(self.typed.receipt(),receipt)
    def test_pending_intent_blocks_read(self):
        with self.store._connect() as db:db.execute("UPDATE receipt SET intent=? WHERE singleton=1",('{"count":1,"nonce":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","sha256":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}',))
        with self.assertRaisesRegex(ValueError,'pending intent'):self.typed.snapshot()
