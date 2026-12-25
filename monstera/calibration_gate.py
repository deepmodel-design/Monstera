"""Historical fictional forecast calibration, separate from all prior journals.

Fit and freeze exact held-out forecasts from training/calibration plus issue
prefixes before deriving held-out price labels. Scores are not portfolio P&L,
actual Nifty performance, target-before-stop probabilities or promotion.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal as D, localcontext
from statistics import mean
from pathlib import Path
from .contracts import Horizon, digest, dec
from .forecast import Forecast, Scenario
from .forecast_research import ACTIVE, TRAIN, CAL, VALID, WEIGHTS, PASSIVE, _ridge, _distribution, score
from .intraday_fold import TARGET,H,roster_plan,PriceSource,ContextSource,_cohort,_snapshot_with,row
from .historical_feasibility import EMBARGO, disjoint
from .review_protocol import plain
from .journal import Journal
from .ledger import rows, append
from .runner import lease
from .universe import IST

SCHEMA="fictional-calibration-gate-v1"
VARIANTS=("complete","missing-context","missing-minute","missing-label","late-label","foreign-label")
MODELS=(*ACTIVE,"vidura","no_change")
BASELINES=("vidura","no_change")
METRICS=("crps","brier")
BINS=(D(0),D(".2"),D(".4"),D(".6"),D(".8"),D(1))
# Predeclared provisional QA acceptance floor, explicitly not a power analysis.
MIN_MATCHED=60
FAMILY_SIZE=len(ACTIVE)*len(Horizon)*len(BASELINES)*len(METRICS)
ALPHA=D(".05")
POLICY={"family_size":FAMILY_SIZE,"familywise_alpha":ALPHA,"bonferroni_alpha":ALPHA/FAMILY_SIZE,
        "minimum_matched_provisional":MIN_MATCHED,"holdout_block_size":3,
        "calibration_bins":BINS,"required_metrics":METRICS,
        "event":"strictly positive terminal return", "comparison":"lower mean score on the same observations",
        "inference":"no hypothesis test without validated dependence/regime/sample assumptions",
        "uncertainty":"leave-one-precommitted-chronological-block-out sensitivity range, not confidence interval",
        "readiness":"NOT_READY"}

@dataclass(frozen=True,slots=True)
class Distribution:
    points:tuple[Scenario,...]
    def __post_init__(self):
        if (type(self.points) is not tuple or len(self.points) not in (1,3)
            or any(type(s) is not Scenario for s in self.points)
            or sum(s.probability for s in self.points)!=1
            or any(a.expected_return>=b.expected_return for a,b in zip(self.points,self.points[1:]))):
            raise ValueError("exact discrete forecast distribution required")
    @property
    def positive(self):return sum((s.probability for s in self.points if s.expected_return>0),D(0))

def scores(distribution,y):
    if type(distribution) is not Distribution:raise ValueError("typed distribution required")
    dec(y)
    if y< -1:raise ValueError("invalid terminal return")
    p=distribution.points
    # CRPS is the proper score for a discrete CDF, NOT the error of the mean.
    first=sum(s.probability*abs(s.expected_return-y) for s in p)
    pair=sum(a.probability*b.probability*abs(a.expected_return-b.expected_return) for a in p for b in p)
    expected=sum(s.probability*s.expected_return for s in p)
    return {"crps":first-pair/2,"brier":(distribution.positive-D(y>0))**2,
            "absolute_error_of_mean":abs(expected-y),"probability_positive":distribution.positive,
            "observed_positive":int(y>0),"expected_terminal_return":expected}

def reliability(records,planned=None):
    groups=[]
    for i,(lo,hi) in enumerate(zip(BINS,BINS[1:])):
        selected=[r for r in records if lo<=r["probability_positive"] and (r["probability_positive"]<hi or i==len(BINS)-2 and r["probability_positive"]==hi)]
        leave_block=[]
        if planned and [r["key"] for r in records]==planned:
            for start in range(0,len(planned),POLICY["holdout_block_size"]):
                omitted=set(planned[start:start+POLICY["holdout_block_size"]])
                remain=[r for r in selected if r["key"] not in omitted]
                if remain:leave_block.append(D(sum(r["observed_positive"] for r in remain))/len(remain))
        groups.append({"lower":lo,"upper":hi,"upper_inclusive":i==len(BINS)-2,"count":len(selected),
                       "positive_count":sum(r["observed_positive"] for r in selected),
                       "mean_probability":mean([r["probability_positive"] for r in selected]) if selected else None,
                       "observed_frequency":D(sum(r["observed_positive"] for r in selected))/len(selected) if selected else None,
                       "block_frequency_sensitivity":({"valid_blocks":len(leave_block),"min":min(leave_block),"max":max(leave_block),"confidence_interval":False} if leave_block else None)})
    if sum(g["count"] for g in groups)!=len(records):raise ValueError("reliability bin coverage")
    return groups

def sensitivity(rows_,metric,planned):
    # Blocks are determined by precommitted roster ordinals, not by outcomes.
    # Never treat missing cases as adjacent or correlated assets as extra samples.
    if [r["key"] for r in rows_]!=planned:return None
    if len(planned)!=VALID:raise ValueError("wrong sensitivity cohort")
    values=[r[metric] for r in rows_]
    estimates=[mean(values[:i]+values[i+3:]) for i in range(0,len(values),3)]
    return {"blocks":4,"block_size":3,"excluded_block_means":estimates,
            "min":min(estimates),"max":max(estimates),"confidence_interval":False}

def precommit(variant):
    if variant not in VARIANTS:raise ValueError("unknown calibration variant")
    source=roster_plan(variant if variant in ("missing-context","missing-minute") else "complete")
    holdouts=[r["key"] for r in source["roster"] if r["fold"]=="holdout"]
    return plain({"schema":SCHEMA,"variant":variant,"source":source,
        "model_policy":{"weights":WEIGHTS,"ridge_penalty":D(".001"),"decimal_precision":28,"calibration":"three fixed ordered residual groups","train_count":TRAIN,"cal_count":CAL},
        "comparators":{"vidura":PASSIVE,"no_change":(Scenario(D(1),D(0)),)},
        "evaluation_roster":holdouts,"profiles":MODELS,"policy":POLICY,
        "family":[(p,h,b,m) for p in ACTIVE for h in Horizon for b in BASELINES for m in METRICS],
        "score_semantics":"terminal distributions, not fills or P&L","actual_data":False,"promotion_allowed":False})

def _inputs(plan):
    source=plan["source"];planned=tuple(_cohort(x["cohort"]) for x in source["roster"])
    if (len(planned)!=TRAIN+CAL+VALID or planned!=disjoint(planned,EMBARGO)
        or [x.key for x in planned[TRAIN+CAL:]]!=plan["evaluation_roster"]):
        raise ValueError("exact chronological roster mismatch")
    bad_day=planned[TRAIN+CAL].issued.astimezone(IST).date()
    px=PriceSource(source["variant"],bad_day);ctx=ContextSource(source["variant"],bad_day)
    if digest(tuple(px.sessions.values()))!=source["calendar_digest"]:raise ValueError("calendar precommit mismatch")
    return planned,px,ctx

def _issue(plan,px,ctx,c):
    s=plan["source"];key=digest(c.issued)
    if digest(px.identity(c.issued))!=s["expected_identity"][key]:raise ValueError("historical identity mismatch")
    win,proof,source,bar,prefix=px.windows(c.issued)
    return _snapshot_with(ctx,c.issued,win,proof,source,bar,prefix,s["expected_context_coverage"][key])

def _train(plan,px,ctx,planned):
    source=plan["source"];training=[];support=[]
    for i,c in enumerate(planned[:TRAIN+CAL]):
        try:
            key=digest(c.issued)
            lab,sample,report=row(px,ctx,c,source["expected_context_coverage"][key],source["expected_identity"][key])
            if (lab.evidence.retrieved_at!=c.maturity or lab.evidence.retrieved_at+EMBARGO>planned[i+1].issued
                or sample.label_digest!=digest(lab) or sample.feature_digest!=digest(lab.snapshot)):
                raise ValueError("training label receipt or fingerprint mismatch")
            training.append(lab);support.append({"key":c.key,"status":"complete","sample":sample})
        except (ValueError,PermissionError,LookupError) as exc:
            support.append({"key":c.key,"status":"blocked","reason":str(exc)})
    return tuple(training),support

def freeze(plan):
    """No held-out label function is called by this phase."""
    if plan!=precommit(plan["variant"]):raise ValueError("changed calibration precommit")
    planned,px,ctx=_inputs(plan)
    training,support=_train(plan,px,ctx,planned)
    models={};models_issue={}
    if len(training)==TRAIN+CAL:
        with localcontext() as dc:
            dc.prec=28
            for p in ACTIVE:
                try:
                    train,cal=training[:TRAIN],training[TRAIN:]
                    a,b=_ridge(p,train)
                    residuals=tuple(x.realized-a-b*score(p,x.snapshot) for x in cal)
                    version="ridge-"+digest((p,H,TARGET,train,cal))[:32]
                    models[p]=(version,a,b,residuals)
                except (ValueError,ArithmeticError) as exc:models_issue[p]=str(exc)
    else:models_issue={p:"incomplete training/calibration" for p in ACTIVE}
    output=[]
    for c in planned[TRAIN+CAL:]:
        base={"key":c.key,"cohort":c,"snapshot_digest":None,"source_digest":None,"forecasts":[],"issues":[]}
        try:
            snapshot,meta,_,_=_issue(plan,px,ctx,c)
            base["snapshot_digest"]=digest(snapshot);base["source_digest"]=digest(meta)
            with localcontext() as dc:
                dc.prec=28
                for p in ACTIVE:
                    if p not in models:base["issues"].append({"profile":p,"reason":models_issue[p]});continue
                    version,a,b,residuals=models[p]
                    try:
                        f=Forecast(p,TARGET,H,c.issued,c.maturity,version,_distribution(a+b*score(p,snapshot),residuals))
                        base["forecasts"].append({"profile":p,"model_version":version,"points":f.scenarios,"forecast_key":f.key,"forecast_digest":digest(f)})
                    except (ValueError,ArithmeticError) as exc:base["issues"].append({"profile":p,"reason":str(exc)})
                for p,points in (("vidura",PASSIVE),("no_change",(Scenario(D(1),D(0)),))):
                    base["forecasts"].append({"profile":p,"model_version":"fictional-baseline-v1","points":points,"forecast_key":digest((p,c)),"forecast_digest":digest((p,c,points))})
        except (ValueError,PermissionError,LookupError) as exc:base["issues"].append({"profile":"all","reason":str(exc)})
        output.append(base)
    return plain({"plan_digest":digest(plan),"training_evidence":support,"training_digest":digest(training),
        "models":[{"profile":p,"version":v[0],"fit_digest":digest(v)} for p,v in models.items()],
        "holdouts":output,"heldout_labels_opened":False,"actual_data":False,"promotion_allowed":False})

def _points(raw):
    if type(raw) is not list or any(type(x) is not dict or set(x)!={"probability","expected_return"} for x in raw):raise ValueError("unexpected distribution fields")
    return Distribution(tuple(Scenario(D(x["probability"]),D(x["expected_return"])) for x in raw))

def _validate_frozen(plan,frozen):
    if frozen["plan_digest"]!=digest(plan) or frozen["heldout_labels_opened"] is not False:
        raise ValueError("unverified freeze phase")
    if [x["key"] for x in frozen["holdouts"]]!=plan["evaluation_roster"]:raise ValueError("missing or foreign frozen rows")
    versions={r["profile"]:r["version"] for r in frozen["models"]}
    for r in frozen["holdouts"]:
        c=_cohort(r["cohort"])
        if c.key!=r["key"]:raise ValueError("foreign frozen cohort")
        ps=[f["profile"] for f in r["forecasts"]]
        if len(ps)!=len(set(ps)) or any(p not in MODELS for p in ps):raise ValueError("duplicate or foreign forecasts")
        for f in r["forecasts"]:
            p=f["profile"];points=_points(f["points"]).points
            if p in ACTIVE:
                model=Forecast(p,TARGET,H,c.issued,c.maturity,f["model_version"],points)
                if f["model_version"]!=versions[p] or f["forecast_key"]!=model.key or f["forecast_digest"]!=digest(model):raise ValueError("forecast digest/version mismatch")
            else:
                expected=PASSIVE if p=="vidura" else (Scenario(D(1),D(0)),)
                if points!=expected or f["model_version"]!="fictional-baseline-v1" or f["forecast_key"]!=digest((p,c)) or f["forecast_digest"]!=digest((p,c,points)):
                    raise ValueError("fixed comparator mismatch")

def observe(plan,frozen):
    """Only invoked after frozen distributions are durably sealed."""
    _validate_frozen(plan,frozen)
    planned,px,ctx=_inputs(plan);cutoff=datetime.fromisoformat(plan["source"]["cutoff"])
    results=[]
    for i,(c,fr) in enumerate(zip(planned[TRAIN+CAL:],frozen["holdouts"])):
        record={"key":c.key,"status":"censored","reason":None,"label":None}
        try:
            if not fr["snapshot_digest"]:raise ValueError("issue evidence missing")
            if i==0 and plan["variant"]=="missing-label":raise ValueError("maturity label missing")
            source=plan["source"]
            requested=planned[TRAIN+CAL+1] if i==0 and plan["variant"]=="foreign-label" else c
            lookup=digest(requested.issued)
            lab,sample,report=row(px,ctx,requested,source["expected_context_coverage"][lookup],source["expected_identity"][lookup])
            receipt=cutoff+timedelta(seconds=1) if i==0 and plan["variant"]=="late-label" else lab.evidence.retrieved_at
            _,meta,_,_=_issue(plan,px,ctx,c)
            if (sample.cohort!=c or sample.feature_digest!=fr["snapshot_digest"] or digest(lab.snapshot)!=fr["snapshot_digest"]
                or digest(meta)!=fr["source_digest"] or lab.snapshot.target!=TARGET or lab.snapshot.horizon!=H
                or lab.observed!=c.maturity or sample.label_digest!=digest(lab)):
                raise ValueError("foreign or changed outcome/issue provenance")
            if not c.maturity<=receipt<cutoff:raise ValueError("late or premature outcome receipt")
            next_i=TRAIN+CAL+i+1
            if next_i<len(planned) and receipt+EMBARGO>planned[next_i].issued:raise ValueError("outcome receipt overlaps next cohort")
            if lab.realized!=D(report["maturity_price"])/D(report["issue_price"])-1:raise ValueError("price-derived label mismatch")
            record.update(status="observed",reason=None,label={"cohort":c,"target":TARGET,"realized_return":lab.realized,
                "feature_digest":digest(lab.snapshot),"label_digest":digest(lab),"evidence":lab.evidence,
                "receipt":receipt,"source_digest":sample.source_digest,"maturity_source":report["maturity_source"]})
        except (ValueError,PermissionError,LookupError) as exc:record["reason"]=str(exc)
        results.append(record)
    return plain({"frozen_digest":digest(frozen),"outcomes":results,"actual_data":False,"prospective":False})

def assess(plan,frozen,observed):
    _validate_frozen(plan,frozen)
    if observed["frozen_digest"]!=digest(frozen) or [r["key"] for r in observed["outcomes"]]!=plan["evaluation_roster"]:raise ValueError("outcome roster or freeze linkage mismatch")
    cutoff=datetime.fromisoformat(plan["source"]["cutoff"])
    matched=[];excluded=[];by_model={p:[] for p in MODELS}
    for fr,o in zip(frozen["holdouts"],observed["outcomes"]):
        c=_cohort(fr["cohort"])
        if o["status"]!="observed" or set(f["profile"] for f in fr["forecasts"])!=set(MODELS):
            excluded.append({"key":fr["key"],"outcome_status":o["status"],"reason":o["reason"] or "incomplete model/comparator roster"});continue
        l=o["label"];e=l["evidence"];y=D(l["realized_return"]);receipt=datetime.fromisoformat(l["receipt"])
        if (_cohort(l["cohort"])!=c or l["target"]!=TARGET or l["feature_digest"]!=fr["snapshot_digest"]
            or not c.maturity<=receipt<cutoff or e["synthetic"] is not True or not e["url"].startswith("fixture:")
            or e["content_sha256"]!=digest((TARGET,H,c.maturity,y))
            or datetime.fromisoformat(e["observed_at"])!=c.maturity or datetime.fromisoformat(e["retrieved_at"])!=receipt):
            raise ValueError("outcome evidence mismatch")
        matched.append(fr["key"])
        for f in fr["forecasts"]:
            x=scores(_points(f["points"]),y)
            by_model[f["profile"]].append({"key":fr["key"],"outcome_digest":digest(l),**x})
    reports={}
    for p,rs in by_model.items():
        reports[p]={"matched":len(rs),"mean":{m:mean([x[m] for x in rs]) if rs else None for m in (*METRICS,"absolute_error_of_mean")},
                    "reliability":reliability(rs,plan["evaluation_roster"]),"per_cohort":rs}
    comparisons=[]
    for p,h,b,m in plan["family"]:
        active=by_model[p];baseline=by_model[b]
        if h!=H:
            comparisons.append({"profile":p,"horizon":h,"baseline":b,"metric":m,"matched":0,"status":"blocked_no_composed_fold","p_value":None,"promotion_allowed":False});continue
        paired=[{"key":a["key"],"delta":a[m]-z[m]} for a,z in zip(active,baseline)]
        difference=mean([x["delta"] for x in paired]) if paired else None
        comparisons.append({"profile":p,"horizon":h,"baseline":b,"metric":m,"matched":len(paired),
                            "mean_paired_difference":difference,"descriptive_better":difference<0 if difference is not None else None,
                            "block_sensitivity":sensitivity(paired,"delta",plan["evaluation_roster"]),
                            "status":"insufficient_matched_and_unvalidated_dependence","p_value":None,"promotion_allowed":False})
    return plain({"observed_digest":digest(observed),"expected":VALID,"matched":len(matched),"matched_cohorts":matched,
                  "excluded":excluded,"models":reports,"comparisons":comparisons,
                  "family_size":FAMILY_SIZE,"tested_hypotheses":0,"bonferroni_alpha":POLICY["bonferroni_alpha"],
                  "minimum_matched_met":len(matched)>=MIN_MATCHED,"all_precommitted_matched":len(matched)==VALID,
                  "statistical_independence_proven":False,"prospective":False,"actual_data":False,"readiness":"NOT_READY",
                  "target_before_stop_probability":None,"promotion_allowed":False})

def run(root,phase="audit",variant="complete"):
    if phase not in ("audit","status"):raise ValueError("unknown calibration phase")
    root=Path(root)
    if root.is_symlink():raise ValueError("symlink calibration root")
    root.mkdir(parents=True,exist_ok=True);path=root/"calibration-gate.sqlite3"
    with lease(root/"calibration-gate.lock"):
        if any(x.name not in {"calibration-gate.sqlite3","calibration-gate.lock"} or x.is_symlink() for x in root.iterdir()):raise ValueError("foreign calibration state")
        if phase=="status" and not path.exists():raise ValueError("calibration roster not sealed")
        j=Journal(path)
        try:
            old=rows(j);plan=precommit(variant)
            if len(old)>4 or (phase=="status" and len(old)!=4):raise ValueError("incomplete or foreign calibration state")
            def seal(i,kind,value):
                nonlocal old
                if len(old)==i:append(j,kind,value,old);old=rows(j)
                elif old[i][1]!=kind or old[i][2]!=value:raise ValueError("changed sealed calibration evidence")
            seal(0,"plan",plan)
            frozen=freeze(plan);seal(1,"frozen",frozen)
            observed=observe(plan,frozen);seal(2,"observed",observed)
            result=assess(plan,frozen,observed);seal(3,"assessed",result)
            return {"schema":SCHEMA,"plan":plan,"frozen":frozen,"observed":observed,"assessment":result,"actual_data":False,"promotion_allowed":False}
        finally:j.close()
