from copy import deepcopy
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
import tempfile,unittest
from unittest.mock import patch
from monstera import budget_governor as m,fresh_risk_binding as fresh,review_protocol as rev,bound_review as bound
from monstera.contracts import digest
from monstera.forecast_research import ACTIVE
from monstera.journal import Journal
from monstera.ledger import rows

class BudgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.up=fresh.run(Path(cls.tmp.name)/"native")
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def execute(self,variant="complete",review_variant="agree"):
        return m.execute(m.plan_for(self.up,variant,review_variant))
    def test_full_native_coverage_and_no_permission(self):
        r=self.execute()
        self.assertEqual(r["required_work_count"],8);self.assertEqual(r["valid_work_count"],8)
        self.assertTrue(r["coverage_complete"]);self.assertEqual(r["budget"]["actual_model_calls"],0)
        self.assertEqual(r["budget"]["shared"]["consumed_fixture"],{"input_tokens":5040,"output_tokens":2520,"compute_ms":1400})
        self.assertIsNone(r["budget"]["actual_bill"])
        self.assertTrue(all(not x["preview_allowed"] for x in r["role_binding"]["role_results"]))
        self.assertEqual(r["readiness"],"NOT_READY")
    def test_caps_preserve_denied_mandatory_review(self):
        for v,reason in (("profile-review-cap","profile_cap"),("shared-review-cap","shared_cap")):
            with self.subTest(v=v):
                with patch.object(bound,"stage_records",wraps=bound.stage_records) as role:
                    r=self.execute(v)
                b=r["budget"];self.assertFalse(r["coverage_complete"]);self.assertGreater(r["missing_required_work"],0)
                self.assertEqual(r["required_work_count"],8)
                denied=[w for w in b["work"] if w["reason"]==reason]
                self.assertTrue(denied)
                invoked=[call.args[3] for call in role.call_args_list if call.args[2]=="sol-1"]
                self.assertTrue(invoked)
                for w in denied:
                    if w["work"]["stage"]=="sol-1":self.assertTrue(all(w["work"]["case"] not in ids for ids in invoked))
                for s in [b["shared"],*b["profiles"].values()]:
                    self.assertTrue((m.Units.parse(s["consumed_fixture"])+m.Units.parse(s["held_fixture"])).fits(m.Units.parse(s["cap_fixture"])))
    def test_unknown_overrun_underreport_stale(self):
        for v,status in (("unknown-usage","unknown"),("overrun","overrun_quarantine"),("underreported","meter_mismatch_quarantine"),("stale","deferred")):
            with self.subTest(v=v):
                r=self.execute(v);b=r["budget"]
                self.assertFalse(r["coverage_complete"]);self.assertTrue(any(w["status"]==status for w in b["work"]))
                if v in ("overrun","underreported"):self.assertTrue(b["quarantined"])
                if v!="stale":self.assertGreater(b["shared"]["held_fixture"]["input_tokens"],0)
                else:self.assertEqual(b["shared"]["consumed_fixture"]["input_tokens"],0)
    def test_two_attempts_consume_separately(self):
        r=self.execute("complete","corrected-agree")
        self.assertEqual(r["required_work_count"],10);self.assertTrue(r["coverage_complete"])
        self.assertEqual(r["valid_work_count"],10);self.assertEqual(r["readiness"],"NOT_READY")
        self.assertNotEqual(r["budget"]["shared"]["consumed_fixture"],self.execute()["budget"]["shared"]["consumed_fixture"])
    def test_cross_profile_duplicate_foreign_receipt(self):
        role=bound.prepare(self.up,"agree");state=rev.State(role["role_roster"]);c=next(iter(state.cases.values()))
        caps,shared=m.budget_caps("complete")
        g=m.Governor(caps,shared,state.cases)
        w=m.Work(c.profile,c.key,c.fingerprint,c.model_version,"primary-1",c.evidence,m.CEIL["primary"],c.issued,c.deadline)
        t=c.issued+timedelta(seconds=1)
        with self.assertRaises(ValueError):g.reserve(replace(w,profile=next(p for p in ACTIVE if p!=c.profile)),t)
        self.assertTrue(g.reserve(w,t))
        with self.assertRaises(ValueError):g.reserve(replace(w,prerequisite=digest("changed")),t)
        self.assertTrue(g.start(w,t))
        with self.assertRaises(ValueError):g.finish(w,t,m.USED["primary"],digest("result"),digest("foreign"))
        g.unknown(w,t)
        with self.assertRaises(ValueError):g.start(w,t)
        self.assertEqual(g.summary()["shared"]["held_fixture"],rev.plain(w.ceiling))
        with self.assertRaises(ValueError):m.Units(-1,0,0)
        with self.assertRaises(ValueError):m.Units(True,0,0)
    def test_required_pools_are_separate_constructed_fixture(self):
        role=bound.prepare(self.up,"agree");native=rev.State(role["role_roster"]);c=next(iter(native.cases.values()))
        cases=[];initial=[]
        for k,disp in enumerate((rev.Disposition.ROUTINE,)*11+(rev.Disposition.REJECT,)*11+(rev.Disposition.FINAL,)):
            case=rev.Case(c.profile,"FIXTURE_POOL"+str(k),c.horizon,"fixture-pool",digest(("qa",k)),c.issued,c.deadline,(True,True,True,True),
                          "candidate" if disp==rev.Disposition.FINAL else "routine")
            cases.append(case);initial.append(rev.Primary(case.key,case.fingerprint,1,None,digest(("qa-primary",k)),disp,c.issued))
        state=rev.State(rev.roster(cases,digest("separate QA")))
        state.advance("primary-1",[rev.plain(x) for x in sorted(initial,key=lambda x:x.case)])
        self.assertEqual(len(state.required[1]),5)
        self.assertEqual(sorted(q["required"] for q in state.pool_counts),[2,2])
    def test_journal_resume_and_tampering(self):
        with tempfile.TemporaryDirectory() as d,patch.object(fresh,"run",return_value=self.up):
            orig=bound.stage_records
            def fail(plan,state,stage,allowed=None):
                if stage=="sol-1":raise RuntimeError("interrupted")
                return orig(plan,state,stage,allowed)
            with patch.object(bound,"stage_records",side_effect=fail):
                with self.assertRaises(RuntimeError):m.run(d)
            j=Journal(Path(d)/"budget-governor.sqlite3")
            try:self.assertEqual(rows(j)[-1][1],"start")
            finally:j.close()
            with self.assertRaises(ValueError):m.run(d,"status")
            self.assertEqual(m.run(d),m.run(d,"status"))
            with self.assertRaises(ValueError):m.run(d,variant="profile-review-cap")
            p=m.plan_for(self.up,"complete","agree");p["shared_cap"]["input_tokens"]+=1
            with self.assertRaisesRegex(ValueError,"changed resource ceilings"):m.execute(p)

if __name__=="__main__":unittest.main()
