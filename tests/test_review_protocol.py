import json
import sqlite3
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from monstera.contracts import Horizon,digest
from monstera.review_protocol import (ACTIVE,Case,Primary,Review,Disposition as D,Cycle,
                                      run_fixture,roster,POLICY)
from monstera.journal import Journal

START=datetime(2026,1,5,4,tzinfo=timezone.utc)
SEED=digest("precommit")

def case(i,profile="bheema",h=Horizon.INTRADAY,priority="routine",checks=(True,True,True,True)):
    return Case(profile,f"FIXTURE_{i:03d}",h,"fixture-test",digest((i,profile,h)),START,
                START+timedelta(minutes=10 if h==Horizon.INTRADAY else 120),checks,priority)

def pri(c,kind=D.FINAL,attempt=1,prior=None,at=None):
    return Primary(c.key,c.fingerprint,attempt,prior.fingerprint if prior else None,
                   digest(("primary",c.key,attempt)),kind,at or START+timedelta(minutes=attempt*2-1))

def rev(p,agree=True,at=None):
    return Review(p.case,p.fingerprint,digest(("review",p.case,p.attempt)),agree,
                  at or p.at+timedelta(minutes=1))

def statuses(state):
    return {row["case"]:row for row in state.summary()["results"]}

class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.cycle=Cycle(self.root)

    def finish(self,first=(),second=(),last=()):
        self.cycle.commit("sol-1",first)
        self.cycle.commit("primary-2",second)
        self.cycle.commit("sol-2",last)
        return statuses(self.cycle.state())

    def test_precommit_exact_roster_and_typed_checks(self):
        c=case(0)
        with self.assertRaises(ValueError):self.cycle.begin([c,c],SEED)
        with self.assertRaises(ValueError):replace(c,objective=(1,True,True,True))
        with self.assertRaises(PermissionError):replace(c,target="RELIANCE")
        with self.assertRaises(ValueError):replace(c,profile="vidura")
        with self.assertRaises(ValueError):replace(c,deadline=START+timedelta(minutes=11))
        with self.assertRaises(ValueError):replace(c,priority="arbitrary")
        self.cycle.begin([c],SEED)
        self.cycle.begin([c],SEED)
        for changed in (replace(c,model_version="fixture-new"),replace(c,evidence=digest("other"))):
            with self.assertRaises(ValueError):self.cycle.begin([changed],SEED)
        with self.assertRaises(ValueError):self.cycle.begin([c],digest("change seed"))
        self.assertEqual(self.cycle.state().summary()["phase"],0)

    def test_complete_independent_sampling_each_profile_horizon_pool(self):
        cases=[];ps=[]
        for p in ACTIVE:
            for h in Horizon:
                for i in range(24):
                    c=case(i,p,h)
                    cases.append(c);ps.append(pri(c,D.ROUTINE if i<11 else D.REJECT))
        self.cycle.begin(cases[::-1],SEED)
        self.cycle.commit("primary-1",ps[::-1])
        state=self.cycle.state()
        self.assertEqual(len(state.pool_counts),32)
        self.assertTrue(all(pool["required"]==2 and pool["size"] in (11,13) for pool in state.pool_counts))
        self.assertEqual(len(state.required[1]),64)
        other=Cycle(self.root/"other")
        other.begin(cases,SEED);other.commit("primary-1",ps)
        self.assertEqual(state.required,other.state().required)
        first=[rev(p) for p in ps if p.case in state.required[1]]
        results=self.finish(first)
        self.assertEqual(len(results),384)
        self.assertEqual(sum(r["valid_review"] for r in results.values()),64)
        self.assertFalse(self.cycle.state().summary()["promotion_allowed"])

    def test_mandatory_independent_roster_and_primary_flags(self):
        cs=[case(0,priority="candidate"),case(1,priority="uncertain"),case(2,priority="potential_false_reject"),
            case(3),case(4),case(5),case(6,priority="candidate")]
        ps=[pri(c,k) for c,k in zip(cs,(D.REJECT,D.ROUTINE,D.REJECT,D.FINAL,D.UNCERTAIN,D.FALSE_REJECT))]
        self.cycle.begin(cs,SEED);self.cycle.commit("primary-1",ps)
        state=self.cycle.state()
        self.assertEqual(set(state.required[1]),{c.key for c in cs})
        # Missing primary cannot erase required coverage.
        results=self.finish([rev(p) for p in ps if p.case!=cs[3].key])
        self.assertEqual(results[cs[3].key]["status"],"missing_or_invalid_review")
        self.assertEqual(results[cs[6].key]["status"],"missing_or_invalid_primary")
        self.assertEqual(self.cycle.state().summary()["required_reviews"],7)
        self.assertEqual(self.cycle.state().summary()["valid_reviews"],5)
        self.assertEqual(self.cycle.state().summary()["fixture_reviewed_candidates"],0)

    def test_objective_veto_not_overridden_by_review_or_correction(self):
        c=case(0,checks=(True,False,True,True))
        p=pri(c);r=rev(p,False);q=pri(c,attempt=2,prior=r)
        self.cycle.begin([c],SEED);self.cycle.commit("primary-1",[p])
        out=self.finish([r],[q],[rev(q)])
        self.assertEqual(out[c.key]["status"],"objective_veto")
        self.assertEqual(out[c.key]["objective_vetoes"],["chronology"])
        self.assertEqual(out[c.key]["valid_review"],2)

    def test_exact_correction_and_retry_bound(self):
        cs=[case(i) for i in range(4)]
        ps=[pri(c) for c in cs]
        rs=[rev(p,False) for p in ps]
        self.cycle.begin(cs,SEED);self.cycle.commit("primary-1",ps)
        qs=[pri(c,attempt=2,prior=r) for c,r in zip(cs,rs)]
        # Wrong prior, no correction, corrected agreement, and second disagreement.
        qs[0]=replace(qs[0],prior_review=digest("foreign"))
        out=self.finish(rs,[qs[0],qs[2],qs[3]],[rev(qs[2]),rev(qs[3],False)])
        self.assertEqual(out[cs[0].key]["status"],"missing_or_invalid_correction")
        self.assertEqual(out[cs[0].key]["phase_findings"]["primary-2"],"invalid")
        self.assertEqual(out[cs[0].key]["phase_issues"]["primary-2"],"prior_review_digest_mismatch")
        self.assertEqual(out[cs[1].key]["phase_issues"]["primary-2"],"missing_required_result")
        self.assertEqual(out[cs[1].key]["status"],"missing_or_invalid_correction")
        self.assertEqual(out[cs[2].key]["status"],"fixture_candidate_reviewed")
        self.assertEqual(out[cs[3].key]["status"],"unresolved_after_two_attempts")
        self.assertEqual(self.cycle.state().summary()["required_reviews"],8)
        with self.assertRaises(ValueError):self.cycle.commit("primary-3",[])

    def test_review_first_artifact_or_late_or_foreign_digest_never_passes(self):
        cs=[case(i) for i in range(4)];ps=[pri(c) for c in cs]
        self.cycle.begin(cs,SEED);self.cycle.commit("primary-1",ps)
        rs=[replace(rev(ps[0]),artifact=ps[0].artifact),
            replace(rev(ps[1]),at=START+timedelta(minutes=11)),
            replace(rev(ps[2]),primary_digest=ps[3].fingerprint),
            replace(rev(ps[3]),at=START)]
        out=self.finish(rs)
        self.assertTrue(all(row["status"]=="missing_or_invalid_review" for row in out.values()))
        self.assertTrue(all(row["phase_findings"]["sol-1"]=="invalid" for row in out.values()))
        self.assertEqual(self.cycle.state().summary()["valid_reviews"],0)
        self.assertEqual(out[cs[1].key]["phase_issues"]["sol-1"],"outside_review_deadline")

    def test_primary_late_foreign_case_digest_and_wrong_attempt(self):
        cs=[case(i,priority="candidate") for i in range(4)]
        self.cycle.begin(cs,SEED)
        ps=[replace(pri(cs[0]),at=START+timedelta(minutes=11)),
            replace(pri(cs[1]),case_digest=cs[2].fingerprint),pri(cs[2],attempt=2),
            replace(pri(cs[3]),prior_review=digest("unexpected"))]
        self.cycle.commit("primary-1",ps)
        out=self.finish()
        self.assertTrue(all(row["status"]=="missing_or_invalid_primary" for row in out.values()))
        self.assertTrue(all(row["phase_findings"]["primary-1"]=="invalid" for row in out.values()))
        self.assertEqual(self.cycle.state().summary()["required_reviews"],4)

    def test_wrong_stage_foreign_duplicate_immutable_and_restart(self):
        c=case(0);p=pri(c);r=rev(p)
        self.cycle.begin([c],SEED)
        with self.assertRaises(ValueError):self.cycle.commit("sol-1",[r])
        with self.assertRaises(ValueError):self.cycle.commit("primary-1",[p,p])
        with self.assertRaises(ValueError):self.cycle.commit("primary-1",[pri(case(1))])
        self.cycle.commit("primary-1",[p])
        self.cycle=Cycle(self.root)
        self.assertEqual(self.cycle.state().summary()["fixture_reviewed_candidates"],0)
        self.cycle.commit("primary-1",[p])
        with self.assertRaises(ValueError):self.cycle.commit("primary-1",[replace(p,disposition=D.REJECT)])
        with self.assertRaises(ValueError):self.cycle.commit("sol-1",[rev(pri(case(1)))])
        self.cycle.commit("sol-1",[r])
        with self.assertRaises(ValueError):self.cycle.commit("primary-2",[pri(c,attempt=2,prior=r)])
        self.cycle.commit("primary-2",[]);self.cycle.commit("sol-2",[])
        self.assertEqual(self.cycle.state().summary()["fixture_reviewed_candidates"],1)
        self.cycle.commit("sol-2",[])
        j=Journal(self.cycle.path)
        try:self.assertEqual(j.db.execute("SELECT count(*) FROM journal").fetchone()[0],5)
        finally:j.close()

    def test_correction_cannot_reuse_artifact_or_review_identity(self):
        cs=[case(0),case(1)];ps=[pri(c) for c in cs];rs=[rev(p,False) for p in ps]
        self.cycle.begin(cs,SEED);self.cycle.commit("primary-1",ps)
        q0=replace(pri(cs[0],attempt=2,prior=rs[0]),artifact=ps[0].artifact)
        q1=pri(cs[1],attempt=2,prior=rs[1])
        out=self.finish(rs,[q0,q1],[replace(rev(q1),artifact=rs[1].artifact)])
        self.assertEqual(out[cs[0].key]["status"],"missing_or_invalid_correction")
        self.assertEqual(out[cs[1].key]["status"],"missing_or_invalid_rereview")

    def test_tamper_hash_and_semantic_replay(self):
        c=case(0);self.cycle.begin([c],SEED)
        j=Journal(self.cycle.path)
        try:
            j.append("sol-1",[])  # valid chain, impossible semantic transition
            self.assertTrue(j.verify())
        finally:j.close()
        with self.assertRaises(ValueError):self.cycle.state()
        j=Journal(self.cycle.path)
        try:
            j.db.execute("DROP TRIGGER journal_no_update")
            j.db.execute("UPDATE journal SET payload='{}' WHERE seq=1")
            j.db.commit()
            self.assertFalse(j.verify())
        finally:j.close()
        with self.assertRaises(ValueError):self.cycle.state()

    def test_actual_fixture_fitted_roster_and_idempotent_resume(self):
        a=run_fixture(self.root,1)
        b=run_fixture(self.root,1)
        self.assertEqual(a,b)
        self.assertEqual(a["cases"],64)
        self.assertEqual(a["required_reviews"],a["valid_reviews"])
        self.assertEqual(a["real_approvals"],0)
        self.assertEqual(a["model_calls"],0)
        self.assertEqual(sum(x["status"]=="unresolved_after_two_attempts" for x in a["results"]),16)
        self.assertTrue(a["complete"])
        self.assertFalse((self.root/"paper.sqlite3").exists())

if __name__=="__main__":unittest.main()
