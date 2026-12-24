from dataclasses import replace
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
import json, subprocess, sys, sqlite3, unittest

from monstera.contracts import Horizon,digest
from monstera.trader_risk import ProfileRegistry,proposal,fixture_answers
from monstera.central_risk import Intent,Observation,FIXTURE_VERSIONS
from monstera.reconciliation import Ledger,Fill,run_fixture,MODE
from monstera.journal import Journal

class ReconciliationTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.reg=ProfileRegistry(self.root/"profiles")
        p=proposal(fixture_answers(),"very_high")
        self.key=self.reg.submit(p);self.reg.select_fixture(self.key,1,"FIXTURE_SELECTION")
        self.l=Ledger(self.root);self.l.init(D(1000))

    def batch(self,at=100,ref="FIXTURE_INTENT",direction="increase",lot_id=None,value=D(40),quote=D(10),stress=False):
        pool=self.l.state().snapshot()["pool"]
        obs=Observation(at,digest(pool),True,True,D(".08") if stress else D(".01"),D(1),D(".95"))
        i=Intent(ref,"FIXTURE_A",1,Horizon.SWING,"FIXTURE_X","FIXTURE_SEC","FIXTURE_GROUP",D(50000),
            direction,value,D(2) if direction=="increase" else D(0),self.key,
            FIXTURE_VERSIONS[("FIXTURE_A",1,Horizon.SWING)],digest(obs),at+40,lot_id)
        return self.l.batch(self.reg,obs,at+1,(i,),{} if stress and direction=="increase" else {i.symbol:quote})

    def f(self,a,ref="FIXTURE_FILL",n=2,price=D(10),fee=D(".10"),executed=103,action_ref=True):
        i=a.intent
        return Fill(ref,a.ref if action_ref else None,i.symbol,i.strategy,i.version,i.horizon,i.direction,n,price,fee,executed)

    def test_open_and_accept_no_assumed_fill(self):
        a,=self.batch();self.l.disposition(a.ref,"accepted",102)
        s=self.l.status();self.assertEqual(s["accounting"]["cash"],1000)
        self.assertEqual(s["model_actions"][0]["status"],"accepted")
        self.assertEqual(s["confirmed_fictional_fills"],[])
        self.assertEqual(s["orders"],[]);self.assertFalse(s["live_approved"])
        self.assertTrue(s["fixture_new_risk_blocked"])

    def test_partial_delayed_duplicate_restart(self):
        a,=self.batch();f=self.f(a)
        self.assertTrue(self.l.import_fill(f,200))
        before=self.l.path.read_bytes()
        self.assertFalse(self.l.import_fill(f,201))
        self.assertEqual(before,self.l.path.read_bytes())
        s=Ledger(self.root).status()
        self.assertEqual(s["accounting"]["cash"],D("979.90"))
        self.assertEqual(s["model_actions"][0]["status"],"partial_expired")
        self.assertEqual(s["accounting"]["holdings"][0]["quantity"],2)
        self.assertEqual(s["accounting"]["nav"],D("999.90"))
        self.assertEqual(s["import_count"],1)

    def test_split_fills_out_of_order(self):
        a,=self.batch()
        self.l.import_fill(self.f(a,"FIXTURE_LATE",2,executed=106),110)
        self.l.import_fill(self.f(a,"FIXTURE_EARLY",2,executed=103),111)
        s=self.l.status()
        self.assertEqual(s["model_actions"][0]["status"],"filled")
        self.assertEqual(s["accounting"]["cash"],D("959.80"))
        self.assertEqual(len(s["accounting"]["holdings"]),2)
        self.assertEqual(s["accounting"]["fees"],D(".20"))

    def test_expiry_without_fill_and_old_accept_blocked(self):
        a,=self.batch();self.l.advance_clock(150)
        self.assertEqual(self.l.status()["model_actions"][0]["status"],"expired")
        with self.assertRaises(ValueError):self.l.disposition(a.ref,"accepted",151)
        self.l.disposition(a.ref,"missed",152)
        self.assertEqual(self.l.status()["model_actions"][0]["status"],"missed")
        # Late imported evidence from within historical execution window is allowed;
        # the expired signal itself remains non-actionable.
        self.l.import_fill(self.f(a),200)
        self.assertEqual(self.l.status()["model_actions"][0]["status"],"partial_missed")

    def test_skipped_action_cannot_match(self):
        a,=self.batch();self.l.disposition(a.ref,"skipped",102)
        self.l.import_fill(self.f(a),105)
        s=self.l.status();self.assertEqual(s["model_actions"][0]["status"],"skipped")
        self.assertEqual(s["exceptions"]["FIXTURE_FILL"]["kind"],"action_skipped")
        self.assertEqual(s["accounting"]["cash"],1000)

    def test_unmatched_import_explicit_match(self):
        a,=self.batch();f=self.f(a,action_ref=False)
        self.l.import_fill(f,105)
        self.assertEqual(self.l.status()["exceptions"][f.ref]["kind"],"unmatched_action")
        self.l.review(f.ref,"FIXTURE_MATCH","match",a.ref,"FIXTURE_REVIEWED_EXCEPTION",106)
        s=self.l.status();self.assertEqual(s["exceptions"],{})
        self.assertEqual(s["confirmed_fictional_fills"][0]["action_ref"],a.ref)
        self.assertEqual(s["model_actions"][0]["confirmed_quantity"],2)

    def test_duplicate_identity_conflict_not_applied_and_review(self):
        a,=self.batch();f=self.f(a)
        self.l.import_fill(f,105)
        conflict=replace(f,quantity=3)
        self.l.import_fill(conflict,106);self.assertFalse(self.l.import_fill(conflict,107))
        s=self.l.status();self.assertEqual(s["accounting"]["cash"],D("979.90"))
        key=digest(conflict);self.assertEqual(s["exceptions"][key]["kind"],"conflicting_fill_identity")
        with self.assertRaises(ValueError):self.l.review(key,"FIXTURE_BAD","match",a.ref,"FIXTURE_REVIEWED_EXCEPTION",108)
        self.l.review(key,"FIXTURE_KEEP_FIRST","dismiss",None,"FIXTURE_DUPLICATE_SOURCE",108)
        self.assertFalse(self.l.import_fill(conflict,109));self.assertEqual(self.l.status()["exceptions"],{})

    def test_quantity_and_price_exceptions_and_no_new_risk(self):
        a,=self.batch()
        self.l.import_fill(self.f(a,n=5),105)
        self.l.import_fill(self.f(a,"FIXTURE_WRONG_PRICE",price=D(11)),106)
        self.l.advance_clock(150)
        s=self.l.status();self.assertEqual(s["accounting"]["cash"],1000)
        self.assertEqual(s["exceptions"]["FIXTURE_FILL"]["kind"],"quantity_exceeds_action")
        self.assertEqual(s["exceptions"]["FIXTURE_WRONG_PRICE"]["kind"],"price_differs_from_fixture_quote")
        with self.assertRaises(PermissionError):self.batch(151,"FIXTURE_NEW")

    def test_new_signal_requires_new_reference_and_no_open_actions(self):
        a,=self.batch()
        with self.assertRaises(PermissionError):self.batch(105,"FIXTURE_NEXT")
        self.l.disposition(a.ref,"skipped",106)
        with self.assertRaises(ValueError):self.batch(107)
        self.assertTrue(self.batch(108,"FIXTURE_NEXT"))

    def test_future_fill_and_pre_action_fill(self):
        a,=self.batch()
        with self.assertRaises(ValueError):self.l.import_fill(self.f(a,executed=110),109)
        self.l.import_fill(self.f(a,executed=99),110)
        self.assertEqual(self.l.status()["exceptions"]["FIXTURE_FILL"]["kind"],"execution_outside_action_window")

    def test_sell_attributed_lot_partial_fee_and_nav(self):
        a,=self.batch();f=self.f(a,n=4,fee=D(".11"))
        self.l.import_fill(f,105)
        a2,=self.batch(110,"FIXTURE_REDUCE","reduce",f.ref,D(20),D(11))
        self.l.import_fill(self.f(a2,"FIXTURE_EXIT",1,D(11),D(".05"),112),115)
        s=self.l.status()["accounting"]
        self.assertEqual(s["cash"],D("970.84"))
        self.assertEqual(s["holdings"][0]["quantity"],3)
        self.assertEqual(s["holdings"][0]["basis"],D("30.09"))
        self.assertEqual(s["realized"],D(".93"))
        self.assertEqual(s["unrealized"],D("-.09"))
        self.assertEqual(s["nav"],D("1000.84"))
        self.assertEqual(s["fees"],D(".16"))
        attr=s["attribution"]["FIXTURE_A:v1:swing"]
        self.assertEqual((attr["realized"],attr["fees"],attr["unrealized"]),(D(".93"),D(".16"),D("-.09")))

    def test_void_audited_and_conservation(self):
        a,=self.batch();f=self.f(a)
        self.l.import_fill(f,105);self.l.void(f.ref,"FIXTURE_VOID","FIXTURE_MANUAL_CORRECTION",106)
        self.assertFalse(self.l.void(f.ref,"FIXTURE_VOID","FIXTURE_MANUAL_CORRECTION",106))
        s=self.l.status();self.assertEqual(s["accounting"]["cash"],1000)
        self.assertEqual(s["voided"],[f.ref]);self.assertEqual(s["import_count"],1)
        self.assertEqual(s["review_history"][0]["event"]["reason"],"FIXTURE_MANUAL_CORRECTION")
        self.assertFalse(self.l.import_fill(f,107))
        j=Journal(self.l.path)
        try:self.assertEqual(j.db.execute("SELECT count(*) FROM journal WHERE kind='fixture_void'").fetchone()[0],1)
        finally:j.close()

    def test_void_buy_cannot_break_dependent_sell(self):
        a,=self.batch();f=self.f(a,n=4)
        self.l.import_fill(f,105)
        a2,=self.batch(110,"FIXTURE_REDUCE","reduce",f.ref,D(20),D(10))
        self.l.import_fill(self.f(a2,"FIXTURE_EXIT",2,D(10),D(".05"),112),115)
        with self.assertRaises(ValueError):self.l.void(f.ref,"FIXTURE_VOID","FIXTURE_MANUAL_CORRECTION",116)
        self.l.void("FIXTURE_EXIT","FIXTURE_VOID_EXIT","FIXTURE_MANUAL_CORRECTION",116)
        self.l.void(f.ref,"FIXTURE_VOID_BUY","FIXTURE_MANUAL_CORRECTION",117)
        self.assertEqual(self.l.status()["accounting"]["cash"],1000)

    def test_cash_deficit_remains_exception(self):
        a,=self.batch()
        self.l.import_fill(self.f(a,fee=D(1000)),105)
        self.assertEqual(self.l.status()["exceptions"]["FIXTURE_FILL"]["kind"],"accounting_discrepancy")
        self.assertEqual(self.l.status()["accounting"]["cash"],1000)

    def test_crisis_state_persists_even_without_accepted_action(self):
        self.assertEqual(self.batch(stress=True),())
        self.assertEqual(Ledger(self.root).status()["crisis"].phase,"paused")
        self.l=Ledger(self.root)
        pool=self.l.state().snapshot()["pool"]
        obs=Observation(110,digest(pool),True,True,D(".01"),D(1),D(".95"))
        self.l.batch(self.reg,obs,111,(),{})
        self.assertEqual(self.l.status()["crisis"].phase,"review")

    def test_status_requires_fresh_observation_after_restart(self):
        self.assertIn("fresh_observation_required",self.l.status()["fixture_gate_reasons"])
        a,=self.batch()
        self.l.disposition(a.ref,"skipped",102)
        self.assertFalse(self.l.status()["fixture_new_risk_blocked"])
        self.l.advance_clock(170)
        s=Ledger(self.root).status()
        self.assertTrue(s["fixture_new_risk_blocked"])
        self.assertIn("fresh_observation_required",s["fixture_gate_reasons"])
        self.assertGreater(s["event_count"],0)
        self.assertEqual(len(s["journal_head"]),64)

    def test_tamper_replay_and_monotonic_clock(self):
        self.batch()
        with self.assertRaises(ValueError):self.l.advance_clock(99)
        db=sqlite3.connect(self.l.path)
        try:
            with self.assertRaises(sqlite3.DatabaseError):db.execute("UPDATE journal SET kind='bad' WHERE seq=2")
            db.rollback()
            db.execute("DROP TRIGGER journal_no_update")
            db.execute("UPDATE journal SET payload='{}' WHERE seq=2")
            db.commit()
        finally:db.close()
        with self.assertRaises(ValueError):self.l.status()

    def test_no_actual_identifiers_no_real_ledger_access(self):
        a,=self.batch()
        with self.assertRaises(ValueError):replace(self.f(a),symbol="RELIANCE")
        with self.assertRaises(ValueError):replace(self.f(a),direction="short")
        self.assertFalse((self.root/"actual.sqlite3").exists())

    def test_cli_reopen_same_status(self):
        root=self.root/"cli"
        a=json.loads(subprocess.check_output([sys.executable,"-m","monstera.cli","reconciliation-fixture","--state-dir",str(root)]))
        b=json.loads(subprocess.check_output([sys.executable,"-m","monstera.cli","reconciliation-status","--state-dir",str(root)]))
        self.assertEqual(a,b);self.assertEqual(a["mode"],MODE)
        self.assertEqual(a["accounting"]["cash"],"979.90")
