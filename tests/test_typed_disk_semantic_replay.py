import sqlite3
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from decimal import Decimal as D
from test_typed_risk_multiposition import multi_cycle
import test_reconciliation as fixtures
from unittest.mock import patch
from dataclasses import replace
from monstera.contracts import digest
from monstera.reconciliation import State
from monstera.trader_risk import ProfileRegistry, proposal, fixture_answers
from monstera.typed_fixture_journal import NAME, TypedFixtureJournal
from monstera.typed_fixture_receipt_store import RECEIPT_NAME, TypedReceiptStore
from monstera.typed_risk_fixture_ledger import TypedRiskFixtureLedger
from monstera.typed_disk_semantic_replay import verify_disk_replay, semantic_summary, DiskState

class DiskReplayTests(unittest.TestCase):
    setUp = fixtures.ReconciliationTests.setUp
    batch = fixtures.ReconciliationTests.batch
    f = fixtures.ReconciliationTests.f
    def test_review_void_parity(self):
        a,=self.batch()
        f=self.f(a,action_ref=False)
        self.l.import_fill(f,105)
        self.l.review(f.ref,'FIXTURE_MATCH','match',a.ref,'FIXTURE_REVIEWED_EXCEPTION',106)
        self.l.void(f.ref,'FIXTURE_VOID','FIXTURE_MANUAL_CORRECTION',107)
        self.l.advance_clock(150)
        events=[(k,p) for _,k,p,_ in self.l.inspect()[0]]
        ref=State();ref.enable_internal_action_index();disk=DiskState()
        try:
            for kind,payload in events:
                ref.apply(kind,payload);disk.apply(kind,payload)
                self.assertEqual(semantic_summary(disk),semantic_summary(ref))
                self.assertEqual(disk.open_actions(),ref.open_actions())
                self.assertEqual({k:disk.used(k) for k in ref.actions},{k:ref.used(k) for k in ref.actions})
        finally:disk.close()
        auth=self.root/'authority';auth.mkdir()
        with TypedReceiptStore(self.root/NAME,auth/RECEIPT_NAME,create=True) as st:
            r=st.append(events,expected_receipt=st.receipt())
        with TypedReceiptStore(self.root/NAME,auth/RECEIPT_NAME) as st:
            result=verify_disk_replay(st,expected_receipt=r)
            self.assertEqual({k:result[k] for k in semantic_summary(self.l.state())},semantic_summary(self.l.state()))
            self.assertIsNone(st._journal)
            with self.assertRaises(ValueError):verify_disk_replay(st,expected_receipt={**r,'head':'a'*64})
    def test_backdated_conflict_and_pending_or_advanced_receipt(self):
        a,=self.batch()
        late=self.f(a,"FIXTURE_LATE",2,executed=106)
        early=self.f(a,"FIXTURE_EARLY",2,executed=103)
        self.l.import_fill(late,110)
        self.l.import_fill(early,111)
        conflict=replace(early,quantity=3)
        self.l.import_fill(conflict,112)
        auth=self.root/'authority';auth.mkdir()
        with TypedReceiptStore(self.root/NAME,auth/RECEIPT_NAME,create=True) as st:
            es=[(k,p) for _,k,p,_ in self.l.inspect()[0]]
            r=st.append(es,expected_receipt=st.receipt())
            got=verify_disk_replay(st,expected_receipt=r)
            self.assertEqual(got["semantic_sha256"],semantic_summary(self.l.state())["semantic_sha256"])
            self.assertEqual(got["counts"]["exceptions"],1)
            with patch("monstera.typed_disk_semantic_replay.MAX_ACTIVE",1):
                with self.assertRaisesRegex(RuntimeError,"active lot capacity"):verify_disk_replay(st,expected_receipt=r)
            self.l.review(digest(conflict),"FIXTURE_KEEP_FIRST","dismiss",None,"FIXTURE_DUPLICATE_SOURCE",113)
            self.l.void(early.ref,"FIXTURE_CORRECT","FIXTURE_MANUAL_CORRECTION",114)
            extra=[(k,p) for _,k,p,_ in self.l.inspect()[0]][len(es):]
            advanced=st.append(extra,expected_receipt=r)
            with self.assertRaisesRegex(ValueError,"stale"):verify_disk_replay(st,expected_receipt=r)
            self.assertEqual(verify_disk_replay(st,expected_receipt=advanced)["semantic_sha256"],semantic_summary(self.l.state())["semantic_sha256"])
            with sqlite3.connect(auth/RECEIPT_NAME) as db:
                db.execute("UPDATE receipt SET intent=?",(json.dumps({"count":1,"sha256":"a"*64,"nonce":"b"*32}),))
            with self.assertRaisesRegex(ValueError,"pending"):verify_disk_replay(st,expected_receipt=advanced)
    def test_real_multi_position_cold_and_tamper(self):
        with TemporaryDirectory() as d:
            p=Path(d);a=p/'authority';a.mkdir();reg=ProfileRegistry(p/'profiles')
            key=reg.submit(proposal(fixture_answers(),'very_high'));reg.select_fixture(key,1,'FIXTURE_SELECTION')
            with TypedReceiptStore(p/NAME,a/RECEIPT_NAME,create=True) as st:
                l=TypedRiskFixtureLedger(st,expected_receipt=st.receipt());l.init(D(100000))
                for n in range(12):multi_cycle(l,reg,key,n)
                r=l.receipt()
            before=(p.joinpath(NAME).read_bytes(),a.joinpath(RECEIPT_NAME).read_bytes())
            with TypedReceiptStore(p/NAME,a/RECEIPT_NAME) as st:
                got=verify_disk_replay(st,expected_receipt=r)
                with TypedFixtureJournal(p/NAME,receipt=r) as j:
                    want=semantic_summary(j._state)
                self.assertEqual({k:got[k] for k in want},want)
                self.assertEqual(got['snapshot']['nav'],'99961.00')
                self.assertEqual(got['counts']['applied'],60)
                self.assertTrue(got["scratch"]["temp_store_file_requested"])
                self.assertEqual(got["scratch"]["cache_size_kib"],8192)
                self.assertGreater(got["scratch"]["allocated_page_bytes"],0)
                with patch("monstera.typed_disk_semantic_replay.MAX_ACTIVE",1):
                    with self.assertRaisesRegex(RuntimeError,"open action capacity"):verify_disk_replay(st,expected_receipt=r)
                self.assertEqual(before,(p.joinpath(NAME).read_bytes(),a.joinpath(RECEIPT_NAME).read_bytes()))
                with sqlite3.connect(p/NAME) as db:
                    db.execute("DROP TRIGGER events_no_update")
                with self.assertRaisesRegex(ValueError,'append guards'):verify_disk_replay(st,expected_receipt=r)
    def test_advanced_journal_and_changed_body_are_not_adopted(self):
        auth=self.root/'authority';auth.mkdir()
        with TypedReceiptStore(self.root/NAME,auth/RECEIPT_NAME,create=True) as st:
            r=st.append([('fixture_open',{'mode':'FICTIONAL_RECONCILIATION','opening':'1000','at':0})],expected_receipt=st.receipt())
            with TypedFixtureJournal(self.root/NAME,receipt=r) as j:
                advanced=j.append_many([('fixture_clock',{'at':10})],expected_receipt=r)
            with self.assertRaisesRegex(ValueError,'advanced'):verify_disk_replay(st,expected_receipt=r)
            # A stale authority cannot adopt a valid but unexpectedly advanced journal.
            self.assertEqual(st.receipt(),r)
            with sqlite3.connect(auth/RECEIPT_NAME) as db:
                db.execute("UPDATE receipt SET value=?",(json.dumps(advanced),))
            self.assertEqual(verify_disk_replay(st,expected_receipt=advanced)["at"],10)
            with sqlite3.connect(self.root/NAME) as db:
                trigger=db.execute("SELECT sql FROM sqlite_master WHERE name='events_no_update'").fetchone()[0]
                db.execute("DROP TRIGGER events_no_update")
                db.execute("UPDATE events SET body=? WHERE seq=2",('{"at":11}',))
                db.execute(trigger)
            with self.assertRaisesRegex(ValueError,'chain invalid'):verify_disk_replay(st,expected_receipt=advanced)
    def test_unsupported_integration_fails_closed(self):
        st=DiskState()
        try:
            with self.assertRaisesRegex(ValueError,'unsupported'):st.apply('fixture_scale_plan',{})
            with self.assertRaisesRegex(ValueError,'unsupported'):st.apply('fixture_batch',{'integration':{}})
        finally:st.close()
