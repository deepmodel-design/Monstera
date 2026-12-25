"""Integrated deterministic fictional universe -> fitted forecast -> review -> maturity.

A private experiment with exact phase replay and per-profile forecast journals.
No external provider, actual AI, licensed data, trade or strategy approval.
"""
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from collections import Counter
from .contracts import Horizon, digest
from .forecast_research import (ACTIVE, INTERVALS, DURATIONS, TRAIN, CAL, VALID,
                                PASSIVE, dataset, fit_and_forecast, _label, ev)
from .forecast import Forecast, ForecastJournal, fixture_rights
from .forecast_worker import PROFILES, _state, comparison
from .review_protocol import Case, Cycle, Primary, Review, Disposition, State, roster, plain
from .journal import Journal
from .ledger import rows, append
from .runner import lease
from .universe_demo import fixture_universe
from .universe import screen, LiquidityPolicy
from .native_windows import NATIVE_SCHEMA,NATIVE_VARIANTS,fixture_batch,compose
from .current_context import CONTEXT_SCHEMA,CONTEXT_VARIANTS,fixture_batch as context_batch,compose as compose_context,apply as apply_context

SCHEMA="fixture-integrated-experiment-v1"
PHASES=("manifest","fitted","frozen","reviewed","matured")
VARIANTS=("complete","faults",*NATIVE_VARIANTS,*CONTEXT_VARIANTS)

def native_variant(variant):return "native-complete" if variant in CONTEXT_VARIANTS else variant

def fixture_manifest(variant):
    if variant not in VARIANTS: raise ValueError("unknown fixture variant")
    u,at,bars=fixture_universe()
    q=screen(u,("NSE","BSE"),at,bars)
    if not q["coverage_complete"]: raise ValueError("incomplete universe fixture")
    identities={r.instrument.isin for r in q["rows"]}
    eligible={r.instrument.isin:r for r in q["eligible"]}
    members=[]
    for isin in sorted(identities):
        venue=[r for r in q["rows"] if r.instrument.isin==isin]
        issues=sorted({s for r in venue for s in r.issues})
        if isin in q["blocked_cross_venue"]:issues.append("cross_venue_veto")
        choice=eligible.get(isin)
        members.append({"target":"FIXTURE_"+isin,"isin":isin,"eligible":choice is not None,
            "selected_exchange":choice.instrument.exchange if choice else None,
            "selected_symbol":choice.instrument.symbol if choice else None,
            "liquidity_provenance":choice.provenance if choice else None,
            "venue_evidence":digest(venue),"issues":[] if choice else issues})
    if len(members)!=len(identities) or not eligible:raise ValueError("unexpected fixture membership")
    # Delisted symbols remain in historical source, not a currently listed case.
    retired=sorted({r.isin for r in u.records}-identities)
    grid=[(m["target"],h,p) for m in members for h in Horizon for p in PROFILES]
    manifest={"schema":SCHEMA,"variant":variant,"cutoff":at,
        "source_digest":digest((u.records,u.masters,u.restrictions,u.calendar.sessions,bars,LiquidityPolicy())),
        "screen_digest":digest(q),"venue_rows":len(q["rows"]),"members":members,
        "historical_excluded":retired,"grid":grid,"fold_counts":[TRAIN,CAL,VALID],
        "horizon_intervals":{h:INTERVALS[h] for h in Horizon},
        "comparator":"fictional-passive-v1","actual_data":False,"promotion_allowed":False}
    if variant in (*NATIVE_VARIANTS,*CONTEXT_VARIANTS):
        manifest["schema"]=NATIVE_SCHEMA
        manifest["native_sources"]={m["target"]:fixture_batch(m["isin"],m["selected_exchange"],m["selected_symbol"],at,native_variant(variant)).fingerprint
                                    for m in members if m["eligible"]}
        manifest["current_windows"]="native-fixture";manifest["historical_folds"]="toy-snapshot-v1";manifest["context"]="toy-context-v1"
    if variant in CONTEXT_VARIANTS:
        manifest["schema"]=CONTEXT_SCHEMA;manifest["context"]="point-in-time-fixture-v1"
        manifest["context_sources"]={m["target"]:context_batch(m["isin"],at,variant).fingerprint for m in members if m["eligible"]}
    return plain(manifest)

def build(manifest):
    """Exact derived case grid, no prospective labels. Expected deterministic fixtures."""
    from datetime import datetime
    at=datetime.fromisoformat(manifest["cutoff"])
    cases=[]; predictions={}; observations={}; review_cases=[]
    for member in manifest["members"]:
        target=member["target"];native=None;context=None
        if member["eligible"] and manifest["variant"] in (*NATIVE_VARIANTS,*CONTEXT_VARIANTS):
            batch=fixture_batch(member["isin"],member["selected_exchange"],member["selected_symbol"],at,native_variant(manifest["variant"]))
            if batch.fingerprint!=manifest["native_sources"][target]:raise ValueError("native precommit mismatch")
            native=compose(batch)
        if member["eligible"] and manifest["variant"] in CONTEXT_VARIANTS:
            raw=context_batch(member["isin"],at,manifest["variant"])
            if raw.fingerprint!=manifest["context_sources"][target]:raise ValueError("context precommit mismatch")
            context=compose_context(raw)
        for h in Horizon:
            common=None;blocked=None;hist=None;s=None;seed=None
            if not member["eligible"]:
                blocked="universe_ineligible"
            else:
                hist,s,seed=dataset(target,h,at)
                # Two explicit injected defects exercise missing data and late folds.
                if manifest["variant"]=="faults" and h==Horizon.SWING:
                    try:replace(s,windows=s.windows[:-1])
                    except ValueError:blocked="required_interval_missing"
                    else:raise AssertionError("incomplete snapshot accepted")
                windows=s.windows[:-1] if blocked=="required_interval_missing" else s.windows
                native_meta=None
                if native is not None:
                    available={w.interval:w for w in native.windows}
                    windows=tuple(available[i] for i in INTERVALS[h] if i in available)
                    gaps={i:reason for i,reason in native.issues if i in INTERVALS[h]}
                    if tuple(w.interval for w in windows)!=INTERVALS[h] or gaps:
                        blocked="native_evidence_invalid"
                    else:s=replace(s,windows=windows)
                    native_meta={"source_digest":native.source_digest,"proofs":[p for p in native.proofs if p["interval"] in INTERVALS[h]],"issues":gaps}
                if context is not None:
                    if context.features is None or context.issues:blocked=blocked or "context_evidence_invalid"
                    elif blocked is None:s=apply_context(s,context)
                common={"snapshot":digest(s) if blocked is None else None,
                         "attempted_windows":digest(windows),"windows":{w.interval:w.evidence.content_sha256 for w in windows},
                         "context":s.context.content_sha256,"train":digest(hist[:TRAIN]),
                         "calibration":digest(hist[TRAIN:TRAIN+CAL]),"holdout":digest(hist[TRAIN+CAL:])}
                if native_meta is not None:common["native"]=native_meta
                if context is not None:
                    common["context_proof"]={"proof":context.proof,"issues":context.issues}
                    if blocked is not None:common["context"]=None
            for p in PROFILES:
                key=digest((p,target,h));f=None;m=None;reason=blocked;attempted_holdout=None
                if reason is None:
                    if p=="vidura":
                        f=Forecast(p,target,h,s.issued,s.maturity,"fictional-passive-v1",PASSIVE)
                    else:
                        selected=hist
                        if manifest["variant"]=="faults" and h==Horizon.SHORT and p=="bheema":
                            selected=hist[:-1]+(hist[-2],) # chronology rejects overlap
                        attempted_holdout=digest(selected[TRAIN+CAL:])
                        try:f,m=fit_and_forecast(p,selected,s)
                        except ValueError:reason="fit_or_chronology_invalid"
                # Keep blocked rows in the case grid. Valid numerical rejects are frozen too.
                row={"case":key,"profile":p,"target":target,"horizon":h,"issued":at,
                     "maturity":at+DURATIONS[h],"input":common,"attempted_holdout":attempted_holdout,"blocked":reason,
                     "model_report":m,"forecast":f,"forecast_key":f.key if f else None}
                if f:
                    evidence=digest((digest(manifest),row))
                    predictions[(p,f.key)]=(f,evidence)
                    observations[(target,h)]=(s,seed)
                if p!="vidura":
                    passed=bool(m and m["shortlisted"])
                    model=f.model_version if f else "fixture-blocked"
                    c=Case(p,target,h,model,digest((digest(manifest),row)),at,
                           at+timedelta(minutes=10 if h==Horizon.INTRADAY else 120),
                           (reason not in ("required_interval_missing","native_evidence_invalid","context_evidence_invalid"),
                            reason!="fit_or_chronology_invalid",passed,reason!="universe_ineligible"),
                           "candidate" if passed else "uncertain" if reason and reason!="universe_ineligible" else "routine")
                    row["review_case_digest"]=c.fingerprint
                    review_cases.append(c)
                else:row["review_case_digest"]=None
                cases.append(plain(row))
    if [(x["target"],x["horizon"],x["profile"]) for x in cases]!=[tuple(v) for v in manifest["grid"]]:
        raise AssertionError("case coverage mismatch")
    return cases,predictions,observations,review_cases

def expected_review(manifest,cases,review_cases):
    """Explicit fixture role doubles; no real AI or reviewer quality claim."""
    seed=digest((manifest["schema"],digest(manifest),"review-seed"))
    spec=roster(review_cases,seed);st=State(spec)
    by_key={x["case"]:x for x in cases}
    primary=[];replies={}
    for c in review_cases:
        row=by_key[c.key]
        # Objective exclusions are ordinary rejection test doubles, not
        # missing uncertain inputs or fabricated numerical/AI results.
        if row["blocked"] and row["blocked"]!="universe_ineligible":continue
        disposition=Disposition.FINAL if row["model_report"] and row["model_report"]["shortlisted"] else Disposition.REJECT
        primary.append(Primary(c.key,c.fingerprint,1,None,digest(("fixture-primary",c.fingerprint)),
                               disposition,c.issued+timedelta(minutes=1)))
    phases={"primary-1":primary}
    st.advance("primary-1",[plain(x) for x in sorted(primary,key=lambda x:x.case)])
    for k in st.required[1]:
        if k in st.p[1]:
            p=st.p[1][k]
            replies[k]=Review(k,p.fingerprint,digest(("fixture-sol",p.fingerprint)),True,p.at+timedelta(minutes=1))
    phases["sol-1"]=list(replies.values())
    st.advance("sol-1",[plain(x) for x in sorted(replies.values(),key=lambda x:x.case)])
    for phase in ("primary-2","sol-2"):
        phases[phase]=[];st.advance(phase,[])
    return spec,phases,st

def _expected_forecast(f,evidence):
    return plain({"key":f.key,"profile":f.profile,"target":f.target,"horizon":f.horizon,
                  "issued":f.issued,"maturity":f.maturity,"model_version":f.model_version,
                  "scenarios":f.scenarios,"evidence_hash":evidence})

def _expected_outcome(f,label):
    return plain({"key":f.key,"profile":f.profile,"observed_at":label.observed,
                  "realized_return":label.realized,"evidence_hash":label.evidence.content_sha256})

class Experiment:
    def __init__(self,root):
        self.root=Path(root)
        self.path=self.root/"experiment.sqlite3"
        self.review=Cycle(self.root/"review")
    def _validate_root(self):
        allowed={"experiment.sqlite3","experiment.lock","review",*PROFILES}
        if any(p.name not in allowed or p.is_symlink() for p in self.root.iterdir()):
            raise ValueError("foreign experiment workspace")
        for p in (*PROFILES,"review"):
            folder=self.root/p
            names={"fixture-review.sqlite3","fixture-review.lock"} if p=="review" else {"forecast.sqlite3"}
            if folder.exists() and (not folder.is_dir() or any(x.name not in names or x.is_symlink() for x in folder.iterdir())):
                raise ValueError("foreign experiment journal")
    def _read(self,j):
        old=rows(j)
        if tuple(r[1] for r in old)!=PHASES[:len(old)] or len(old)>len(PHASES):
            raise ValueError("registry phase order mismatch")
        return old
    def _review_check(self,spec,expected,required):
        if not self.review.path.is_file():
            if required:raise ValueError("sealed review absent")
            return
        actual=self.review.state()
        if actual.spec!=spec or any(actual.history[k]!=expected.history[k] for k in actual.history):
            raise ValueError("foreign or altered review evidence")
        if required and actual.history!=expected.history:raise ValueError("review incomplete")
    def _journal_check(self,predictions,observations,freeze_required,may_observe,mature_required):
        # Never generate any prospective outcome before the frozen and reviewed phase seals.
        states={p:_state(self.root,p) for p in PROFILES}
        has_outcome=any(oo for _,oo in states.values())
        labels={k:_label(*v) for k,v in observations.items()} if may_observe and (has_outcome or mature_required) else {}
        for profile in PROFILES:
            ff,oo=states[profile]
            expected={k:(f,e) for (p,k),(f,e) in predictions.items() if p==profile}
            if not set(ff)<=set(expected) or any(v!=_expected_forecast(*expected[k]) for k,v in ff.items()):
                raise ValueError("foreign or altered forecast")
            if freeze_required and set(ff)!=set(expected):raise ValueError("frozen cohort incomplete")
            if oo and not may_observe:raise ValueError("outcome before full freeze and review")
            if not set(oo)<=set(ff) or any(v!=_expected_outcome(expected[k][0],labels[(expected[k][0].target,expected[k][0].horizon)]) for k,v in oo.items()):
                raise ValueError("foreign or altered outcome")
            if mature_required and set(oo)!=set(expected):raise ValueError("mature cohort incomplete")
        return labels
    def _validated(self,j,variant):
        old=self._read(j)
        manifest=fixture_manifest(variant)
        if old and old[0][2]!=manifest:raise ValueError("sealed experiment manifest changed")
        if not old:
            if any(x.name not in {"experiment.sqlite3","experiment.lock"} for x in self.root.iterdir()):
                raise ValueError("unregistered forecast or review state")
        cases,predictions,obs,review_cases=build(manifest)
        spec,phases,expected=expected_review(manifest,cases,review_cases)
        fit_payload={"manifest":digest(manifest),"cases":cases,"review_roster":digest(spec)}
        freeze_payload={"fitted":digest(fit_payload),"forecasts":sorted([digest(_expected_forecast(f,e)) for f,e in predictions.values()])}
        review_payload={"frozen":digest(freeze_payload),"review":digest((expected.spec,expected.history)),
                        "summary":digest(expected.summary())}
        payloads=[manifest,fit_payload,freeze_payload,review_payload]
        for i in range(min(len(old),4)):
            if old[i][2]!=payloads[i]:raise ValueError("registry evidence changed")
        if len(old)<2 and any((self.root/p).exists() for p in (*PROFILES,"review")):
            raise ValueError("unsealed fit evidence")
        if len(old)<3 and self.review.path.exists():raise ValueError("review before freeze seal")
        self._review_check(spec,expected,len(old)>=4)
        labels=self._journal_check(predictions,obs,len(old)>=3,len(old)>=4,len(old)>=5)
        if len(old)>=5:
            mature_payload={"reviewed":digest(review_payload),
                            "outcomes":sorted(digest(_expected_outcome(f,labels[(f.target,f.horizon)])) for f,e in predictions.values())}
            if old[4][2]!=mature_payload:raise ValueError("mature registry mismatch")
        return old,payloads,cases,predictions,obs,review_cases,spec,phases,expected
    def run(self,phase,variant="complete"):
        if phase not in ("freeze","review","mature","status"):raise ValueError("invalid phase")
        if self.root.is_symlink():raise ValueError("symlink experiment root")
        self.root.mkdir(parents=True,exist_ok=True)
        with lease(self.root/"experiment.lock"):
            self._validate_root()
            if phase=="status" and not self.path.is_file():raise ValueError("experiment not sealed")
            j=Journal(self.path)
            try:
                initial=self._read(j)
                if not initial and phase=="freeze":
                    if any(x.name not in {"experiment.sqlite3","experiment.lock"} for x in self.root.iterdir()):
                        raise ValueError("unregistered forecast or review state")
                    append(j,"manifest",fixture_manifest(variant),initial)
                elif not initial:
                    raise ValueError("experiment manifest not sealed")
                old,payloads,cases,predictions,obs,review_cases,spec,phases,expected=self._validated(j,variant)
                if phase=="freeze":
                    if len(old)>3:raise ValueError("cannot freeze reviewed or matured experiment")
                    for i in range(len(old),2):
                        append(j,PHASES[i],payloads[i],old);old=self._read(j)
                    if len(old)==2:
                        for (p,k),(f,e) in predictions.items():
                            ff,_=_state(self.root,p)
                            if k not in ff:ForecastJournal(self.root,p,fixture_rights()).freeze(f,ev(f.issued,"experiment-input",e),f.issued)
                        self._journal_check(predictions,obs,True,False,False)
                        append(j,"frozen",payloads[2],old)
                elif phase=="review":
                    if len(old)<3 or len(old)>4:raise ValueError("freeze full experiment before review")
                    if len(old)==3:
                        self.review.begin(review_cases,spec["seed"])
                        for stage,records in phases.items():self.review.commit(stage,records)
                        self._review_check(spec,expected,True)
                        append(j,"reviewed",payloads[3],old)
                elif phase=="mature":
                    if len(old)<4:raise ValueError("freeze and review full experiment before outcome")
                    if len(old)==4:
                        labels={k:_label(*v) for k,v in obs.items()}
                        for (p,k),(f,e) in sorted(predictions.items(),key=lambda x:x[1][0].maturity):
                            _,oo=_state(self.root,p);label=labels[(f.target,f.horizon)]
                            if k not in oo:ForecastJournal(self.root,p,fixture_rights()).observe(k,f.target,f.horizon,label.observed,label.realized,label.evidence,label.observed)
                        self._journal_check(predictions,obs,True,True,True)
                        append(j,"matured",{"reviewed":digest(payloads[3]),"outcomes":sorted(digest(_expected_outcome(f,labels[(f.target,f.horizon)])) for f,e in predictions.values())},old)
                old,_,cases,predictions,_,_,_,_,expected=self._validated(j,variant)
                return self._summary(old,cases,expected)
            finally:j.close()
    def _summary(self,old,cases,expected):
        phase=old[-1][1] if old else "not_started"
        manifest=old[0][2] if old else None
        reviewed=set()
        statuses={}
        if len(old)>=4:
            statuses={r["case"]:r for r in expected.summary()["results"]}
            reviewed={k for k,v in statuses.items() if v["status"]=="fixture_candidate_reviewed"}
        detail=[]
        for row in cases:
            r=dict(row);r["review"]=statuses.get(r["case"])
            r["fixture_reviewed_candidate"]=r["case"] in reviewed
            r["qualification"]="NOT_READY"
            detail.append(r)
        counts=Counter("blocked:"+r["blocked"] if r["blocked"] else "fitted_or_passive" for r in cases)
        observed=comparison(self.root) if len(old)>=3 else None
        expected_cohorts=len(manifest["members"])*len(Horizon) if manifest else 0
        matched=sum(r["matched"] for r in observed["horizons"]) if observed else 0
        coverage=[]
        for h in Horizon:
            selected=[r for r in cases if r["horizon"]==h]
            matched_h=next((r["matched"] for r in observed["horizons"] if r["horizon"]==h),0) if observed else 0
            total_h=len({r["target"] for r in selected})
            coverage.append({"horizon":h,"planned_cohorts":total_h,"matched":matched_h,"unscored":total_h-matched_h,
                "blocked_cases":sum(r["blocked"] is not None for r in selected)})
        return {"schema":manifest["schema"] if manifest else SCHEMA,"phase":phase,"actual_data":False,"promotion_allowed":False,
                "manifest":manifest,"case_counts":dict(counts),"planned_cases":len(cases),
                "expected_cohorts":expected_cohorts,"matched_cohorts":matched,"unscored_cohorts":expected_cohorts-matched,
                "fixture_reviewed_candidates":len(reviewed),"real_approvals":0,"model_calls":0,
                "review_summary":expected.summary() if len(old)>=4 else None,"comparison":observed,
                "cohort_coverage":coverage,"cases":detail}
