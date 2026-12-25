"""Bound fresh fictional issue and capacity, never a live signal.

Replay the exact native evidence chain, then derive a new point-in-time
forecast with the *same* sealed fit. Fresh issue uses only current prefix,
not a historical label or any newly opened maturity label. Risk states are
deliberately constructed independent fixtures; they are not actual balances.
"""
from datetime import datetime,timedelta
from decimal import Decimal as D, localcontext
import argparse
from pathlib import Path

from . import bound_evidence as bound, calibration_gate as cal, path_stress as path
from .contracts import Horizon,digest,canonical
from .forecast import Forecast
from .forecast_research import ACTIVE,TRAIN,_ridge,_distribution,score
from .intraday_fold import TARGET,H
from .historical_feasibility import Cohort,EMBARGO
from .candidate_contract import plan_for
from .trailing_capacity import Capacity,Candidate,check_capacity
from .review_protocol import plain
from .ledger import rows,append
from .journal import Journal
from .runner import lease

SCHEMA="fictional-fresh-risk-binding-v1"
VARIANTS=("complete","missing-label","missing-capacity","stale-capacity","foreign-capacity","expired")
NOTIONAL=D(".005")
ADV=D(20)
PROFILE_SECTOR="FIXTURE_SECTOR"


def precommit(variant):
    if variant not in VARIANTS:raise ValueError("unknown fresh risk variant")
    historical=bound.precommit("missing-label" if variant=="missing-label" else "complete")
    cp=historical["path_plan"]["calibration_plan"]
    issue=datetime.fromisoformat(cp["source"]["cutoff"])
    maturity=issue+timedelta(minutes=30)
    risk_at=issue+timedelta(minutes=10 if variant=="expired" else 0,seconds=30)
    spec=plain({"schema":SCHEMA,"variant":variant,"historical":historical,
        "issue":issue,"maturity":maturity,"evaluation_at":risk_at,
        "expected":[(p,TARGET,H) for p in ACTIVE],
        "blocked":[(p,TARGET,h) for p in ACTIVE for h in Horizon if h!=H],
        "template":"single","entry_deadline":issue+timedelta(minutes=10),
        "notional":NOTIONAL,"adv":ADV,"sector":PROFILE_SECTOR,
        "risk_scope":"constructed independent fixture capacity; no actual holdings",
        "actual_data":False,"promotion_allowed":False,"preview_allowed":False})
    spec["expected_capacity"]={p:(digest(c) if (c:=capacity_fixture(spec,p)) else None) for p in ACTIVE}
    return spec


def issue_fresh(spec,hf,ho,hb):
    """Consume exact historical evidence; no synthetic current label opened."""
    if spec!=precommit(spec["variant"]):raise ValueError("changed precommit")
    hp=spec["historical"];cp=hp["path_plan"]["calibration_plan"];cf=hf["calibration_freeze"]
    # The historical evidence already sealed by the entry point is identical
    # to the actual upstream freeze and observed result.
    if (hb["freeze_digest"]!=digest(hf) or hb["observation_digest"]!=digest(ho)
            or hb["deterioration"]["source_assessment_digest"]!=digest(hb["assessment"])):
        raise ValueError("foreign historical evidence")
    at=datetime.fromisoformat(spec["issue"]);m=datetime.fromisoformat(spec["maturity"])
    now=Cohort(H,at,m);planned,px,ctx=cal._inputs(cp)
    if planned[-1].maturity+EMBARGO>at or now.key in cp["evaluation_roster"]:
        raise ValueError("fresh issue overlaps historical cohort")
    train,support=cal._train(cp,px,ctx,planned)
    if digest(train)!=cf["training_digest"] or plain(support)!=cf["training_evidence"]:
        raise ValueError("changed original training or calibration roster")
    actual={r["profile"]:r for r in cf["models"]}
    mons={r["profile"]:r for r in hb["deterioration"]["monitors"]}
    snapshot,meta,bar,raw=cal._issue(cp,px,ctx,now)
    typed=plan_for(spec["template"],H,datetime.fromisoformat(spec["entry_deadline"]))
    out=[]
    for p in ACTIVE:
        with localcontext() as dc:
            dc.prec=28
            tr,cl=train[:TRAIN],train[TRAIN:]
            a,b=_ridge(p,tr)
            residual=tuple(x.realized-a-b*score(p,x.snapshot) for x in cl)
            version="ridge-"+digest((p,H,TARGET,tr,cl))[:32]
            if (p not in actual or actual[p]["version"]!=version
                    or actual[p]["fit_digest"]!=digest((version,a,b,residual))
                    or mons[p]["model_version"]!=version):
                raise ValueError("fresh model not the sealed historical fit")
            f=Forecast(p,TARGET,H,at,m,version,_distribution(a+b*score(p,snapshot),residual))
        identity={"profile":p,"target":TARGET,"horizon":H,"issued":at,"maturity":m,
            "forecast_key":f.key,"forecast_digest":digest(f),"model_version":version,
            "fit_digest":actual[p]["fit_digest"],"source_digest":digest(meta),
            "snapshot_digest":digest(snapshot),"prefix_digest":digest(raw),
            "plan_digest":digest(typed),"historical_bound_digest":digest(hb),
            "historical_assessment_digest":digest(hb["assessment"]),
            "own_monitor_digest":digest(mons[p]),"entry_deadline":typed.expiry}
        out.append({"id":digest(identity),"identity":identity,"forecast":f,"plan":typed,
            "issue_reference":bar.close,"historical_matched":hb["unique_matched_cohorts"],
            "model_state":mons[p]["state"],"monitor_permits":mons[p]["new_candidates_allowed"],
            "quality_gate":hb["assessment"]["minimum_matched_met"],
            "current_outcome_observed":False,"promotion_allowed":False})
    return plain({"spec_digest":digest(spec),"historical_bound_digest":digest(hb),
        "historical_freeze_digest":digest(hf),"historical_observation_digest":digest(ho),
        "candidates":out,"blocked_horizons":spec["blocked"],"actual_data":False,
        "preview_allowed":False,"promotion_allowed":False})


def capacity_fixture(spec,p):
    at=datetime.fromisoformat(spec["issue"]);v=spec["variant"]
    if p==ACTIVE[0] and v=="missing-capacity":return None
    if p==ACTIVE[0] and v=="stale-capacity":at-=timedelta(minutes=2)
    profile=ACTIVE[1] if p==ACTIVE[0] and v=="foreign-capacity" else p
    return Capacity(profile,at,D(1),(),D(0),D(0),D(0))


def parse_fresh(spec,record):
    identity=record["identity"];p=identity["profile"]
    at=datetime.fromisoformat(spec["issue"]);m=datetime.fromisoformat(spec["maturity"])
    f0=record["forecast"]
    f=Forecast(p,TARGET,H,at,m,identity["model_version"],
               cal._points(f0["scenarios"]).points)
    plan=plan_for(spec["template"],H,datetime.fromisoformat(spec["entry_deadline"]))
    if (record["id"]!=digest(identity) or f0!=plain(f) or f.key!=identity["forecast_key"]
        or digest(f)!=identity["forecast_digest"] or identity["issued"]!=spec["issue"]
        or identity["maturity"]!=spec["maturity"] or identity["target"]!=TARGET or identity["horizon"]!=H
        or identity["entry_deadline"]!=spec["entry_deadline"]
        or record["plan"]!=plain(plan) or identity["plan_digest"]!=digest(plan)
        or record["current_outcome_observed"] is not False):
        raise ValueError("fresh candidate identity or geometry changed")
    return f,plan


def bind_capacity(spec,hb,fresh):
    if (fresh["spec_digest"]!=digest(spec) or fresh["historical_bound_digest"]!=digest(hb)
            or fresh["historical_freeze_digest"]!=hb["freeze_digest"]
            or fresh["historical_observation_digest"]!=hb["observation_digest"]
            or fresh["blocked_horizons"]!=spec["blocked"]):
        raise ValueError("fresh/historical linkage or scope")
    roster=[(x["identity"]["profile"],x["identity"]["target"],x["identity"]["horizon"]) for x in fresh["candidates"]]
    if roster!=[tuple(x) for x in spec["expected"]]:raise ValueError("exact fresh roster required")
    monitors={r["profile"]:r for r in hb["deterioration"]["monitors"]}
    decision_at=datetime.fromisoformat(spec["evaluation_at"])
    out=[]
    for record in fresh["candidates"]:
        f,plan=parse_fresh(spec,record);p=f.profile;identity=record["identity"];mon=monitors[p]
        if (identity["historical_bound_digest"]!=digest(hb)
                or identity["historical_assessment_digest"]!=digest(hb["assessment"])
                or identity["own_monitor_digest"]!=digest(mon) or f.model_version!=mon["model_version"]
                or record["model_state"]!=mon["state"] or record["monitor_permits"]!=mon["new_candidates_allowed"]
                or record["historical_matched"]!=hb["unique_matched_cohorts"]
                or record["quality_gate"]!=hb["assessment"]["minimum_matched_met"]):
            raise ValueError("quality/monitor binding changed")
        state=capacity_fixture(spec,p);candidate=None;risk=None
        if (digest(state) if state else None)!=spec["expected_capacity"][p]:
            raise ValueError("changed precommitted capacity snapshot")
        veto=["fictional_not_operational","independent_review_not_bound"]
        if hb["unique_matched_cohorts"]<cal.MIN_MATCHED or not record["quality_gate"]:
            veto.append("insufficient_calibration_sample")
        if not record["monitor_permits"]:veto.append("monitor_not_authorized")
        if mon["state"] in ("data_hold","deterioration_freeze","warning"):veto.append(mon["state"])
        if state is None:veto.append("missing_capacity")
        elif state.profile!=p:veto.append("foreign_capacity")
        else:
            candidate=Candidate(p,TARGET,PROFILE_SECTOR,H,plan,NOTIONAL,ADV,f.issued,state.asof,digest(state))
            risk=check_capacity(state,(candidate,),decision_at)
            if risk["state_digest"]!=digest(state) or risk["candidate_details"][0]["plan_digest"]!=identity["plan_digest"]:
                raise ValueError("capacity output identity")
            veto.extend(risk["issues"])
        if not f.issued<=decision_at<plan.expiry:veto.append("expired_or_premature")
        proof={"fresh_id":record["id"],"identity":identity,"capacity_digest":digest(state) if state else None,
                "capacity_candidate_digest":digest(candidate) if candidate else None,
                "risk_report_digest":digest(risk) if risk else None,"evaluated_at":decision_at}
        out.append({"binding_id":digest(proof),"proof":proof,"capacity":state,
            "candidate":candidate,"risk_report":risk,"arithmetic_passed":bool(risk and risk["passed"]),
            "vetoes":sorted(set(veto)),"readiness":"NOT_READY","preview_allowed":False,"promotion_allowed":False})
    return plain({"fresh_digest":digest(fresh),"historical_bound_digest":digest(hb),"risk_bindings":out,
        "other_horizons":[{"profile":p,"target":t,"horizon":h,"status":"blocked_no_composed_fold"} for p,t,h in spec["blocked"]],
        "risk_scope":spec["risk_scope"],"independent_review":False,"actual_data":False,
        "readiness":"NOT_READY","preview_allowed":False,"promotion_allowed":False})


def run(root,phase="audit",variant="complete"):
    root=Path(root)
    if phase not in ("audit","status") or root.is_symlink():raise ValueError("invalid fresh risk state")
    root.mkdir(parents=True,exist_ok=True);db=root/"fresh-risk.sqlite3"
    with lease(root/"fresh-risk.lock"):
        if any(x.name not in {db.name,"fresh-risk.lock"} or x.is_symlink() for x in root.iterdir()):raise ValueError("foreign fresh risk state")
        if phase=="status" and not db.exists():raise ValueError("no sealed risk journal")
        j=Journal(db)
        try:
            old=rows(j)
            if len(old)>6 or phase=="status" and len(old)!=6:raise ValueError("incomplete or foreign fresh risk state")
            def seal(i,kind,payload):
                nonlocal old
                if len(old)==i:append(j,kind,payload,old);old=rows(j)
                elif old[i][1:3]!=(kind,payload):raise ValueError("changed sealed evidence")
            spec=precommit(variant);seal(0,"plan",spec)
            hp=spec["historical"]
            hf=path.freeze(hp["path_plan"]);seal(1,"historical_frozen",hf)
            ho=path.observe(hp["path_plan"],hf);seal(2,"historical_observed",ho)
            hb=bound.bind(hp,hf,ho);seal(3,"historical_bound",hb)
            fresh=issue_fresh(spec,hf,ho,hb);seal(4,"fresh_frozen",fresh)
            report=bind_capacity(spec,hb,fresh);seal(5,"risk_bound",report)
            return {"spec":spec,"fresh":fresh,"report":report}
        finally:j.close()


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--state-dir",required=True);ap.add_argument("--phase",choices=("audit","status"),default="audit")
    ap.add_argument("--variant",choices=VARIANTS,default="complete");a=ap.parse_args()
    print(canonical(run(a.state_dir,a.phase,a.variant)))
