"""Compose the sealed fresh fictional/risk binding with mandatory role doubles.

No actual provider calls, review approval, notices or promotion. Each audit
uses its own upstream journal and immutable review phases; status rederives
all stages. Role agreement is distinct from objective eligibility.
"""
from datetime import datetime,timedelta
from pathlib import Path
import argparse
from . import fresh_risk_binding as fresh, review_protocol as rev, calibration_gate as cal
from .contracts import Horizon,canonical,digest
from .forecast_research import ACTIVE
from .ledger import rows,append
from .journal import Journal
from .runner import lease

SCHEMA="bound-fictional-role-review-v1"
REVIEW_VARIANTS=("agree","missing-primary","wrong-case","missing-review","wrong-primary",
                 "late-review","disagree","corrected-agree","late-correction","changed-correction")
UPSTREAM_VARIANTS=fresh.VARIANTS
FIRST=ACTIVE[0]


def prepare(upstream,variant):
    """Only called with output from exact replay of fresh risk entry point."""
    if variant not in REVIEW_VARIANTS:raise ValueError("unknown review variant")
    spec=upstream["spec"];fset=upstream["fresh"];report=upstream["report"]
    if (spec!=fresh.precommit(spec["variant"]) or fset["spec_digest"]!=digest(spec)
        or report["fresh_digest"]!=digest(fset)
        or report["historical_bound_digest"]!=fset["historical_bound_digest"]
        or report["actual_data"] is not False or report["promotion_allowed"] is not False
        or report["preview_allowed"] is not False or report["independent_review"] is not False):
        raise ValueError("foreign upstream binding")
    ff=fset["candidates"];rr=report["risk_bindings"]
    expected=[tuple(x) for x in spec["expected"]]
    if ([(r["identity"]["profile"],r["identity"]["target"],r["identity"]["horizon"]) for r in ff]!=expected
        or len(rr)!=len(expected)
        or [(r["profile"],r["target"],r["horizon"]) for r in report["other_horizons"]]
           !=[tuple(x) for x in spec["blocked"]]
        or any(r["status"]!="blocked_no_composed_fold" for r in report["other_horizons"])):
        raise ValueError("incomplete upstream roster")
    cases=[];links={}
    for record,risk in zip(ff,rr,strict=True):
        f,plan=fresh.parse_fresh(spec,record)
        i=record["identity"];p=risk["proof"]
        if (risk["binding_id"]!=digest(p) or p["fresh_id"]!=record["id"] or p["identity"]!=i
            or p["evaluated_at"]!=spec["evaluation_at"]
            or p["risk_report_digest"]!=(digest(risk["risk_report"]) if risk["risk_report"] is not None else None)
            or p["capacity_digest"]!=(digest(risk["capacity"]) if risk["capacity"] is not None else None)
            or p["capacity_candidate_digest"]!=(digest(risk["candidate"]) if risk["candidate"] is not None else None)
            or p["capacity_digest"]!=spec["expected_capacity"][f.profile]
            or i["historical_bound_digest"]!=fset["historical_bound_digest"]):
            raise ValueError("foreign candidate/risk proof")
        actual_risk=risk["risk_report"]
        if actual_risk is not None and (actual_risk["state_digest"]!=p["capacity_digest"] or
            actual_risk["candidate_details"][0]["plan_digest"]!=i["plan_digest"]):
            raise ValueError("foreign capacity calculation")
        arithmetic=bool(actual_risk and actual_risk["passed"])
        if risk["arithmetic_passed"] is not arithmetic or risk["readiness"]!="NOT_READY" or risk["preview_allowed"] is not False or risk["promotion_allowed"] is not False:
            raise ValueError("rewritten capacity disposition")
        evaluated=datetime.fromisoformat(p["evaluated_at"])
        # Source means exact sealed fictional source binding, not live licensing.
        source=all(isinstance(i[k],str) and len(i[k])==64 for k in ("source_digest","prefix_digest","snapshot_digest","fit_digest"))
        chronology=(f.issued<=evaluated<plan.expiry<f.maturity and record["current_outcome_observed"] is False)
        quality=(record["historical_matched"]>=cal.MIN_MATCHED and record["quality_gate"] is True and record["monitor_permits"] is True)
        proof={"fresh_id":record["id"],"forecast_digest":i["forecast_digest"],"source_digest":i["source_digest"],
            "prefix_digest":i["prefix_digest"],"snapshot_digest":i["snapshot_digest"],"model_version":f.model_version,
            "fit_digest":i["fit_digest"],"plan_digest":i["plan_digest"],"own_monitor_digest":i["own_monitor_digest"],
            "historical_assessment_digest":i["historical_assessment_digest"],"risk_binding_id":risk["binding_id"],
            "risk_proof_digest":digest(p),"risk_report_digest":p["risk_report_digest"],
            "capacity_digest":p["capacity_digest"],"risk_evaluated_at":p["evaluated_at"]}
        c=rev.Case(f.profile,f.target,Horizon(i["horizon"]),f.model_version,digest(proof),f.issued,plan.expiry,
                   (source,chronology,quality,arithmetic),"candidate")
        cases.append(c);links[c.key]={"proof":proof,"case_fingerprint":c.fingerprint,
            "upstream_vetoes":risk["vetoes"],"evaluated":p["evaluated_at"]}
    return rev.plain({"schema":SCHEMA,"variant":variant,"upstream_variant":spec["variant"],
        "upstream_spec_digest":digest(spec),"fresh_digest":digest(fset),"risk_digest":digest(report),
        "role_roster":rev.roster(cases,digest((SCHEMA,digest(spec),variant))),"links":links,
        "other_horizons":report["other_horizons"],"actual_data":False,"real_approval":False})


def stage_records(plan,state,stage,allowed=None):
    """Deterministic fixture records; no real independent reasoning claimed."""
    variant=plan["variant"]
    attempt=int(stage[-1]);out=[]
    if allowed is not None and not set(allowed)<=set(state.cases):
        raise ValueError("foreign permitted role case")
    def permitted(k):return allowed is None or k in allowed
    if stage=="primary-1":
        for k,c in state.cases.items():
            if not permitted(k):continue
            affected=c.profile==FIRST
            if affected and variant=="missing-primary":continue
            at=datetime.fromisoformat(plan["links"][k]["evaluated"])+timedelta(seconds=30)
            fp=digest(("foreign",c.fingerprint)) if affected and variant=="wrong-case" else c.fingerprint
            out.append(rev.Primary(k,fp,1,None,digest(("fixture-luna",c.fingerprint,1)),
                                   rev.Disposition.FINAL,at))
    elif stage=="sol-1":
        for k in state.required[1]:
            if not permitted(k) or k not in state.p[1]:continue
            p=state.p[1][k];c=state.cases[k];affected=c.profile==FIRST
            if affected and variant=="missing-review":continue
            at=c.deadline+timedelta(seconds=1) if affected and variant=="late-review" else p.at+timedelta(seconds=30)
            fp=digest(("wrong-primary",p.fingerprint)) if affected and variant=="wrong-primary" else p.fingerprint
            agree=not(affected and variant in ("disagree","corrected-agree","late-correction","changed-correction"))
            out.append(rev.Review(k,fp,digest(("fixture-sol",c.fingerprint,p.fingerprint,1)),agree,at))
    elif stage=="primary-2":
        for k,r in state.r[1].items():
            if not permitted(k) or r.agree:continue
            c=state.cases[k];affected=c.profile==FIRST
            at=c.deadline+timedelta(seconds=1) if affected and variant=="late-correction" else r.at+timedelta(seconds=30)
            fp=digest(("changed-model-plan",c.fingerprint)) if affected and variant=="changed-correction" else c.fingerprint
            out.append(rev.Primary(k,fp,2,r.fingerprint,digest(("fixture-luna",c.fingerprint,r.fingerprint,2)),
                                   rev.Disposition.FINAL,at))
    elif stage=="sol-2":
        for k in state.required[2]:
            if not permitted(k) or k not in state.p[2]:continue
            p=state.p[2][k];c=state.cases[k]
            out.append(rev.Review(k,p.fingerprint,digest(("fixture-sol",c.fingerprint,p.fingerprint,2)),
                                  variant=="corrected-agree",p.at+timedelta(seconds=30)))
    else:raise ValueError("invalid phase")
    return [rev.plain(x) for x in sorted(out,key=lambda x:x.case)]


def summarize(plan,state):
    if len(state.history)!=len(rev.STAGES):raise ValueError("incomplete review phases")
    report=state.summary();results=[]
    for row in report["results"]:
        k=row["case"];p1=state.p[1].get(k);r1=state.r[1].get(k)
        p2=state.p[2].get(k);r2=state.r[2].get(k)
        if p1 is None:outcome="missing_or_invalid_primary"
        elif r1 is None:outcome="missing_or_invalid_review"
        elif r1.agree:outcome="fixture_agreed"
        elif p2 is None:outcome="missing_or_invalid_correction"
        elif r2 is None:outcome="missing_or_invalid_rereview"
        elif r2.agree:outcome="fixture_corrected_agreed"
        else:outcome="unresolved_after_two_attempts"
        agreed=outcome in ("fixture_agreed","fixture_corrected_agreed")
        vetoes=set(plan["links"][k]["upstream_vetoes"])
        # A fictional agreement can establish role-protocol coverage only.
        vetoes.add("real_independent_review_unavailable")
        if not agreed:vetoes.add("fixture_role_agreement_missing")
        results.append({**row,"review_outcome":outcome,"fixture_role_agreed":agreed,
            "evidence":plan["links"][k]["proof"],"case_fingerprint":state.cases[k].fingerprint,
            "primary1_digest":p1.fingerprint if p1 else None,"review1_digest":r1.fingerprint if r1 else None,
            "primary2_digest":p2.fingerprint if p2 else None,"review2_digest":r2.fingerprint if r2 else None,
            "vetoes":sorted(vetoes),"readiness":"NOT_READY","preview_allowed":False,"promotion_allowed":False})
    return rev.plain({"schema":SCHEMA,"plan_digest":digest(plan),"role_summary":report,
        "role_results":results,"other_horizons":plan["other_horizons"],"actual_data":False,"model_calls":0,
        "real_approvals":0,"readiness":"NOT_READY","preview_allowed":False,"promotion_allowed":False})


def run(root,phase="audit",variant="agree",upstream_variant="complete"):
    root=Path(root)
    if phase not in ("audit","status") or root.is_symlink() or variant not in REVIEW_VARIANTS or upstream_variant not in UPSTREAM_VARIANTS:
        raise ValueError("invalid bound review run")
    root.mkdir(parents=True,exist_ok=True);db=root/"bound-review.sqlite3"
    with lease(root/"bound-review.lock"):
        if any(x.name not in {db.name,"bound-review.lock","upstream"} or x.is_symlink() for x in root.iterdir()):
            raise ValueError("foreign bound review state")
        if phase=="status" and not db.exists():raise ValueError("no sealed review journal")
        # Existing upstream journal replays the exact PR38 chain; only newly
        # created subdirectory is used, never mutate an existing PR38 run.
        upstream=fresh.run(root/"upstream",phase,upstream_variant)
        plan=prepare(upstream,variant);j=Journal(db)
        try:
            old=rows(j)
            if len(old)>6 or phase=="status" and len(old)!=6:raise ValueError("incomplete or foreign bound review state")
            def seal(i,kind,payload):
                nonlocal old
                if len(old)==i:append(j,kind,payload,old);old=rows(j)
                elif old[i][1:3]!=(kind,payload):raise ValueError("changed sealed role evidence")
            seal(0,"review_plan",plan);state=rev.State(plan["role_roster"])
            for n,stage in enumerate(rev.STAGES,1):
                records=stage_records(plan,state,stage)
                seal(n,stage,records);state.advance(stage,records)
            report=summarize(plan,state);seal(5,"review_bound",report)
            return {"plan":plan,"report":report}
        finally:j.close()


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--state-dir",required=True)
    ap.add_argument("--phase",choices=("audit","status"),default="audit")
    ap.add_argument("--variant",choices=REVIEW_VARIANTS,default="agree")
    ap.add_argument("--upstream-variant",choices=UPSTREAM_VARIANTS,default="complete")
    a=ap.parse_args()
    print(canonical(run(a.state_dir,a.phase,a.variant,a.upstream_variant)))
