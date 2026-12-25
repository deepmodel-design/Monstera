"""Exact budget-governed role records -> restart guard -> read-only report.

The budget journal is the source of submitted role records, including omissions.
No missing role is reconstructed; no unmetered role outcome is accepted.
All native candidates remain NOT_READY; zero notices. No actual transport,
AI calls, spend or orders. This is the immutable report contract for a viewer.
"""
from pathlib import Path
import argparse
from . import budget_governor as budget,bound_review as bound,review_protocol as rev,restart_binding as restart
from .contracts import canonical,digest
from .forecast_research import ACTIVE
from .journal import Journal
from .ledger import rows,append
from .runner import lease

SCHEMA="governed-native-fixture-report-v1"


def read_budget_stages(root,source):
    root=Path(root);db=root/"budget-governor.sqlite3"
    if not db.is_file() or db.is_symlink():raise ValueError("sealed budget journal unavailable")
    with lease(root/"budget-governor.lock"):
        j=Journal(db)
        try:
            old=rows(j)
            if not old or old[0][1:3]!=("plan",source["plan"]) or old[-1][1:3]!=("summary",source["report"]):
                raise ValueError("budget journal differs from replayed source")
            stages=[row[2] for row in old if row[1]=="role_stage"]
            if len(stages)!=len(rev.STAGES):raise ValueError("incomplete role stage journal")
            return stages
        finally:j.close()


def restore_metered_roles(source,stages):
    """Replay only the actual admitted typed role records in the budget journal."""
    bp=source["plan"];br=source["report"]
    if (bp["schema"]!=budget.SCHEMA or br["schema"]!=budget.SCHEMA or br["plan_digest"]!=digest(bp)
        or bp["actual_data"] is not False or br["actual_data"] is not False
        or br["actual_model_calls"]!=0 or br["preview_allowed"] is not False
        or br["promotion_allowed"] is not False or br["readiness"]!="NOT_READY"
        or br["budget"]["actual_bill"] is not None or br["budget"]["monetary_authorization"] is not False):
        raise ValueError("foreign fixture budget report")
    role_plan=bp["role_plan"];s=rev.State(role_plan["role_roster"])
    if len(s.cases)!=len(ACTIVE) or {c.profile for c in s.cases.values()}!=set(ACTIVE):
        raise ValueError("missing native candidate roster")
    if type(stages) is not list or len(stages)!=len(rev.STAGES) or len(br["coverage"])!=len(rev.STAGES):
        raise ValueError("incomplete role evidence")
    work={}
    for w in br["budget"]["work"]:
        q=w["work"];k=q["case"];st=q["stage"]
        if (k,st) in work or k not in s.cases or st not in rev.STAGES:raise ValueError("foreign or duplicate resource work")
        c=s.cases[k]
        if (q["profile"],q["case_digest"],q["model_version"],q["issued"],q["deadline"])!=(
                c.profile,c.fingerprint,c.model_version,c.issued.isoformat(),c.deadline.isoformat()):
            raise ValueError("foreign metered role identity")
        # Parse typed request to verify ceiling, deadline and exact work digest.
        typed=budget.Work(q["profile"],k,q["case_digest"],q["model_version"],st,q["prerequisite"],
            budget.Units.parse(q["ceiling"]),rev.time_value(q["issued"]),rev.time_value(q["deadline"]))
        if w["id"]!=typed.id:raise ValueError("changed resource work fingerprint")
        work[k,st]=w
    seen=set()
    for stage,event,stored in zip(rev.STAGES,stages,br["coverage"],strict=True):
        if set(event)!={"coverage","records"} or event["coverage"]!=stored or stored["stage"]!=stage:
            raise ValueError("resource coverage differs from journal")
        attempt=int(stage[-1]);primary=stage.startswith("primary")
        if stage=="primary-1":expected=set(s.cases)
        elif stage=="primary-2":expected={k for k,r in s.r[1].items() if not r.agree}
        else:expected=set(s.required[attempt])
        if stored["required"]!=sorted(expected):raise ValueError("changed mandatory roster")
        records=event["records"];by={r["case"]:r for r in records}
        if len(by)!=len(records) or not set(by)<=expected or stored["submitted"]!=sorted(by):
            raise ValueError("foreign or omitted submitted work")
        for k in expected:
            w=work.get((k,stage))
            if w is None:raise ValueError("required role work not accounted for")
            seen.add((k,stage));q=w["work"];c=s.cases[k]
            if stage=="primary-1":dep=c.evidence
            elif primary:
                prev=s.r[1].get(k);dep=prev.fingerprint if prev else None
            else:
                prev=s.p[attempt].get(k);dep=prev.fingerprint if prev else None
            if q["prerequisite"]!=(dep or digest(("missing-prerequisite",c.fingerprint,stage))):
                raise ValueError("changed role prerequisite")
            if k in by:
                if w["status"]!="consumed" or w["result_digest"]!=digest(by[k]) or w["used"]!=rev.plain(budget.USED[stage.split("-")[0]]):
                    raise ValueError("unmetered or changed submitted role")
            elif w["status"]=="consumed":
                raise ValueError("metered role result omitted")
        s.advance(stage,records)
        valid=s.p[attempt] if primary else s.r[attempt]
        if (stored["valid"]!=sorted(valid) or stored["missing_or_invalid"]!=sorted(expected-set(valid))
            or stored["issues"]!=s.issues[stage]):raise ValueError("changed role validity")
    if seen!=set(work):raise ValueError("unexpected resource work")
    required=sum(len(x["required"]) for x in br["coverage"]);valid=sum(len(x["valid"]) for x in br["coverage"])
    if (br["required_work_count"],br["valid_work_count"],br["missing_required_work"],br["coverage_complete"])!=(required,valid,required-valid,required==valid):
        raise ValueError("role coverage count changed")
    if br["role_binding"]!=bound.summarize(role_plan,s):raise ValueError("changed budget role result")
    return s,work


def precommit(source,stages,restart_variant):
    s,_=restore_metered_roles(source,stages)
    native={"plan":source["plan"]["role_plan"],"report":source["report"]["role_binding"]}
    # Supply the recomposed typed state: the default unbudgeted reconstruction
    # is never invoked. This is particularly important for missing role work.
    clock=restart.precommit(native,restart_variant,"complete",s)
    return rev.plain({"schema":SCHEMA,"budget_plan_digest":digest(source["plan"]),
        "budget_report_digest":digest(source["report"]),"role_records_digest":digest(stages),
        "native_clock":clock,"expected_cases":sorted(s.cases),"actual_data":False,
        "preview_allowed":False,"promotion_allowed":False})


def compose(source,stages,plan):
    if plan!=precommit(source,stages,plan["native_clock"]["variant"]):raise ValueError("changed composed report plan")
    state,work=restore_metered_roles(source,stages);br=source["report"];bp=source["plan"]
    native={"plan":bp["role_plan"],"report":br["role_binding"]}
    guarded=restart.apply_native(native,plan["native_clock"],state)
    if guarded["native_notices"]!=0 or guarded["native_reconciliation"]["notices"] or guarded["preview_allowed"] or guarded["promotion_allowed"]:
        raise ValueError("native guard produced prohibited notice")
    outcomes={x["case"]:x for x in br["role_binding"]["role_results"]}
    resources=br["budget"];global_block=[]
    if not br["coverage_complete"]:global_block.append("required_budget_role_coverage_incomplete")
    if resources["quarantined"]:global_block.append("budget_quarantined")
    if resources["uncertain_or_overcap_fixture_usage"]:global_block.append("fixture_usage_uncertain_or_overcap")
    by=[]
    for d in guarded["native_decisions"]:
        k=d["identity"]["case"];c=state.cases[k];outcome=outcomes[k]
        cov=[]
        for row in br["coverage"]:
            st=row["stage"]
            if k not in row["required"]:continue
            w=work[k,st]
            cov.append({"stage":st,"work_id":w["id"],"meter_status":w["status"],"meter_reason":w["reason"],
                "role_valid":k in row["valid"],"role_issue":row["issues"].get(k)})
        if not cov:raise ValueError("missing exact profile coverage")
        veto=set(d["vetoes"])|set(global_block)
        if any(not x["role_valid"] for x in cov):veto.add("profile_required_role_work_incomplete")
        identity={"native_restart_decision_id":d["decision_id"],"case":k,"case_fingerprint":c.fingerprint,
            "budget_plan_digest":plan["budget_plan_digest"],"budget_report_digest":plan["budget_report_digest"],
            "role_records_digest":plan["role_records_digest"],"profile_coverage_digest":digest(cov),
            "restart_plan_digest":digest(plan["native_clock"])}
        by.append({"id":digest(identity),"identity":identity,"profile":c.profile,"horizon":c.horizon,
            "role_outcome":outcome["review_outcome"],"objective_vetoes":d["objective_vetoes"],
            "freshness_vetoes":d["freshness_vetoes"],"work_coverage":cov,
            "fixture_resources":resources["profiles"][c.profile],"vetoes":sorted(veto),
            "status":"NOT_READY","preview_allowed":False,"notice_id":None,"promotion_allowed":False})
    return rev.plain({"schema":SCHEMA,"plan_digest":digest(plan),"viewer_label":"OFFLINE FICTIONAL FIXTURES — NOT_READY",
        "profile_decisions":by,"other_horizons":guarded["other_horizons"],
        "required_role_work":br["required_work_count"],"valid_role_work":br["valid_work_count"],
        "missing_required_role_work":br["missing_required_work"],"coverage_complete":br["coverage_complete"],
        "shared_fixture_resources":resources["shared"],"budget_quarantined":resources["quarantined"],
        "fixture_usage_uncertain_or_overcap":resources["uncertain_or_overcap_fixture_usage"],
        "native_restart_guard":guarded["native_reconciliation"],"native_notice_count":0,
        "actual_data":False,"actual_ai_calls":0,"actual_bill":None,"actual_transport":False,
        "readiness":"NOT_READY","preview_allowed":False,"promotion_allowed":False})


def run(root,phase="audit",budget_variant="complete",review_variant="agree",
        upstream_variant="complete",restart_variant="restart-before-issue"):
    root=Path(root)
    if phase not in ("audit","status") or root.is_symlink() or restart_variant not in restart.VARIANTS:
        raise ValueError("invalid governed report")
    root.mkdir(parents=True,exist_ok=True);db=root/"governed-report.sqlite3"
    with lease(root/"governed-report.lock"):
        if any(x.name not in {db.name,"governed-report.lock","budget"} or x.is_symlink() for x in root.iterdir()):
            raise ValueError("foreign governed report state")
        if phase=="status" and not db.exists():raise ValueError("no sealed governed report")
        source=budget.run(root/"budget",phase,budget_variant,review_variant,upstream_variant)
        stages=read_budget_stages(root/"budget",source)
        plan=precommit(source,stages,restart_variant)
        j=Journal(db)
        try:
            old=rows(j)
            if len(old)>3 or phase=="status" and len(old)!=3:raise ValueError("incomplete or foreign report journal")
            def seal(i,kind,payload):
                nonlocal old
                if len(old)==i:append(j,kind,payload,old);old=rows(j)
                elif old[i][1:3]!=(kind,payload):raise ValueError("changed sealed governed report evidence")
            seal(0,"composition_plan",plan);seal(1,"metered_role_records",stages)
            report=compose(source,stages,plan);seal(2,"report",report)
            return {"plan":plan,"report":report}
        finally:j.close()


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--state-dir",required=True);ap.add_argument("--phase",choices=("audit","status"),default="audit")
    ap.add_argument("--budget-variant",choices=budget.VARIANTS,default="complete")
    ap.add_argument("--review-variant",choices=bound.REVIEW_VARIANTS,default="agree")
    ap.add_argument("--upstream-variant",choices=bound.UPSTREAM_VARIANTS,default="complete")
    ap.add_argument("--restart-variant",choices=restart.VARIANTS,default="restart-before-issue")
    a=ap.parse_args()
    print(canonical(run(a.state_dir,a.phase,a.budget_variant,a.review_variant,a.upstream_variant,a.restart_variant)))
