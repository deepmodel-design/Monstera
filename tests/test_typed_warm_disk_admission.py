"""Real fictional risk admission, explicit fill-evidence batching and warm disk lifecycle."""
import json, sqlite3, subprocess, sys, unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from pathlib import Path
from tempfile import TemporaryDirectory
from decimal import Decimal as D
from test_typed_risk_multiposition import PAIRS, multi_cycle
from monstera.contracts import digest, canonical
from monstera.trader_risk import ProfileRegistry, proposal, fixture_answers
from monstera.central_risk import Intent, Observation, FIXTURE_VERSIONS
from monstera.reconciliation import Fill
from monstera.typed_fixture_journal import TypedFixtureJournal, NAME
from monstera.typed_fixture_receipt_store import TypedReceiptStore, RECEIPT_NAME
from monstera.typed_risk_fixture_ledger import TypedRiskFixtureLedger
from monstera.typed_disk_semantic_replay import DiskState, verify_disk_replay, semantic_summary
from monstera.typed_warm_checkpoint_attestation import verify_checkpoint_attestation

def make_inputs(ledger,key,n,t,specs):
    obs=Observation(t,digest(ledger.snapshot()['pool']),True,True,D('.01'),D(1),D('.95'))
    intents=[]
    for j,direction,value,risk,lot,label in specs:
        strategy,horizon,sym,sector,group=PAIRS[j]
        intents.append(Intent(f'FIXTURE_{label}_{n}_{j}',strategy,1,horizon,sym,sector,group,D(50000),direction,value,risk,key,FIXTURE_VERSIONS[(strategy,1,horizon)],digest(obs),t+40,lot))
    return obs,tuple(intents)

def batched_cycle(ledger,registry,key,n):
    """Same actual event bodies and explicit fill times as multi_cycle; three
    independent authority transactions instead of eight."""
    start=100+50*n
    def run(t,specs,quotes,make_fill):
        o,intents=make_inputs(ledger,key,n,t,specs)
        r,actions=ledger.preview_batch(registry,o,t+1,intents,quotes)
        fills=tuple(make_fill(pos,x) for pos,x in enumerate(sorted(actions,key=lambda q:q.intent.symbol)))
        assert ledger.receipt()==r # preview did not import or admit anything
        assert ledger.admit_with_explicit_fills(registry,o,t+1,intents,quotes,fills,expected_receipt=r)==actions
        return tuple(f for f,_ in fills)
    def opening(pos,x):
        j=0 if x.intent.symbol=='FIXTURE_X' else 1
        assert x.quantity==(4,3)[j]
        f=Fill(f'FIXTURE_BUY_{n}_{j}',x.ref,x.intent.symbol,x.intent.strategy,1,x.intent.horizon,'increase',x.quantity,x.quote,D('.05'),start+3+pos)
        return f,start+4+pos
    opened=run(start,[(0,'increase',D(40),D(2),None,'BUY'),(1,'increase',D(60),D(3),None,'BUY')],{'FIXTURE_X':D(10),'FIXTURE_Y':D(20)},opening)
    assert len(opened)==2 and len(ledger.snapshot()['holdings'])==2
    def closing(pos,x):
        j=0 if x.intent.symbol=='FIXTURE_X' else 1
        assert x.quantity==(2,3)[j]
        f=Fill(f'FIXTURE_CLOSE_{n}_{j}',x.ref,x.intent.symbol,x.intent.strategy,1,x.intent.horizon,'reduce',x.quantity,x.quote,D('.05'),start+11+pos)
        return f,start+12+pos
    closed=run(start+8,[(0,'reduce',D(22),D(0),opened[0].ref,'PART'),(1,'reduce',D(57),D(0),opened[1].ref,'CLOSE')],{'FIXTURE_X':D(11),'FIXTURE_Y':D(19)},closing)
    hold=ledger.snapshot()['holdings'];assert len(hold)==1 and hold[0]['lot_id']==opened[0].ref and hold[0]['quantity']==2
    def remaining(pos,x):
        assert x.quantity==2
        f=Fill(f'FIXTURE_REST_{n}',x.ref,x.intent.symbol,x.intent.strategy,1,x.intent.horizon,'reduce',x.quantity,x.quote,D('.05'),start+19)
        return f,start+20
    rest=run(start+16,[(0,'reduce',D(18),D(0),opened[0].ref,'REST')],{'FIXTURE_X':D(9)},remaining)
    assert len(rest)==1 and ledger.snapshot()['holdings']==[]
    return opened+closed+rest

class WarmDiskTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.p=Path(self.tmp.name);self.a=self.p/'authority';self.a.mkdir()
        self.reg=ProfileRegistry(self.p/'profiles');self.key=self.reg.submit(proposal(fixture_answers(),'very_high'));self.reg.select_fixture(self.key,1,'FIXTURE_SELECTION')
        self.store=TypedReceiptStore(self.p/NAME,self.a/RECEIPT_NAME,create=True,disk_state=True);self.addCleanup(self.store.close)
        self.l=TypedRiskFixtureLedger(self.store,expected_receipt=self.store.receipt());self.l.init(D(100000))

    def preview(self):
        obs,intents=make_inputs(self.l,self.key,0,100,[(0,'increase',D(40),D(2),None,'BUY')])
        prices={'FIXTURE_X':D(10)}
        r,acts=self.l.preview_batch(self.reg,obs,101,intents,prices)
        a,=acts
        f=Fill('FIXTURE_BUY_0',a.ref,a.intent.symbol,a.intent.strategy,1,a.intent.horizon,'increase',a.quantity,a.quote,D('.05'),103)
        return r,obs,intents,prices,f

    def test_batched_warm_disk_exact_reference_and_cold(self):
        root=self.p/'reference';root.mkdir();a=root/'authority';a.mkdir()
        with TypedReceiptStore(root/NAME,a/RECEIPT_NAME,create=True) as other:
            ref=TypedRiskFixtureLedger(other,expected_receipt=other.receipt());ref.init(D(100000))
            warm=self.store._journal._state
            self.assertIsInstance(warm,DiskState)
            for n in range(12):
                batched_cycle(self.l,self.reg,self.key,n);multi_cycle(ref,self.reg,self.key,n)
                self.assertIs(self.store._journal._state,warm)
                self.assertEqual(self.l.semantic_summary(),ref.semantic_summary())
            r=self.l.receipt();summary=self.l.semantic_summary()
            self.assertEqual(r['count'],97);self.assertEqual(summary['counts']['applied'],60)
            self.assertEqual(summary['snapshot']['nav'],'99961.00')
            def bodies(path):
                with sqlite3.connect(path) as db:return db.execute("SELECT kind,body FROM events ORDER BY seq").fetchall()
            self.assertEqual(bodies(self.p/NAME),bodies(root/NAME))
            with self.assertRaisesRegex(ValueError,"materialization"):self.l.semantic()
            self.assertIsNone(self.store._journal) # fail-closed read disposes cached state
            self.assertEqual(verify_disk_replay(self.store,expected_receipt=r)['semantic_sha256'],summary['semantic_sha256'])
            with TypedFixtureJournal(self.p/NAME,receipt=r) as cold:self.assertEqual(semantic_summary(cold._state),summary)

    def test_atomic_failure_disposes_scratch_and_requires_recovery(self):
        r,obs,intents,prices,f=self.preview();old=self.store._journal._state
        # Admission is valid, but recorded import precedes the execution time.
        with self.assertRaises(ValueError):
            self.l.admit_with_explicit_fills(self.reg,obs,101,intents,prices,((f,102),),expected_receipt=r)
        self.assertIsNone(self.store._journal)
        with self.assertRaises(sqlite3.ProgrammingError):old.db.execute("SELECT 1")
        with self.assertRaisesRegex(ValueError,"pending"):self.l.snapshot()
        self.assertEqual(self.store.recover(expected_receipt=r),{'outcome':'not_committed','receipt':r})
        self.assertEqual(self.l.snapshot()['nav'],D(100000))
        self.l.admit_with_explicit_fills(self.reg,obs,101,intents,prices,((f,104),),expected_receipt=r)
        self.assertEqual(self.l.receipt()['count'],3)
        self.assertEqual(self.l.semantic_summary()['counts']['applied'],1)

    def test_stale_or_foreign_preview_and_tamper_fail_closed(self):
        r,obs,intents,prices,f=self.preview()
        with self.assertRaisesRegex(ValueError,"stale preview"):
            self.l.admit_with_explicit_fills(self.reg,obs,101,intents,prices,((f,104),),expected_receipt={**r,'head':'a'*64})
        with sqlite3.connect(self.p/NAME) as db:db.execute("DROP TRIGGER events_no_update")
        with self.assertRaisesRegex(ValueError,"append guards"):
            self.l.admit_with_explicit_fills(self.reg,obs,101,intents,prices,((f,104),),expected_receipt=r)
        self.assertEqual(self.store.receipt(),r);self.assertIsNone(self.store._journal)

    def test_backup_restore_with_disk_verification(self):
        batched_cycle(self.l,self.reg,self.key,0);r=self.l.receipt()
        with TemporaryDirectory() as t:
            base=Path(t);snap=self.store.backup(base/'snapshot',expected_receipt=r)
            self.assertEqual(snap['receipt'],r)
            restored=TypedReceiptStore.restore_snapshot(base/'snapshot',base/'restore',expected_receipt=r,disk_state=True)
            with TypedReceiptStore(restored['journal'],restored['authority'],disk_state=True) as rebuilt:
                l=TypedRiskFixtureLedger(rebuilt,expected_receipt=r)
                self.assertEqual(l.semantic_summary(),self.l.semantic_summary())
                self.assertIsInstance(rebuilt._journal._state,DiskState)

    def test_independent_checkpoint_attestation_rejects_stale_and_tampered(self):
        batched_cycle(self.l,self.reg,self.key,0)
        r=self.l.receipt();evidence=self.l.checkpoint_attestation()
        self.assertEqual(evidence["source_receipt"],r)
        self.assertEqual(verify_checkpoint_attestation(self.store,evidence,expected_receipt=r),evidence)
        with self.assertRaisesRegex(ValueError,"semantic mismatch"):
            verify_checkpoint_attestation(self.store,{**evidence,"semantic_sha256":"a"*64},expected_receipt=r)
        batched_cycle(self.l,self.reg,self.key,1)
        with self.assertRaisesRegex(ValueError,"source receipt mismatch"):
            verify_checkpoint_attestation(self.store,evidence,expected_receipt=self.l.receipt())
        with self.assertRaisesRegex(ValueError,"stale"):
            verify_checkpoint_attestation(self.store,evidence,expected_receipt=r)

    def test_synchronized_warm_disk_preview_race_commits_one_batch(self):
        r=self.l.receipt();self.store.close();sync=Barrier(2)
        def worker(n):
            with TypedReceiptStore(self.p/NAME,self.a/RECEIPT_NAME,disk_state=True) as st:
                l=TypedRiskFixtureLedger(st,expected_receipt=r)
                obs,intents=make_inputs(l,self.key,n,100,[(0,'increase',D(40),D(2),None,'RACE')])
                prices={'FIXTURE_X':D(10)}
                preview,acts=l.preview_batch(self.reg,obs,101,intents,prices)
                a,=acts
                f=Fill(f'FIXTURE_RACE_FILL_{n}',a.ref,a.intent.symbol,a.intent.strategy,1,a.intent.horizon,'increase',a.quantity,a.quote,D('.05'),103)
                sync.wait(timeout=10)
                try:
                    l.admit_with_explicit_fills(self.reg,obs,101,intents,prices,((f,104),),expected_receipt=preview)
                    return l.receipt()
                except ValueError as e:
                    self.assertRegex(str(e),'stale|pending|intent changed')
                    return None
        with ThreadPoolExecutor(2) as ex:results=list(ex.map(worker,(1,2)))
        winners=[x for x in results if x is not None]
        self.assertEqual(len(winners),1)
        got=verify_disk_replay(self.store,expected_receipt=winners[0])
        self.assertEqual(got["receipt"]["count"],3)
        self.assertEqual(got["counts"]["applied"],1)

    def test_actual_crash_after_batched_journal_commit(self):
        r,obs,intents,prices,f=self.preview()
        payload,_=self.l._build_batch(self.reg,obs,101,intents,prices,None)
        events=[('fixture_batch',payload),('fixture_import',{'at':104,'fill':f})]
        self.store.close()
        code="""import sys,json,os
from monstera.typed_fixture_journal import TypedFixtureJournal
from monstera.typed_fixture_receipt_store import TypedReceiptStore
p,q,expected,events=sys.argv[1:]
orig=TypedFixtureJournal.append_many
def killed(self,events,**kw):
    result=orig(self,events,**kw)
    os._exit(73)
TypedFixtureJournal.append_many=killed
TypedReceiptStore(p,q,disk_state=True).append(json.loads(events),expected_receipt=json.loads(expected))
"""
        proc=subprocess.run([sys.executable,'-c',code,str(self.p/NAME),str(self.a/RECEIPT_NAME),json.dumps(r),canonical(events)],cwd=Path(__file__).resolve().parents[1])
        self.assertEqual(proc.returncode,73)
        self.assertEqual(self.store.receipt(),r)
        with self.assertRaisesRegex(ValueError,"pending"):self.l.snapshot()
        got=self.store.recover(expected_receipt=r)
        self.assertEqual(got['outcome'],'committed');self.assertEqual(got['receipt']['count'],3)
        l=TypedRiskFixtureLedger(self.store,expected_receipt=got['receipt'])
        self.assertEqual(l.semantic_summary()['counts']['applied'],1)
