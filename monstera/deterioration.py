"""Fictional chronological degradation monitor, operational veto not inference.

No authenticated data, actual returns/trades, auto-refit, risk increases,
promotion or claims of calibrated performance.
"""
from dataclasses import dataclass
from datetime import datetime,timedelta
from decimal import Decimal as D
from statistics import mean
from pathlib import Path
from .contracts import Horizon, aware, dec, digest
from .forecast_research import ACTIVE,VALID
from .calibration_gate import precommit as cal_plan,freeze as cal_freeze,observe as cal_observe,assess as cal_assess,VARIANTS,MIN_MATCHED,BASELINES,METRICS
from .intraday_fold import H,_cohort
from .review_protocol import plain,sha
from .journal import Journal
from .ledger import rows,append
from .runner import lease

SCHEMA="fictional-deterioration-v1"
BLOCK=4
LOOKS=(4,8,12)
LIMITS={"crps":D(".001"),"brier":D(".025")}
POLICY={"looks":LOOKS,"block_size":BLOCK,"two_consecutive_bad_blocks_latch":True,
        "bad_block":"active mean score worse than both frozen comparators by at least predeclared margin on both metrics",
        "margin":LIMITS,"minimum_matched_provisional":MIN_MATCHED,"no_reoptimization":True,
        "missing":"any missing maturity, version, comparator, receipt or evidence latches data hold",
        "reset":"no automatic reset; external review and new prospective evidence required",
        "inference":"operational QA flag, not a hypothesis test or proved deterioration",
        "actual_data":False,"promotion_allowed":False}

@dataclass(frozen=True,slots=True)
class Expected:
    key:str
    issued:datetime
    maturity:datetime
    next_issued:datetime
    def __post_init__(self):
        sha(self.key)
        for t in (self.issued,self.maturity,self.next_issued):aware(t)
        if not self.issued<self.maturity<self.next_issued:raise ValueError("cohort chronology")

@dataclass(frozen=True,slots=True)
class Scored:
    key:str
    profile:str
    horizon:Horizon
    version:str
    label_digest:str
    receipt:datetime
    crps:D
    brier:D
    def __post_init__(self):
        sha(self.key);sha(self.label_digest);aware(self.receipt)
        if self.profile not in (*ACTIVE,*BASELINES) or type(self.horizon) is not Horizon or not self.version:
            raise ValueError("score identity")
        dec(self.crps,nonnegative=True);dec(self.brier,nonnegative=True)
        if self.brier>1:raise ValueError("Brier outside probability bound")

def monitor(profile,horizon,version,expected,active,comparators,*,base_version):
    """Each profile gets only its own frozen scores plus same cohort baselines."""
    if profile not in ACTIVE or type(horizon) is not Horizon or not version or not base_version:
        raise ValueError("active profile identity")
    if type(expected) is not tuple or len(expected)!=VALID or any(type(x) is not Expected for x in expected):
        raise ValueError("exact precommitted roster required")
    keys=[x.key for x in expected]
    if len(set(keys))!=len(keys) or any(a.next_issued!=b.issued for a,b in zip(expected,expected[1:])):
        raise ValueError("noncontiguous chronological roster")
    if type(comparators) is not dict or set(comparators)!=set(BASELINES):raise ValueError("baseline roster")
    def index(rs,p,v):
        if type(rs) is not tuple or any(type(r) is not Scored for r in rs):raise ValueError("typed score rows")
        ix={r.key:r for r in rs}
        if len(ix)!=len(rs) or any(k not in keys for k in ix):raise ValueError("duplicate/foreign score row")
        if list(ix)!=[k for k in keys if k in ix]:raise ValueError("reordered score rows")
        if any(r.profile!=p or r.horizon!=horizon or r.version!=v for r in rs):raise ValueError("foreign model, horizon or version")
        return ix
    ai=index(active,profile,version)
    bi={p:index(comparators[p],p,base_version) for p in BASELINES}
    state="insufficient_evidence";streak=0;results=[];matched=0;latched=None
    for end in LOOKS:
        block=expected[end-BLOCK:end];pairs=[];errors=[]
        for e in block:
            rs=[ai.get(e.key),*(bi[p].get(e.key) for p in BASELINES)]
            if any(r is None for r in rs):
                errors.append({"key":e.key,"reason":"missing active or comparator score"});continue
            if any(not e.maturity<=r.receipt<e.next_issued for r in rs):
                errors.append({"key":e.key,"reason":"late or premature maturity receipt"});continue
            if len({(r.label_digest,r.receipt) for r in rs})!=1:
                errors.append({"key":e.key,"reason":"unmatched outcome evidence"});continue
            pairs.append(rs)
        matched+=len(pairs)
        # Only exact complete predeclared blocks may produce descriptive score signals.
        report={"look":end,"expected_block":BLOCK,"matched_block":len(pairs),"matched_to_date":matched,
                "errors":errors,"metrics":None,"bad_block":None,"state_before":state}
        if errors:
            latched=latched or "data_hold";state=latched;streak=0
        elif not latched:
            metrics={}
            for m in METRICS:
                av=mean([getattr(rs[0],m) for rs in pairs])
                bs={p:mean([getattr(rs[i+1],m) for rs in pairs]) for i,p in enumerate(BASELINES)}
                metrics[m]={"active":av,"comparators":bs,"difference_vs_each":{p:av-bs[p] for p in BASELINES},
                            "worse_than_both":all(av-bs[p]>=LIMITS[m] for p in BASELINES)}
            bad=all(metrics[m]["worse_than_both"] for m in METRICS)
            report.update(metrics=metrics,bad_block=bad)
            streak=streak+1 if bad else 0
            if streak>=2:latched="deterioration_freeze";state=latched
            else:state="warning" if streak==1 else "insufficient_evidence"
        else:state=latched
        report.update(state_after=state,bad_streak=streak,no_reset=bool(latched));results.append(report)
    return plain({"profile":profile,"horizon":horizon,"model_version":version,"state":state,"looks":results,
                  "matched":matched,"minimum_matched_met":matched>=MIN_MATCHED,"readiness":"NOT_READY",
                  "new_candidates_allowed":False,"risk_increase_allowed":False,"refit_allowed":False,
                  "baseline_replacement_allowed":False,"actual_data":False,"promotion_allowed":False})

def precommit(variant):
    if variant not in VARIANTS:raise ValueError("unknown deterioration variant")
    cp=cal_plan(variant)
    return plain({"schema":SCHEMA,"variant":variant,"calibration":cp,"policy":POLICY,
                  "native_roster":cp["evaluation_roster"],"profiles":ACTIVE,"other_horizons":[(p,h) for p in ACTIVE for h in Horizon if h!=H],
                  "constructed_case_registry":constructed_specs(),"actual_data":False,"promotion_allowed":False})

def native(plan,frozen,observed):
    cp=plan["calibration"];a=cal_assess(cp,frozen,observed)
    cohorts=[_cohort(x["cohort"]) for x in frozen["holdouts"]]
    cutoff=datetime.fromisoformat(cp["source"]["cutoff"])
    expected=tuple(Expected(c.key,c.issued,c.maturity,cohorts[i+1].issued if i+1<len(cohorts) else cutoff) for i,c in enumerate(cohorts))
    om={r["key"]:r for r in observed["outcomes"]};versions={x["profile"]:x["version"] for x in frozen["models"]}
    def scores(p,v):
        return tuple(Scored(r["key"],p,H,v,r["outcome_digest"],
                            datetime.fromisoformat(om[r["key"]]["label"]["receipt"]),D(r["crps"]),D(r["brier"]))
                     for r in a["models"][p]["per_cohort"])
    bv="fictional-baseline-v1";bs={p:scores(p,bv) for p in BASELINES}
    out=[]
    for p in ACTIVE:
        v=versions.get(p,"unavailable")
        out.append(monitor(p,H,v,expected,scores(p,v),bs,base_version=bv))
    return plain({"source_assessment_digest":digest(a),"native_matched_cohorts":a["matched_cohorts"],
                  "monitors":out,"other_horizons":[{"profile":p,"horizon":h,"state":"blocked_no_composed_fold","readiness":"NOT_READY","promotion_allowed":False} for p,h in plan["other_horizons"]],
                  "actual_data":False,"promotion_allowed":False})

def constructed_specs():
    # Predeclared adversarial patterns, separate from native historical denominator.
    return {"healthy":("good","good","good"),"one_bad_then_recover":("bad","good","good"),
            "consecutive_bad":("bad","bad","good"),"nonconsecutive_bad":("bad","good","bad"),
            "missing_then_complete":("missing","good","good"),"late_outcome":("late","good","good"),
            "unmatched_label":("unmatched","good","good"),"one_metric_only":("crps_only","crps_only","good")}

def constructed_case(profile,spec):
    at=datetime.fromisoformat("2026-12-01T04:00:00+00:00")
    v="fixture-monitor-"+profile;bv="fixture-fixed-baseline"
    es=[];active=[];bs={p:[] for p in BASELINES}
    for i in range(VALID):
        issue=at+timedelta(days=i);m=issue+timedelta(minutes=30);n=issue+timedelta(days=1)
        e=Expected(digest(("constructed-watch",i)),issue,m,n);es.append(e)
        lab=digest(("constructed-label",i));kind=spec[i//BLOCK]
        for p in BASELINES:
            bs[p].append(Scored(e.key,p,H,bv,lab,m,D(".010") if p==BASELINES[0] else D(".011"),D(".10")))
        if kind=="missing" and i%BLOCK==0:continue
        when=n if kind=="late" and i%BLOCK==0 else m
        l=digest(("different-outcome",i)) if kind=="unmatched" and i%BLOCK==0 else lab
        cr=D(".016") if kind in ("bad","crps_only") else D(".008")
        br=D(".16") if kind=="bad" else D(".08")
        active.append(Scored(e.key,profile,H,v,l,when,cr,br))
    return (profile,H,v,tuple(es),tuple(active),{p:tuple(bs[p]) for p in BASELINES}),bv

def constructed():
    out=[]
    for p in ACTIVE:
        for name,spec in constructed_specs().items():
            args,bv=constructed_case(p,spec)
            out.append({"name":name,"input_digest":digest((args,bv)),"result":monitor(*args,base_version=bv)})
    return plain(out)

def review(plan,frozen,observed,evaluation):
    """Second deterministic replay; not an independent AI judgement."""
    recomputed=plain({"native":native(plan,frozen,observed),"constructed":constructed(),
                      "constructed_in_historical_sample":False,"actual_data":False,"promotion_allowed":False})
    if recomputed!=evaluation:raise ValueError("deterministic review mismatch")
    return plain({"evaluation_digest":digest(evaluation),"deterministic_replay_match":True,
                  "independent_ai_review":False,"readiness":"NOT_READY","promotion_allowed":False})

def run(root,phase="audit",variant="complete"):
    root=Path(root)
    if phase not in ("audit","status") or root.is_symlink():raise ValueError("invalid monitor state")
    root.mkdir(parents=True,exist_ok=True);path=root/"deterioration.sqlite3"
    with lease(root/"deterioration.lock"):
        if any(x.name not in {"deterioration.sqlite3","deterioration.lock"} or x.is_symlink() for x in root.iterdir()):
            raise ValueError("foreign monitor state")
        if phase=="status" and not path.exists():raise ValueError("monitor not sealed")
        j=Journal(path)
        try:
            old=rows(j)
            if len(old)>5 or (phase=="status" and len(old)!=5):raise ValueError("incomplete monitor state")
            def seal(i,kind,value):
                nonlocal old
                if len(old)==i:append(j,kind,value,old);old=rows(j)
                elif old[i][1]!=kind or old[i][2]!=value:raise ValueError("changed sealed evidence")
            plan=precommit(variant);seal(0,"plan",plan)
            frozen=cal_freeze(plan["calibration"]);seal(1,"frozen",frozen)
            observed=cal_observe(plan["calibration"],frozen);seal(2,"observed",observed)
            evaluation=plain({"native":native(plan,frozen,observed),"constructed":constructed(),
                              "constructed_in_historical_sample":False,"actual_data":False,"promotion_allowed":False})
            seal(3,"evaluated",evaluation);r=review(plan,frozen,observed,evaluation);seal(4,"reviewed",r)
            return {"plan":plan,"frozen":frozen,"observed":observed,"evaluated":evaluation,"reviewed":r}
        finally:j.close()
