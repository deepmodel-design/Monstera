"""Fictional historical-source/fold audit. No fitting or real-data authorization.

Temporal disjointness is necessary, not proof of statistically independent returns.
The operational rolling fetch is not a historical research archive.
"""
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from collections import Counter
from bisect import bisect_left
from pathlib import Path
from decimal import Decimal as D
from .contracts import Horizon, aware, digest
from .forecast_research import TRAIN,CAL,VALID,DURATIONS,INTERVALS,Snapshot,Label,ev
from .native_windows import fixture_batch as native_batch,compose as native_compose,_ohlcv
from .current_context import fixture_batch as context_batch,compose as context_compose
from .universe import IST,Universe,Calendar
from .universe_demo import fixture_universe
from .feed import parse_candles
from .candle_quality import aggregate_completed_prefix
from .experiment_registry import fixture_manifest
from .forecast_worker import PROFILES
from .review_protocol import plain
from .journal import Journal
from .ledger import rows,append
from .runner import lease

SCHEMA="fixture-historical-feasibility-v1"
MINIMUM=(TRAIN,CAL,VALID)
EMBARGO=timedelta(days=1) # prior toy sampling stride; conservative precommit, not validated optimum
START=date(2016,12,24)
END=date(2026,12,24)
AUDIT_CUTOFF=datetime.combine(END,time(15,30),IST)
OPERATIONAL={"1m":20,"15m":125,"day_calendar_years":10}
WARMUP={"1m":5,"5m":20,"15m":60,"60m":125} # candidate lookbacks, not permission to shrink

@dataclass(frozen=True,slots=True)
class Day:
    day:date
    opens:datetime|None
    closes:datetime|None
    def __post_init__(self):
        if (self.opens is None)!=(self.closes is None):raise ValueError("partial calendar row")
        if self.opens:
            aware(self.opens);aware(self.closes)
            if not self.opens<self.closes or self.opens.astimezone(IST).date()!=self.day or self.closes.astimezone(IST).date()!=self.day:
                raise ValueError("invalid session bounds")

@dataclass(frozen=True,slots=True)
class Cohort:
    horizon:Horizon
    issued:datetime
    maturity:datetime
    def __post_init__(self):
        aware(self.issued);aware(self.maturity)
        if not isinstance(self.horizon,Horizon) or self.maturity-self.issued!=DURATIONS[self.horizon]:
            raise ValueError("fixed horizon maturity required")
    @property
    def key(self):return digest(self)

@dataclass(frozen=True,slots=True)
class Sample:
    target:str
    cohort:Cohort
    feature_receipt:datetime
    label_receipt:datetime
    feature_digest:str
    label_digest:str
    source_digest:str
    def __post_init__(self):
        aware(self.feature_receipt);aware(self.label_receipt)
        if not self.target.startswith("FIXTURE_"):raise PermissionError("fictional target only")
        if self.feature_receipt>self.cohort.issued or self.label_receipt<self.cohort.maturity:
            raise ValueError("late feature or prematurely available label")
        for x in (self.feature_digest,self.label_digest,self.source_digest):
            if not isinstance(x,str) or len(x)!=64 or any(c not in "0123456789abcdef" for c in x):
                raise ValueError("exact evidence fingerprint required")

def days(start,end):
    while start<=end:
        yield start
        start+=timedelta(days=1)

def calendar(start=START,end=END):
    """Explicit simplified fictional weekday sessions, not NSE holiday data."""
    return tuple(Day(d,datetime.combine(d,time(9,15),IST),datetime.combine(d,time(15,30),IST))
                 if d.weekday()<5 else Day(d,None,None) for d in days(start,end))

def _calendar_map(cal,start,end):
    if type(cal) is not tuple or tuple(row.day for row in cal)!=tuple(days(start,end)):
        raise ValueError("complete explicit calendar required, not inferred holidays")
    if any(type(x) is not Day for x in cal):raise ValueError("typed calendar required")
    return {r.day:r for r in cal}

def candidates(cal,h,cutoff,start=START,end=END):
    """Predeclared issue grid: intraday half-hour from 09:30, others 09:30.
    Maturity must be exact elapsed duration AND a known session timestamp;
    never move a weekend/holiday target to a different day silently.
    """
    aware(cutoff);lookup=_calendar_map(cal,start,end)
    if not start<=cutoff.astimezone(IST).date()<=end:raise ValueError("cutoff outside explicit calendar")
    if not isinstance(h,Horizon):raise ValueError("typed horizon required")
    output=[];skips=Counter()
    for session in cal:
        if session.opens is None:continue
        t=session.opens+timedelta(minutes=15)
        while t<session.closes and t<cutoff:
            maturity=t+DURATIONS[h]
            target_session=lookup.get(maturity.astimezone(IST).date())
            if maturity>=cutoff:skips["unmatured_at_cutoff"]+=1
            elif not target_session or not target_session.opens or not target_session.opens<=maturity<=target_session.closes:
                skips["closed_or_outside_exact_maturity"]+=1
            else:output.append(Cohort(h,t,maturity))
            if h!=Horizon.INTRADAY:break
            t+=timedelta(minutes=30)
    return tuple(output),dict(skips)

def disjoint(roster,embargo=EMBARGO):
    """Earliest-finish interval scheduling, maximum cardinality given fixed gap.
    No statistical independence claim. No selection based on label values.
    """
    if embargo<timedelta(0):raise ValueError("negative embargo")
    ordered=sorted(roster,key=lambda x:(x.maturity,x.issued,x.key))
    if len({x.key for x in ordered})!=len(ordered):raise ValueError("duplicate cohort")
    selected=[];last=None
    for c in ordered:
        if last is None or (last<c.issued and last+embargo<=c.issued):
            selected.append(c);last=c.maturity
    return tuple(selected)

def _month_after(d,n):
    idx=d.year*12+d.month-1+n
    y,m=divmod(idx,12)
    return date(y,m+1,1)

def report_plan(cal,h,cutoff):
    roster,skips=candidates(cal,h,cutoff)
    # The most generous source planning branch supplies ten years of every
    # required interval (NOT the proposed rolling Kite request or permission).
    sessions=[s.day for s in cal if s.opens and s.closes<=cutoff]
    warm=max((WARMUP[i] for i in INTERVALS[h] if i in WARMUP),default=0)
    warmday=sessions[warm] if warm and len(sessions)>warm else END+timedelta(days=1) if warm else START
    # Minimum toy current window for long horizon needs 21 complete months;
    # we still separately show full ten-year daily-context case.
    if h==Horizon.LONG:warmday=max(warmday,_month_after(START.replace(day=1),22))
    generous=tuple(c for c in roster if c.issued.astimezone(IST).date()>=warmday)
    upper=disjoint(roster,timedelta(0))
    accepted=disjoint(generous)
    # Planned current rolling acquisition: 125 prior 15m source sessions
    # for required hourly context and 20 prior 1m for 5m; these earliest
    # dates are conditional planning arithmetic, not observed coverage.
    # All four horizons also require the daily 10-year archive for full
    # per-issue context if interpreted as a feature lookback. This is an
    # explicit conservative alternative, not a new owner requirement.
    hourly_start=sessions[-OPERATIONAL["15m"]] if len(sessions)>=OPERATIONAL["15m"] else END+timedelta(days=1)
    rolling=[]
    for c in generous:
        issue=c.issued.astimezone(IST).date()
        if any(x in INTERVALS[h] for x in ("15m","60m")):
            past125=max(0,bisect_left(sessions,issue)-bisect_left(sessions,hourly_start))
            if past125<WARMUP["60m"]:continue
        rolling.append(c)
    full_daily_from=date(START.year+10,START.month,START.day)
    daily_full=sum(c.issued.astimezone(IST).date()>=full_daily_from for c in roster) if "day" in INTERVALS[h] else None
    chosen=accepted[:sum(MINIMUM)]
    enough=len(chosen)==sum(MINIMUM)
    plan={"horizon":h,"intervals":INTERVALS[h],"duration_seconds":int(DURATIONS[h].total_seconds()),
          "minimum_folds":MINIMUM,"embargo_seconds":int(EMBARGO.total_seconds()),
          "raw_matured_grid":len(roster),"grid_skips":skips,
          "disjoint_ceiling_on_grid_no_embargo":len(upper),
          "elapsed_duration_upper_bound":int((cutoff-datetime.combine(START,time.min,IST))//DURATIONS[h]),
          "warmup_sessions":warm,"first_eligible_day":warmday,"warmup_eligible_grid":len(generous),
          "nonoverlap_with_embargo":len(accepted),"shortfall":max(0,sum(MINIMUM)-len(chosen)),
          "conditional_rolling_source_grid":len(rolling),"conditional_rolling_nonoverlap":len(disjoint(rolling)),
          "daily_full_ten_year_context_grid":daily_full,
          "roster_digest":digest(roster),"disjoint_digest":digest(accepted),
          "hypothetical_selected":[{"fold":"train" if i<TRAIN else "calibration" if i<TRAIN+CAL else "holdout",
                                     "cohort":c,"key":c.key} for i,c in enumerate(chosen)],
          "time_feasible_only":enough,"statistically_independent_proven":False,
          "production_ready":False,"blockers":["unverified full source and permissions","no complete composed historical evidence",
               *(["insufficient nonoverlap matured outcomes"] if not enough else [])]}
    return plain(plan)

def validate_samples(target,planned,samples,cutoff,embargo=EMBARGO):
    """An exact complete roster or explicit shortfall. Receipt gaps are not ignored."""
    aware(cutoff)
    if type(planned) is not tuple or type(samples) is not tuple:raise ValueError("immutable roster and samples")
    if any(type(c) is not Cohort for c in planned) or len({c.horizon for c in planned})>1:
        raise ValueError("single-horizon exact cohort roster required")
    if any(type(s) is not Sample or s.target!=target for s in samples):raise ValueError("foreign sample")
    if len({c.key for c in planned})!=len(planned) or len({s.cohort.key for s in samples})!=len(samples):
        raise ValueError("duplicate cohort")
    expected={c.key:c for c in planned};received={s.cohort.key:s for s in samples}
    if not set(received)<=set(expected):raise ValueError("foreign cohort")
    if planned!=disjoint(planned,embargo):raise ValueError("overlapping or unordered planned labels")
    for idx,c in enumerate(planned):
        s=received.get(c.key)
        if c.maturity>=cutoff:raise ValueError("unmatured planned label")
        if s:
            if s.cohort!=c or s.label_receipt>=cutoff:raise ValueError("foreign or late label")
            # A label must actually be available BEFORE next feature cutoff.
            next_i=idx+1
            if next_i<len(planned) and (s.label_receipt>=planned[next_i].issued or s.label_receipt+embargo>planned[next_i].issued):
                raise ValueError("label receipt overlaps later feature cutoff")
    return {"expected":len(planned),"received":len(samples),"missing":sorted(set(expected)-set(received)),
            "complete":len(planned)==sum(MINIMUM) and len(samples)==len(planned),
            "statistically_independent_proven":False,"production_ready":False}

def _historical_batch(base,cutoff):
    """Same fixed fictional session, distinct prefix actually received at cutoff."""
    if cutoff.astimezone(IST).date()!=END or not base.cutoff<=cutoff<=AUDIT_CUTOFF:
        raise ValueError("bounded historical slice cutoff outside fixture session")
    session=next(s for s in base.sessions if s.date==END)
    n=int((cutoff-session.opens).total_seconds()//60)
    current=tuple(((session.opens+timedelta(minutes=i)).isoformat(),*_ohlcv(END,i,i+1)) for i in range(n))
    return replace(base,cutoff=cutoff,received=cutoff,minute_rows=base.minute_rows[:-1]+((END,current),))

def _boundary_bar(batch,cutoff):
    source,_,_=fixture_universe()
    session=next(s for s in batch.sessions if s.date==END)
    u=Universe(batch.records,(),(),Calendar(batch.sessions),source.rights)
    raw=batch.minute_rows[-1][1]
    parsed=parse_candles({"status":"success","data":{"candles":raw}},u,batch.exchange,batch.isin,batch.token,cutoff,batch.received,"fixture",1)
    completed=aggregate_completed_prefix(parsed,session.opens,session.closes,1,1,cutoff,batch.minute_coverage)
    if not completed or completed[-1].at+timedelta(minutes=1)!=cutoff:raise ValueError("missing exact cutoff price")
    return completed[-1]

def historical_slice(member):
    """Three actual native/point-in-time SAME-DAY fixture snapshots and prices.
    These deliberately do not satisfy the one-day fold embargo or 42-row minimum.
    No model fitting, because they are only a bounded historical evidence slice.
    """
    _,at,_=fixture_universe()
    base=native_batch(member["isin"],member["selected_exchange"],member["selected_symbol"],at)
    target=member["target"];result=[]
    for minutes in (0,45,90):
        issued=at+timedelta(minutes=minutes);maturity=issued+DURATIONS[Horizon.INTRADAY]
        cohort=Cohort(Horizon.INTRADAY,issued,maturity)
        issue_batch=_historical_batch(base,issued);mature_batch=_historical_batch(base,maturity)
        native=native_compose(issue_batch);context=context_compose(context_batch(member["isin"],issued))
        if native.issues or context.issues or context.features is None:raise ValueError("historical fixture evidence unavailable")
        by_interval={w.interval:w for w in native.windows};f,m,n=context.features
        snapshot=Snapshot(target,Horizon.INTRADAY,issued,maturity,tuple(by_interval[i] for i in INTERVALS[Horizon.INTRADAY]),
                          f,m,n,ev(issued,"historical-context",digest((target,issued,f,m,n))))
        a,b=_boundary_bar(issue_batch,issued),_boundary_bar(mature_batch,maturity)
        if mature_batch.minute_rows[-1][1][:len(issue_batch.minute_rows[-1][1])]!=issue_batch.minute_rows[-1][1]:
            raise ValueError("historical prefix rewritten")
        realized=b.close/a.close-D(1)
        label=Label(snapshot,maturity,realized,ev(maturity,"historical-price-label",digest((target,Horizon.INTRADAY,maturity,realized))))
        provenance=digest((issue_batch.fingerprint,mature_batch.fingerprint,digest(a),digest(b),context.proof))
        observation=Sample(target,cohort,issued,maturity,digest(snapshot),digest(label),provenance)
        result.append({"sample":observation,"snapshot":digest(snapshot),"context_proof":context.proof,
                       "window_proofs":[p for p in native.proofs if p["interval"] in INTERVALS[Horizon.INTRADAY]],
                       "issue_price":a.close,"issue_bar":digest(a),"maturity_price":b.close,"maturity_bar":digest(b),
                       "realized_return":realized,"label":digest(label),"feature_cutoff_source":issue_batch.fingerprint,
                       "maturity_source":mature_batch.fingerprint})
    return result

def precommit():
    manifest=fixture_manifest("context-complete");cal=calendar()
    return plain({"schema":SCHEMA,"source_manifest":digest(manifest),"members":manifest["members"],
                  "calendar_start":START,"calendar_end":END,"audit_cutoff":AUDIT_CUTOFF,"calendar_digest":digest(cal),
                  "operational_planning":OPERATIONAL,"per_interval_warmup":WARMUP,
                  "plans":[report_plan(cal,h,AUDIT_CUTOFF) for h in Horizon],
                  "slice_issue_offsets_minutes":[0,45,90]})

def audit(plan=None):
    plan=precommit() if plan is None else plan
    plans=plan["plans"];by_h={p["horizon"]:p for p in plans};members=plan["members"]
    slices={m["target"]:historical_slice(m) for m in members if m["eligible"]}
    gates={}
    for target,slice_rows in slices.items():
        samples=tuple(r["sample"] for r in slice_rows)
        slice_roster=disjoint(tuple(s.cohort for s in samples))
        accepted=tuple(s for s in samples if s.cohort in slice_roster)
        slice_gate=validate_samples(target,slice_roster,accepted,AUDIT_CUTOFF)
        # Validate against the *precommitted* theoretical fold roster, never
        # reselect it after seeing available outcomes. Unmatched slice remains
        # useful proof of source/label composition but not training coverage.
        coverage={}
        for hp in plans:
            planned=tuple(Cohort(Horizon(x["cohort"]["horizon"]),datetime.fromisoformat(x["cohort"]["issued"]),
                                 datetime.fromisoformat(x["cohort"]["maturity"])) for x in hp["hypothetical_selected"])
            relevant=tuple(s for s in samples if s.cohort in planned)
            coverage[hp["horizon"]]=validate_samples(target,planned,relevant,AUDIT_CUTOFF)
        gates[target]={"historical_slice_count":len(samples),"slice_with_embargo_count":len(slice_roster),
                       "slice_gate":slice_gate,"precommitted_fold_coverage":coverage}
    # No completed history in the actual experiment: three-snapshot slice is
    # not full folds. Keep all targets/horizons/profiles in explicit status.
    cases=[]
    for m in members:
        for h in Horizon:
            for p in PROFILES:
                hp=by_h[h]
                reason="universe_ineligible" if not m["eligible"] else "insufficient_nonoverlap" if not hp["time_feasible_only"] else "full_historical_evidence_missing"
                cases.append({"target":m["target"],"horizon":h,"profile":p,"status":"NOT_READY","reason":reason})
    return plain({"schema":SCHEMA,"calendar_start":START,"calendar_end":END,"audit_cutoff":AUDIT_CUTOFF,
                  "calendar_digest":plan["calendar_digest"],"plan_digest":digest(plan),"calendar_notice":"explicit simplified fictional weekdays, not exchange verified",
                  "source_manifest":plan["source_manifest"],"operational_planning":OPERATIONAL,"per_interval_warmup":WARMUP,
                  "plans":plans,"historical_source_slices":slices,"historical_evidence_gates":gates,"cases":cases,"model_calls":0,"fitted_models":0,
                  "actual_data":False,"promotion_allowed":False,
                  "limitations":["disjoint labels do not prove independent returns","ten-year all-interval archive is optimistic and unauthorized",
                                 "full ten-year rolling daily feature interpretation leaves no matured grid from same ten years",
                                 "three intraday snapshots and exact bar labels are not fold coverage or calibrated performance"]})

def run(root,phase="audit"):
    """Immutable reproducible audit, separate from all earlier experiment schemas."""
    root=Path(root)
    if phase not in ("audit","status"):raise ValueError("unknown historical audit phase")
    if root.is_symlink():raise ValueError("symlink audit root")
    root.mkdir(parents=True,exist_ok=True)
    path=root/"historical.sqlite3"
    with lease(root/"historical.lock"):
        if any(x.name not in {"historical.lock","historical.sqlite3"} or x.is_symlink() for x in root.iterdir()):
            raise ValueError("foreign historical state")
        if phase=="status" and not path.exists():raise ValueError("audit not sealed")
        j=Journal(path)
        try:
            old=rows(j);plan=precommit()
            if not old:
                if phase=="status":raise ValueError("audit not sealed")
                append(j,"historical-plan",plan,old);old=rows(j)
            if len(old)>2 or old[0][1]!="historical-plan" or old[0][2]!=plan:
                raise ValueError("historical plan semantic mismatch")
            if len(old)==1 and phase=="status":raise ValueError("historical plan sealed; audit not complete")
            value=audit(plan)
            if len(old)==1:append(j,"historical-audit",value,old)
            elif old[1][1]!="historical-audit" or old[1][2]!=value:
                raise ValueError("historical audit semantic mismatch")
            return value
        finally:j.close()
