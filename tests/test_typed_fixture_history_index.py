"""Exact source-bound indexed reads; fictional mode only."""
import hashlib
import itertools
import os
import shutil
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from monstera.contracts import Horizon
from monstera.trader_risk import ProfileRegistry,proposal,fixture_answers
from monstera.typed_fixture_journal import TypedFixtureJournal,NAME
from monstera.typed_fixture_receipt_store import TypedReceiptStore,RECEIPT_NAME
from monstera.typed_risk_fixture_ledger import TypedRiskFixtureLedger
from monstera.typed_fixture_history_index import TypedHistoryIndex
from monstera.trader_viewer import TypedHistoryProjection
from test_typed_risk_multiposition import multi_cycle

class TypedIndexedTests(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory();self.addCleanup(t.cleanup);self.p=Path(t.name)
        a=self.p/'authority';a.mkdir();self.jp=self.p/NAME;self.ap=a/RECEIPT_NAME
        self.reg=ProfileRegistry(self.p/'profiles')
        self.key=self.reg.submit(proposal(fixture_answers(),'very_high'))
        self.reg.select_fixture(self.key,1,'FIXTURE_SELECTION')
        self.fills=[]
        with TypedReceiptStore(self.jp,self.ap,create=True) as st:
            l=TypedRiskFixtureLedger(st,expected_receipt=st.receipt());l.init(D(100000))
            for n in range(4):self.fills.extend(multi_cycle(l,self.reg,self.key,n))
            self.receipt=l.receipt()
        self.proj=TypedHistoryProjection(self.jp,self.ap,self.receipt)
        self.addCleanup(self.proj.close)

    def hashes(self):
        return tuple(hashlib.sha256(p.read_bytes()).hexdigest() for p in (self.jp,self.ap))

    def test_eight_masks_exact_reference_bounded_detached_and_no_writes(self):
        before=self.hashes()
        with TypedReceiptStore(self.jp,self.ap) as store:
            ledger=TypedRiskFixtureLedger(store,expected_receipt=self.receipt)
            ix=TypedHistoryIndex()
            self.addCleanup(ix.close)
            for subset in itertools.product((False,True),repeat=3):
                kwargs=dict(zip(('symbol','strategy','horizon'),(v if include else None for v,include in zip(('FIXTURE_X','FIXTURE_A',Horizon.SWING),subset))))
                query=dict(limit=3,**kwargs);cursor=None;actual=[]
                while True:
                    result=ledger._indexed_history_page(ix,cursor=cursor,**query)
                    self.assertEqual(result,ledger.history_page(cursor=cursor,**query))
                    self.assertLessEqual(len(result['rows']),3);actual.extend(result['rows'])
                    cursor=result['next_cursor']
                    if cursor is None:break
                expected=[f for f in self.fills if all(v is None or getattr(f,k)==v for k,v in kwargs.items())]
                self.assertEqual(result['total'],len(expected))
                self.assertEqual([r['fill']['ref'] for r in actual],[f.ref for f in sorted(expected,key=lambda f:(f.executed_at,f.ref))])
            self.assertEqual(ix._builds,1)
            self.assertEqual(ledger._indexed_history_page(ix,symbol='FIXTURE_ABSENT')['total'],0)
            rows=ledger._indexed_history_page(ix)['rows'];rows[0]['fill']['ref']='FIXTURE_BOGUS'
            self.assertNotEqual(ledger._indexed_history_page(ix)['rows'][0]['fill']['ref'],'FIXTURE_BOGUS')
            self.assertEqual(ix._db.execute('PRAGMA query_only').fetchone(),(1,))
            # Each supported filter mask has an exact index and can seek the
            # (executed_at,ref) cursor without a temp sort.
            from monstera.typed_fixture_history_index import _MASKS
            for mask,fields in enumerate(_MASKS):
                clause=' AND '.join(f+'=?' for f in fields)
                if clause:clause+=' AND '
                params=tuple({'symbol':'FIXTURE_X','strategy':'FIXTURE_A','horizon':'swing'}[f] for f in fields)
                plan=' '.join(r[3] for r in ix._db.execute(
                    f'EXPLAIN QUERY PLAN SELECT ref,executed_at FROM confirmed INDEXED BY history_{mask} WHERE {clause}(executed_at,ref)>(?,?) ORDER BY executed_at,ref LIMIT 10',
                    (*params,0,'FIXTURE_X')))
                self.assertIn(f'history_{mask}',plan);self.assertNotIn('TEMP B-TREE',plan)
            self.assertEqual(before,self.hashes())

    def test_warm_concurrent_pages_do_not_replay_and_source_advance_refused(self):
        before=self.hashes()
        original=TypedFixtureJournal._verify_locked;calls=[]
        def tracking(j,*a,**kw):
            calls.append(j.receipt() if hasattr(j,'_current') else None)
            return original(j,*a,**kw)
        with patch.object(TypedFixtureJournal,'_verify_locked',tracking):
            p=self.proj.page(limit=2);self.assertEqual(len(calls),1)
            with ThreadPoolExecutor(max_workers=4) as worker:
                results=list(worker.map(lambda _:self.proj.page(limit=2,cursor=p['next_cursor']),range(12)))
            self.assertEqual(len(calls),1)
            self.assertTrue(all(r==results[0] for r in results))
            self.assertEqual(before,self.hashes())
        with TypedReceiptStore(self.jp,self.ap) as store:
            ledger=TypedRiskFixtureLedger(store,expected_receipt=self.receipt)
            multi_cycle(ledger,self.reg,self.key,4)
        with self.assertRaisesRegex(ValueError,'stale'):
            self.proj.page(limit=2,cursor=p['next_cursor'])
        self.assertIsNone(self.proj._index)
        with self.assertRaisesRegex(ValueError,'stale'):self.proj.page()

    def test_tampered_earlier_event_invalidates_warm_index(self):
        self.proj.page()
        # Even if tail/receipt do not change, SQLite data_version changes on a
        # committed mutation. Removing guard triggers must cause refusal.
        with sqlite3.connect(self.jp) as db:db.execute("DROP TRIGGER events_no_update")
        with self.assertRaisesRegex(ValueError,'stale|guards'):
            self.proj.page()
        self.assertIsNone(self.proj._index)

    def test_pending_authority_and_replaced_path_fail_closed(self):
        self.proj.page()
        temp=self.ap.with_suffix('.copy');shutil.copyfile(self.ap,temp);temp.replace(self.ap)
        with self.assertRaisesRegex(ValueError,'replaced'):self.proj.page()
        self.assertIsNone(self.proj._index)
        # A newly opened explicit session also refuses a prepared transaction.
        with sqlite3.connect(self.ap) as db:
            db.execute("UPDATE receipt SET intent=?",('{"count":1,"sha256":"'+('a'*64)+'","nonce":"'+('b'*32)+'"}',))
        with TypedReceiptStore(self.jp,self.ap) as st:
            with self.assertRaisesRegex(ValueError,'pending'):
                TypedRiskFixtureLedger(st,expected_receipt=self.receipt)

    @unittest.skipUnless(os.name=="posix","open-file replacement is platform-dependent")
    def test_replaced_journal_during_index_query_refuses_without_masking_error(self):
        self.proj.page()
        # Deterministically replace the actual named journal after the derived
        # query, before the locked source recheck and return. The old SQLite
        # handle is closed by the file-identity guard itself.
        orig=TypedHistoryIndex.page
        replaced=self.jp.with_suffix('.swap')
        shutil.copyfile(self.jp,replaced)
        def swap(index,*args,**kwargs):
            result=orig(index,*args,**kwargs)
            replaced.replace(self.jp)
            return result
        with patch.object(TypedHistoryIndex,'page',swap):
            with self.assertRaisesRegex(ValueError,'replaced'):
                self.proj.page()
        self.assertIsNone(self.proj._index)
        with self.assertRaisesRegex(ValueError,'replaced'):self.proj.page()

    def test_already_closed_store_on_guard_error_releases_index(self):
        self.proj.page()
        # Platform-neutral deterministic cleanup check; some filesystems do
        # not allow replacing an open SQLite journal at all.
        orig=TypedHistoryIndex.page
        checked=TypedReceiptStore._assert_same_file
        after_query=False
        def page(index,*args,**kwargs):
            nonlocal after_query
            result=orig(index,*args,**kwargs);after_query=True
            return result
        def guard(store):
            if after_query:
                store.close()
                raise ValueError("simulated path replacement while cached")
            return checked(store)
        with patch.object(TypedHistoryIndex,'page',page),patch.object(TypedReceiptStore,'_assert_same_file',guard):
            with self.assertRaisesRegex(ValueError,'replacement'):
                self.proj.page()
        self.assertIsNone(self.proj._index)
        self.assertEqual(self.proj.page()['total'],20) # clean cold reopen only

    def test_foreign_and_forged_cursor_rejected(self):
        p=self.proj.page(limit=2,symbol='FIXTURE_X')
        with self.assertRaisesRegex(ValueError,'cursor'):
            self.proj.page(limit=2,symbol='FIXTURE_Y',cursor=p['next_cursor'])
        bad=dict(p['next_cursor']);bad["at"]+=1
        with self.assertRaisesRegex(ValueError,'cursor'):
            self.proj.page(limit=2,symbol='FIXTURE_X',cursor=bad)
        bad["at"]=10**100
        with self.assertRaisesRegex(ValueError,'cursor'):
            self.proj.page(limit=2,symbol='FIXTURE_X',cursor=bad)
        self.assertEqual(self.proj.page(symbol='FIXTURE_Y')['total'],8)
        self.proj.close()
        with self.assertRaisesRegex(ValueError,'closed'):self.proj.page()

import test_reconciliation as fixtures

class TypedIndexedCorrectionTests(unittest.TestCase):
    setUp=fixtures.ReconciliationTests.setUp
    batch=fixtures.ReconciliationTests.batch
    f=fixtures.ReconciliationTests.f

    def test_manual_match_void_and_same_tick_order_remain_exact(self):
        a,=self.batch()
        f=self.f(a,ref='FIXTURE_Z',n=1,action_ref=False,executed=103)
        self.l.import_fill(f,105)
        self.l.review(f.ref,'FIXTURE_MATCH','match',a.ref,'FIXTURE_REVIEWED_EXCEPTION',106)
        self.l.import_fill(self.f(a,ref='FIXTURE_AAA',n=1,executed=103),107)
        self.l.import_fill(self.f(a,ref='FIXTURE_EXCEPTION',n=4,executed=104),108)
        events=[(k,p) for _,k,p,_ in self.l.inspect()[0]]
        authority=self.root/'authority';authority.mkdir()
        with TypedReceiptStore(self.root/NAME,authority/RECEIPT_NAME,create=True) as store:
            receipt=store.append(events,expected_receipt=store.receipt())
            ledger=TypedRiskFixtureLedger(store,expected_receipt=receipt)
            ix=TypedHistoryIndex()
            self.addCleanup(ix.close)
            page=ledger._indexed_history_page(ix,limit=1)
            self.assertEqual(page['total'],2);self.assertEqual(page['rows'][0]['fill']['ref'],'FIXTURE_AAA')
            # Same execution tick, stable ref tie-breaker; manual raw ref None
            # remains separate from the subsequently confirmed action evidence.
            second=ledger._indexed_history_page(ix,limit=1,cursor=page['next_cursor'])
            self.assertEqual(second['rows'][0]['fill']['ref'],'FIXTURE_Z')
            self.assertIsNone(second['rows'][0]['raw_action_ref'])
            self.assertEqual(second['rows'][0]['effective_action_ref'],a.ref)
            self.assertIsNone(second['next_cursor'])
            self.l.void(f.ref,'FIXTURE_VOID','FIXTURE_MANUAL_CORRECTION',109)
            receipt2=store.append([(k,p) for _,k,p,_ in self.l.inspect()[0]][len(events):],expected_receipt=receipt)
            new=TypedRiskFixtureLedger(store,expected_receipt=receipt2)
            with self.assertRaisesRegex(ValueError,'cursor'):
                new._indexed_history_page(ix,limit=1,cursor=page['next_cursor'])
            actual=new._indexed_history_page(ix)
            self.assertEqual(actual,new.history_page());self.assertEqual(actual['total'],1)
            self.assertEqual(actual['rows'][0]['fill']['ref'],'FIXTURE_AAA')
            self.assertEqual(ix._builds,2)
