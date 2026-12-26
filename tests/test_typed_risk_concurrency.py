"""Synthetic concurrent risk admission regression; no live integrations."""
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from tempfile import TemporaryDirectory
from pathlib import Path
from decimal import Decimal as D
from monstera.contracts import Horizon,digest
from monstera.central_risk import Intent,Observation,FIXTURE_VERSIONS
from monstera.trader_risk import ProfileRegistry,proposal,fixture_answers
from monstera.reconciliation import Fill
from monstera.typed_fixture_journal import TypedFixtureJournal,NAME
from monstera.typed_fixture_receipt_store import TypedReceiptStore,RECEIPT_NAME
from monstera.typed_risk_fixture_ledger import TypedRiskFixtureLedger

class TypedRiskConcurrentAdmissionTests(unittest.TestCase):
    def test_two_independent_writers_exactly_one_risk_admission(self):
        with TemporaryDirectory() as d:
            p=Path(d); authority=p/'authority';authority.mkdir()
            reg=ProfileRegistry(p/'profiles');key=reg.submit(proposal(fixture_answers(),'very_high'));reg.select_fixture(key,1,'FIXTURE_SELECTION')
            with TypedReceiptStore(p/NAME,authority/RECEIPT_NAME,create=True) as store:
                ledger=TypedRiskFixtureLedger(store,expected_receipt=store.receipt());ledger.init(D(1000))
                receipt=ledger.receipt();pool=ledger.snapshot()['pool']
            obs=Observation(100,digest(pool),True,True,D('.01'),D(1),D('.95'))
            sync=Barrier(2)
            def worker(n):
                with TypedReceiptStore(p/NAME,authority/RECEIPT_NAME) as independent:
                    l=TypedRiskFixtureLedger(independent,expected_receipt=receipt)
                    i=Intent(f'FIXTURE_RACE_{n}','FIXTURE_A',1,Horizon.SWING,'FIXTURE_X','FIXTURE_SEC','FIXTURE_GROUP',D(50000),'increase',D(40),D(2),key,FIXTURE_VERSIONS[('FIXTURE_A',1,Horizon.SWING)],digest(obs),140,None)
                    sync.wait(timeout=10)
                    try:
                        a,=l.batch(reg,obs,101,(i,),{i.symbol:D(10)})
                        return ('committed',a,l.receipt())
                    except ValueError as e:
                        self.assertRegex(str(e),'stale|pending|intent changed')
                        return ('rejected',str(e),None)
            with ThreadPoolExecutor(2) as ex:results=list(ex.map(worker,(1,2)))
            self.assertEqual(sorted(r[0] for r in results),['committed','rejected'])
            a,new_receipt=next((r[1],r[2]) for r in results if r[0]=='committed')
            self.assertEqual(new_receipt['count'],2)
            with TypedReceiptStore(p/NAME,authority/RECEIPT_NAME) as store:
                l=TypedRiskFixtureLedger(store,expected_receipt=new_receipt)
                f=Fill('FIXTURE_RACE_FILL',a.ref,a.intent.symbol,'FIXTURE_A',1,Horizon.SWING,'increase',a.quantity,D(10),D('.05'),103)
                self.assertTrue(l.import_fill(f,104))
                final=l.receipt();semantic=l.semantic()
                self.assertFalse(l.import_fill(f,105));self.assertEqual(l.receipt(),final)
                self.assertEqual(final['count'],3)
                self.assertEqual(l.snapshot()['nav'],D('999.95'))
            with TypedFixtureJournal(p/NAME,receipt=final) as journal:
                self.assertEqual(journal.state(),semantic)
