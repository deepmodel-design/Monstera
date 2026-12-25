"""Fictional restart guard for the exact sealed native candidate-review chain.

Native candidates remain blocked: no notice object, queue, transport or preview
is produced. An isolated constructed-only receipt stress journal exercises the
existing reconciliation protocol without substituting for native authorization.
"""
from datetime import timedelta
from pathlib import Path
import argparse
from . import bound_review as bound, review_protocol as rev, missed_alerts as alerts
from .contracts import canonical,digest
from .forecast_research import ACTIVE
from .ledger import rows,append
from .journal import Journal
from .runner import lease

SCHEMA="fictional-native-restart-binding-v1"
VARIANTS=("restart-before-issue","restart-after-issue","review-before-restart",
          "offline","stale-review","expired","premature")
STRESS_VARIANTS=alerts.VARIANTS


def restore_roles(upstream,role_state=None):
    p=upstream["plan"];report=upstream["report"]
    if (p["schema"]!=bound.SCHEMA or p["actual_data"] is not False
        or p["real_approval"] is not False or report["schema"]!=bound.SCHEMA):
        raise ValueError("invalid sealed role output")
    state=rev.State(p["role_roster"]) if role_state is None else role_state
    if type(state) is not rev.State or state.spec!=p["role_roster"]:
        raise ValueError("foreign typed role state")
    if (len(state.cases)!=len(ACTIVE) or {c.profile for c in state.cases.values()}!=set(ACTIVE)
        or set(state.cases)!=set(p["links"])
        or len(p["other_horizons"])!=12):
        raise ValueError("unexpected native candidate roster")
    if any(c.evidence!=digest(p["links"][k]["proof"])
           or c.fingerprint!=p["links"][k]["case_fingerprint"] for k,c in state.cases.items()):
        raise ValueError("foreign exact role evidence")
    # Rebuild typed role phases using native composition policy. Their original
    # journal was verified by bound.run, not imported or rewritten.
    if role_state is None:
        for stage in rev.STAGES:state.advance(stage,bound.stage_records(p,state,stage))
    elif tuple(state.history)!=rev.STAGES:
        raise ValueError("incomplete actual role history")
    if report!=bound.summarize(p,state):raise ValueError("role report differs from exact sealed review")
    return state


def precommit(upstream,variant,stress_variant,role_state=None):
    if variant not in VARIANTS or stress_variant not in STRESS_VARIANTS:raise ValueError("unknown restart fixture")
    state=restore_roles(upstream,role_state)
    times={c.issued for c in state.cases.values()}
    if len(times)!=1:raise ValueError("different native issue epoch")
    issue=next(iter(times));s=lambda n:issue+timedelta(seconds=n)
    # The simulated clock is predeclared relative to the native issue. No new
    # forecast is manufactured when a restart occurs. Some variants have a
    # review after restart but an old forecast; a new review cannot renew it.
    boundaries=[alerts.ev("offline",s(-120)),alerts.ev("restart",s(-60))]
    # Default role agreement at +90s; corrected at +150s.
    now=s(180 if upstream["plan"]["variant"]=="corrected-agree" else 120)
    if variant=="restart-after-issue":boundaries=[alerts.ev("offline",s(15)),alerts.ev("restart",s(45))]
    elif variant=="review-before-restart":boundaries=[alerts.ev("offline",s(95)),alerts.ev("restart",s(110))]
    elif variant=="offline":boundaries=[alerts.ev("offline",s(-60))]
    elif variant=="stale-review":now=s(240)
    elif variant=="expired":now=s(660)
    elif variant=="premature":now=s(-1)
    if any(rev.time_value(e["at"])>now for e in boundaries):raise ValueError("clock boundary after decision")
    return rev.plain({"schema":SCHEMA,"variant":variant,"stress_variant":stress_variant,
        "native_plan_digest":digest(upstream["plan"]),"native_report_digest":digest(upstream["report"]),
        "expected_cases":sorted(state.cases),"boundaries":boundaries,"asof":now,
        "actual_data":False,"preview_allowed":False,"promotion_allowed":False,
        "stress_scope":"constructed isolated receipt protocol; no native candidate or actual transport"})


def apply_native(upstream,plan,role_state=None):
    if plan!=precommit(upstream,plan["variant"],plan["stress_variant"],role_state):
        raise ValueError("changed precommitted restart evidence")
    state=restore_roles(upstream,role_state)
    report=upstream["report"];by_case={r["case"]:r for r in report["role_results"]}
    if set(by_case)!=set(state.cases) or len(by_case)!=len(report["role_results"]):
        raise ValueError("foreign or duplicate role outcome")
    # Only system lifecycle events enter this native reconciliation. A blocked
    # proposal never becomes a Notice, even for local preview.
    recon=alerts.Reconciliation(())
    for e in plan["boundaries"]:
        if recon.apply(e)!="recorded" or recon.apply(e)!="idempotent":
            raise ValueError("lifecycle replay invalid")
    now=rev.time_value(plan["asof"]);decisions=[]
    for k,c in sorted(state.cases.items()):
        r=by_case[k];link=upstream["plan"]["links"][k]
        if r["case_fingerprint"]!=c.fingerprint or r["evidence"]!=link["proof"]:
            raise ValueError("native case/risk identity changed")
        p1=state.p[1].get(k);r1=state.r[1].get(k)
        p2=state.p[2].get(k);r2=state.r[2].get(k)
        chosen=None
        if r1 is not None and r1.agree and r1.at<=now:chosen=r1
        elif r2 is not None and r2.agree and r2.at<=now:chosen=r2
        # Other fixture events may test rejection after expiry; they do not
        # establish agreement at a decision time preceding them.
        freshness=[]
        if not recon.online:freshness.append("offline")
        if now<c.issued:freshness.append("issue_not_yet_occurred")
        if now>=c.deadline:freshness.append("expired")
        if recon.restart_at and c.issued<recon.restart_at:freshness.append("forecast_predates_restart")
        if rev.time_value(link["evaluated"])>now:freshness.append("risk_evaluation_not_yet_occurred")
        if chosen is None:freshness.append("no_current_agreed_fixture_review")
        else:
            if recon.restart_at and chosen.at<recon.restart_at:freshness.append("review_predates_restart")
            if now-chosen.at>alerts.MAX_REVIEW_AGE:freshness.append("stale_review")
            if (r["review1_digest"]!=chosen.fingerprint and r["review2_digest"]!=chosen.fingerprint):
                raise ValueError("foreign review record")
        # All upstream vetoes and permission flags are retained. This module
        # intentionally cannot create a native notice even on a hypothetical
        # objective pass: real authorization and transport are not implemented.
        veto=set(r["vetoes"])|set(freshness)|{"native_preview_not_authorized"}
        identity={"case":k,"case_fingerprint":c.fingerprint,"candidate_evidence":c.evidence,
            "forecast_digest":r["evidence"]["forecast_digest"],"risk_binding_id":r["evidence"]["risk_binding_id"],
            "plan_digest":r["evidence"]["plan_digest"],"review_digest":chosen.fingerprint if chosen else None,
            "review_at":chosen.at if chosen else None,"issued":c.issued,"deadline":c.deadline,
            "last_restart":recon.restart_at,"asof":now,"role_report_digest":plan["native_report_digest"]}
        decisions.append({"decision_id":digest(identity),"identity":identity,"profile":c.profile,
            "horizon":c.horizon,"current_review_agreement":chosen is not None,
            "fixture_freshness_ok":not freshness,"freshness_vetoes":sorted(freshness),
            "upstream_vetoes":r["vetoes"],"objective_vetoes":r["objective_vetoes"],
            "vetoes":sorted(veto),"status":"blocked_native_no_preview","notice_id":None,
            "preview_allowed":False,"retry_allowed":False,"promotion_allowed":False})
    native=recon.summary(now)
    if native["notices"]:raise ValueError("blocked native proposal entered queue")
    return rev.plain({"plan_digest":digest(plan),"native_decisions":decisions,
        "native_reconciliation":native,"other_horizons":report["other_horizons"],
        "native_notices":0,"actual_data":False,"actual_transport":False,"readiness":"NOT_READY",
        "preview_allowed":False,"promotion_allowed":False})


def bind_stress(plan,stress):
    """Explicitly separate the constructed receipt test from real/native gates."""
    if stress["plan"]!=alerts.fixture(plan["stress_variant"]) or stress["actual_data"] is not False or stress["promotion_allowed"] is not False:
        raise ValueError("foreign stress fixture")
    # Recompute to guard against rehashed/edited summary or receipts.
    r=alerts.Reconciliation(tuple(alerts.Notice.parse(x) for x in stress["plan"]["notice_roster"]))
    for e in stress["plan"]["events"]:
        if r.apply(e)!="recorded" or r.apply(e)!="idempotent":raise ValueError("stress event replay")
    for e in stress["plan"]["reject_probes"]:
        try:r.apply(e)
        except (ValueError,PermissionError) as exc:r.rejections.append({"event_digest":e["event_digest"],"reason":str(exc)})
        else:raise ValueError("unsafe stress probe")
    summary=r.summary(rev.time_value(stress["plan"]["summary_at"]))
    if stress["summary"]!=summary or any(
        n["old_or_uncertain_retry_allowed"] or n["actual_execution_confirmed"] or n["actionable"] or n["promotion_allowed"]
        for n in summary["notices"]):raise ValueError("stress disposition changed")
    return {"scope":plan["stress_scope"],"stress_plan_digest":digest(stress["plan"]),
        "stress_summary_digest":digest(summary),"notice_count":len(summary["notices"]),
        "counts":summary["counts"],"rejected_probes":len(summary["rejected_fixture_events"]),
        "native_candidate_binding":False,"actual_transport":False,"actual_execution":False,"promotion_allowed":False}


def run(root,phase="audit",variant="restart-before-issue",review_variant="agree",upstream_variant="complete",stress_variant="complete"):
    root=Path(root)
    if phase not in ("audit","status") or root.is_symlink() or variant not in VARIANTS or stress_variant not in STRESS_VARIANTS:
        raise ValueError("invalid restart binding")
    root.mkdir(parents=True,exist_ok=True);db=root/"restart-binding.sqlite3"
    with lease(root/"restart-binding.lock"):
        if any(x.name not in {db.name,"restart-binding.lock","native","stress"} or x.is_symlink() for x in root.iterdir()):
            raise ValueError("foreign restart state")
        if phase=="status" and not db.exists():raise ValueError("no sealed restart journal")
        native=bound.run(root/"native",phase,review_variant,upstream_variant)
        plan=precommit(native,variant,stress_variant)
        j=Journal(db)
        try:
            old=rows(j);size=3+len(plan["boundaries"])
            if len(old)>size or phase=="status" and len(old)!=size:raise ValueError("incomplete or foreign restart state")
            def seal(i,kind,payload):
                nonlocal old
                if len(old)==i:append(j,kind,payload,old);old=rows(j)
                elif old[i][1:3]!=(kind,payload):raise ValueError("changed sealed restart evidence")
            seal(0,"plan",plan)
            for i,e in enumerate(plan["boundaries"],1):seal(i,"lifecycle",e)
            result=apply_native(native,plan);seal(1+len(plan["boundaries"]),"native_blocked_decisions",result)
            stress=alerts.run(root/"stress",phase,stress_variant)
            sr=bind_stress(plan,stress)
            report={**result,"stress_only":sr}
            seal(2+len(plan["boundaries"]),"isolated_stress_binding",report)
            return {"plan":plan,"report":report}
        finally:j.close()


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--state-dir",required=True);ap.add_argument("--phase",choices=("audit","status"),default="audit")
    ap.add_argument("--variant",choices=VARIANTS,default="restart-before-issue")
    ap.add_argument("--review-variant",choices=bound.REVIEW_VARIANTS,default="agree")
    ap.add_argument("--upstream-variant",choices=bound.UPSTREAM_VARIANTS,default="complete")
    ap.add_argument("--stress-variant",choices=STRESS_VARIANTS,default="complete")
    a=ap.parse_args()
    print(canonical(run(a.state_dir,a.phase,a.variant,a.review_variant,a.upstream_variant,a.stress_variant)))
