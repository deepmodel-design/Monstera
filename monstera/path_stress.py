"""Exact fictional post-issue paths, not portfolio replay or live probabilities.

Candidate geometry is frozen before opening maturity paths. OHLC cannot reveal
intrabar ordering; ambiguous transitions are censored instead of selecting
the favorable order. Historical fixture paths and separate stress cases never
share a sample denominator.
"""
from dataclasses import dataclass
from datetime import datetime,timedelta
from decimal import Decimal as D
from pathlib import Path
from collections import Counter
from .contracts import Horizon,digest,dec,aware
from .candidate_contract import TEMPLATES,Plan,plan_for
from .calibration_gate import precommit as cal_plan,freeze as cal_freeze,observe as cal_observe,_inputs,_issue
from .intraday_fold import TARGET,H,ISIN,EXCHANGE,COVERAGE,_cohort
from .forecast_research import ACTIVE,TRAIN,CAL,VALID
from .feed import Candle
from .review_protocol import plain
from .journal import Journal
from .ledger import rows,append
from .runner import lease

SCHEMA="fictional-native-path-stress-v1"
VARIANTS=("complete","missing-context","missing-minute","missing-label","late-label","foreign-label","path-gap","prefix-rewrite")
STEP=timedelta(minutes=1)
POLICY={"entry":"first price touching or below reference within entry deadline; no hypothetical execution",
        "favorable_add":"strictly favorable trigger after prior completed entry bar; same-bar competing transitions ambiguous",
        "protective_stop":"highest active leg stop, never widened; whole-plan terminal stop observation",
        "partial_exit":"record ordered profit threshold only, no proceeds; final target is the target event",
        "gap":"opening stop/target event precedes unseen intrabar events; record adverse normalized open beyond stop",
        "ambiguity":"competing entry/add/stop/exit triggers with unknown intrabar chronology are censored",
        "maturity":"exact 30 completed post-issue 1m bars; no entry/add after 10-minute entry deadline",
        "receipt":"historical batch received at maturity, not assurance of live minute receipt",
        "probability":None,"actual_data":False}

@dataclass(frozen=True,slots=True)
class Bar:
    at:datetime
    open:D
    high:D
    low:D
    close:D
    def __post_init__(self):
        aware(self.at)
        for x in (self.open,self.high,self.low,self.close):dec(x,positive=True)
        if not self.low<=min(self.open,self.close)<=max(self.open,self.close)<=self.high:raise ValueError("invalid normalized OHLC")

def exact_bars(bars,issued,maturity):
    if type(bars) is not tuple or any(type(b) is not Bar for b in bars) or maturity-issued!=30*STEP:
        raise ValueError("typed exact 30-minute history required")
    if tuple(b.at for b in bars)!=tuple(issued+i*STEP for i in range(30)):
        raise ValueError("missing, open, foreign or out-of-order path bars")

@dataclass(frozen=True,slots=True)
class TrailingPolicy:
    """Fictional precommitted normalized-price thresholds only."""
    activation:D
    distance:D
    def __post_init__(self):
        dec(self.activation,positive=True);dec(self.distance,positive=True)
        if not D(0)<self.distance<self.activation<D(1):
            raise ValueError("invalid trailing geometry")


def evaluate(plan,bars,issued,maturity,*,trailing=None):
    """Observe barrier crossings, not fills, returns, quantities or proceeds."""
    if type(plan) is not Plan or not issued<plan.expiry<=maturity:raise ValueError("invalid precommitted path plan")
    exact_bars(bars,issued,maturity)
    if trailing is not None and type(trailing) is not TrailingPolicy:raise ValueError("typed trailing policy required")
    entered=0;partial=0;events=[]
    high_water=None;trailing_stop=None
    def advance_trailing(b,known_high):
        nonlocal high_water,trailing_stop
        if trailing is None:return
        high_water=max(high_water or known_high,known_high)
        if high_water<plan.entry[0].price*(1+trailing.activation):return
        candidate=high_water*(1-trailing.distance)
        old=max([x.stop for x in plan.entry[:entered]]+([trailing_stop] if trailing_stop is not None else []))
        if candidate<=old:return
        trailing_stop=candidate
        events.append({"kind":"trailing_protection_update","bar":b.at,"observed_at":b.at+STEP,
                       "effective_from":b.at+STEP,"prior_stop_threshold":old,"stop_threshold":candidate,
                       "completed_high_water":high_water,"actual_execution":False})
    def result(status,reason=None):
        return {"status":status,"reason":reason,"events":events,"entry_observed":entered>0,
                "add_price_trigger_observed":entered>1,"partial_profit_trigger_observed":partial>0,
                "target_before_stop_probability":None,"actual_data":False,"promotion_allowed":False}
    for b in bars:
        completed=b.at+STEP;can_enter=completed<=plan.expiry
        entry=plan.entry[0];event_time=completed
        stop=max((x.stop for x in plan.entry[:entered]),default=entry.stop)
        if not entered:
            if not can_enter:return result("no_entry","entry_deadline_elapsed")
            if b.low>entry.price:continue
            if b.open<=entry.price:
                if b.open<=stop:return result("ambiguous","entry_gap_at_or_below_protective_stop")
                entered=1;events.append({"kind":"entry_price_trigger","bar":b.at,"observed_at":event_time,"phase":"open","normalized_price":b.open})
            else:
                # Cannot distinguish an earlier upside trigger from post-entry
                # upside or the sequence through a stop. No optimistic assumption.
                if b.low<=stop or b.high>=plan.exit[0].price or (len(plan.entry)>1 and b.high>=plan.entry[1].price):
                    return result("ambiguous","intrabar_entry_and_other_barrier")
                entered=1;events.append({"kind":"entry_price_trigger","bar":b.at,"observed_at":event_time,"phase":"range_touch","normalized_price":entry.price})
                # The high may precede a range-touch entry. Only the close
                # is known to be at or after that observed touch.
                advance_trailing(b,b.close)
                continue
        stop=max([x.stop for x in plan.entry[:entered]]+([trailing_stop] if trailing_stop is not None else []))
        next_exit=plan.exit[partial]
        # A gap across an already active stop is observable at the open.
        if b.open<=stop:
            events.append({"kind":"stop_trigger","bar":b.at,"observed_at":event_time,"phase":"open","normalized_price":b.open,
                           "stop_threshold":stop,"adverse_open_gap":max(D(0),stop-b.open)})
            return result("stop_first")
        # Opening final target before an intrabar low is known. A simultaneous
        # unobserved addition is not inferred, and exit has priority at open.
        if b.open>=plan.exit[-1].price:
            for leg in plan.exit[partial:]:
                events.append({"kind":leg.kind+"_trigger","bar":b.at,"observed_at":event_time,"phase":"open","normalized_price":b.open})
                if leg.kind=="profit":partial+=1
            return result("target_first")
        if next_exit.kind=="profit" and b.open>=next_exit.price:
            events.append({"kind":"profit_trigger","bar":b.at,"observed_at":event_time,"phase":"open","normalized_price":b.open})
            partial+=1;next_exit=plan.exit[partial]
        hits_stop=b.low<=stop
        hits_exit=b.high>=next_exit.price
        # A favorable-add price touch must follow a prior completed entry bar.
        # Exclude adds after any partial exit and after the deadline.
        add_possible=can_enter and entered<len(plan.entry) and partial==0
        add=plan.entry[entered] if add_possible else None
        hits_add=bool(add and b.high>=add.price)
        if hits_add and events and events[-1]["kind"]=="entry_price_trigger" and events[-1]["bar"]==b.at:
            return result("ambiguous","same_bar_entry_and_favorable_add")
        if hits_stop and hits_exit:return result("ambiguous","stop_and_exit_in_same_minute")
        if hits_add and (hits_stop or hits_exit or b.low<=add.stop):
            return result("ambiguous","add_and_protection_or_exit_in_same_minute")
        if hits_stop:
            events.append({"kind":"stop_trigger","bar":b.at,"observed_at":event_time,"phase":"range_touch","normalized_price":stop,
                           "stop_threshold":stop,"adverse_open_gap":D(0)})
            return result("stop_first")
        if hits_exit:
            for leg in plan.exit[partial:]:
                if b.high<leg.price:break
                events.append({"kind":leg.kind+"_trigger","bar":b.at,"observed_at":event_time,"phase":"range_touch","normalized_price":leg.price})
                if leg.kind=="target":return result("target_first")
                partial+=1
        elif hits_add:
            # Price geometry only; no risk/thesis or existing actual holding assumed.
            entered+=1;events.append({"kind":"favorable_add_price_trigger","bar":b.at,"observed_at":event_time,
                                     "phase":"open" if b.open>=add.price else "range_touch","normalized_price":max(b.open,add.price) if b.open>=add.price else add.price,
                                     "actual_add_confirmed":False})
        # Never use this bar's high to manufacture a stop earlier in the
        # same bar. After a completed entry-at-open or prior entry, the
        # observed high is causally available for subsequent bars only.
        advance_trailing(b,b.high)
    return result("neither" if entered else "no_entry","maturity_reached")

def precommit(variant):
    if variant not in VARIANTS:raise ValueError("unknown path variant")
    cal=cal_plan(variant if variant not in ("path-gap","prefix-rewrite") else "complete")
    roster=[(k,p,H,t) for k in cal["evaluation_roster"] for p in ACTIVE for t in TEMPLATES]
    blocked=[(p,h,t) for p in ACTIVE for h in Horizon if h!=H for t in TEMPLATES]
    return plain({"schema":SCHEMA,"variant":variant,"calibration_plan":cal,"policy":POLICY,
                  "roster":roster,"other_horizons":blocked,"actual_data":False,"promotion_allowed":False})

def _plan_row(plan,c,p,reference,source):
    template=plan_for(plan,H,c.issued+timedelta(minutes=10))
    return {"profile":p,"plan":template,"plan_digest":digest(template),"issue_reference":reference,
            "issue_source":source,"maturity":c.maturity}

def freeze(plan):
    if plan!=precommit(plan["variant"]):raise ValueError("changed path precommit")
    source=plan["calibration_plan"];frozen=cal_freeze(source)
    planned,px,ctx=_inputs(source);out=[]
    for c,fr in zip(planned[TRAIN+CAL:],frozen["holdouts"]):
        reference=None;prefix=None;issue_source=None;reason=None
        try:
            ss,meta,bar,raw=_issue(source,px,ctx,c)
            if digest(ss)!=fr["snapshot_digest"] or digest(meta)!=fr["source_digest"]:raise ValueError("frozen issue provenance mismatch")
            reference=bar.close;prefix=digest(raw);issue_source=digest(meta)
        except (ValueError,PermissionError,LookupError) as exc:reason=str(exc)
        for p in ACTIVE:
            f=next((v for v in fr["forecasts"] if v["profile"]==p),None)
            for t in TEMPLATES:
                r=_plan_row(t,c,p,reference,issue_source)
                r.update(key=c.key,horizon=H,template=t,cohort=c,issue_prefix_digest=prefix,
                         forecast_digest=f["forecast_digest"] if f else None,forecast_key=f["forecast_key"] if f else None,
                         blocked=reason or ("frozen_model_missing" if f is None else None))
                r["frozen_plan_digest"]=digest(r);out.append(r)
    if [(r["key"],r["profile"],r["horizon"],r["template"]) for r in out]!=[tuple(x) for x in plan["roster"]]:
        raise ValueError("path roster mismatch")
    return plain({"plan_digest":digest(plan),"calibration_freeze":frozen,"candidates":out,
                  "post_issue_path_opened":False,"promotion_allowed":False})

def _path(plan,px,ctx,c,fr,observation):
    ss,meta,bar,prefix=_issue(plan["calibration_plan"],px,ctx,c)
    if (digest(prefix)!=fr["issue_prefix_digest"] or digest(meta)!=fr["issue_source"] or bar.close!=D(fr["issue_reference"])):
        raise ValueError("issue prefix changed")
    raw,groups=px.prefix(c.maturity)
    if plan["variant"]=="prefix-rewrite" and c.key==plan["calibration_plan"]["evaluation_roster"][0]:
        raw=raw[1:]
    if raw[:len(prefix)]!=prefix:raise ValueError("maturity prefix changed")
    native=tuple(b for b in groups[1] if b.at>=c.issued)
    if plan["variant"]=="path-gap" and c.key==plan["calibration_plan"]["evaluation_roster"][0]:native=native[:5]+native[6:]
    if len(native)!=30 or tuple(b.at for b in native)!=tuple(c.issued+i*STEP for i in range(30)):
        raise ValueError("path coverage missing or not exact")
    if any(type(b) is not Candle or b.isin!=ISIN or b.exchange!=EXCHANGE or not b.evidence.synthetic
           or b.evidence.available_at!=b.at+STEP or b.evidence.retrieved_at>c.maturity for b in native):
        raise ValueError("foreign or incomplete path evidence")
    close,source=px.label_bar(c.maturity,prefix)
    label=observation["label"]
    if close!=native[-1] or source!=label["maturity_source"] or close.close/bar.close-1!=D(label["realized_return"]) or digest(ss)!=label["feature_digest"]:
        raise ValueError("path does not match sealed maturity label")
    normalized=tuple(Bar(b.at,b.open/bar.close,b.high/bar.close,b.low/bar.close,b.close/bar.close) for b in native)
    exact_bars(normalized,c.issued,c.maturity)
    return normalized,{"native_digest":digest(native),"path_digest":digest(normalized),"maturity_source":source,
                       "label_digest":label["label_digest"],"count":len(native),"issue_reference":bar.close,
                       "maturity_reference":close.close,"historical_batch_received":c.maturity}

def observe(plan,frozen):
    if frozen["plan_digest"]!=digest(plan) or frozen["post_issue_path_opened"] is not False:raise ValueError("invalid path freeze")
    if [(x["key"],x["profile"],x["horizon"],x["template"]) for x in frozen["candidates"]]!=[tuple(x) for x in plan["roster"]]:
        raise ValueError("frozen plan roster changed")
    source=plan["calibration_plan"];cal=cal_observe(source,frozen["calibration_freeze"])
    planned,px,ctx=_inputs(source);results=[]
    for c,o in zip(planned[TRAIN+CAL:],cal["outcomes"]):
        selected=[r for r in frozen["candidates"] if r["key"]==c.key]
        original=next(f for f in frozen["calibration_freeze"]["holdouts"] if f["key"]==c.key)
        available=None;proof=None;reason=None
        try:
            if o["status"]!="observed":raise ValueError(o["reason"] or "maturity label unavailable")
            if selected[0]["issue_reference"] is None:raise ValueError("issue unavailable")
            available,proof=_path(plan,px,ctx,c,selected[0],o)
        except (ValueError,PermissionError,LookupError) as exc:reason=str(exc)
        for fr in selected:
            copy=dict(fr);fp=copy.pop("frozen_plan_digest")
            typed=plan_for(fr["template"],H,c.issued+timedelta(minutes=10))
            if (fp!=digest(copy) or fr["plan_digest"]!=digest(typed) or fr["plan"]!=plain(typed)
                or fr["cohort"]!=plain(c) or fr["maturity"]!=plain(c.maturity)):
                raise ValueError("changed frozen plan geometry")
            f=next((x for x in original["forecasts"] if x["profile"]==fr["profile"]),None)
            if (fr["forecast_key"],fr["forecast_digest"])!=((f["forecast_key"],f["forecast_digest"]) if f else (None,None)):
                raise ValueError("candidate forecast linkage changed")
            if (fr["issue_reference"],fr["issue_source"],fr["issue_prefix_digest"])!=(selected[0]["issue_reference"],selected[0]["issue_source"],selected[0]["issue_prefix_digest"]):
                raise ValueError("cross-profile issue evidence conflict")
            why=fr["blocked"] or reason
            outcome={"status":"censored","reason":why,"events":[],"target_before_stop_probability":None} if why else evaluate(typed,available,c.issued,c.maturity)
            results.append({"key":fr["key"],"profile":fr["profile"],"template":fr["template"],"horizon":H,
                            "frozen_plan_digest":fp,"path":proof if not why else None,"outcome":outcome,
                            "readiness":"NOT_READY","promotion_allowed":False})
    others=[{"profile":p,"horizon":h,"template":t,"status":"blocked_no_composed_path"} for p,h,t in plan["other_horizons"]]
    summaries=[]
    for p in ACTIVE:
        for t in TEMPLATES:
            group=[r["outcome"]["status"] for r in results if r["profile"]==p and r["template"]==t]
            counts=Counter(group);resolved=counts["stop_first"]+counts["target_first"]+counts["neither"]
            summaries.append({"profile":p,"template":t,"expected":VALID,"counts":counts,"resolved_entered_paths":resolved,
                              "descriptive_final_target_count":counts["target_first"],"calibrated_probability":None})
    return plain({"frozen_digest":digest(frozen),"calibration_observation":cal,"results":results,
                  "blocked_other_horizons":others,"summaries":summaries,"actual_data":False,
                  "statistically_independent_proven":False,"target_before_stop_probability":None,"promotion_allowed":False})

def stress_cases():
    """Independent deliberately fabricated edge cases; never pooled with historical fixture paths."""
    at=datetime.fromisoformat("2026-12-24T04:00:00+00:00");m=at+30*STEP
    flat=("1","1.001",".999","1")
    specs={
        "both_barriers":("single",[flat,("1","1.16",".97","1")]),
        "gap_stop":("single",[flat,(".95","1.16",".94","1")]),
        "gap_target":("single",[flat,("1.16","1.17",".97","1")]),
        "no_entry":("single",[("1.03","1.04","1.01","1.03")]*30),
        "entry_gap_through_stop":("single",[(".97","1",".96",".99")]),
        "add_then_stop":("favorable_add",[flat,("1.01","1.03","1.005","1.025"),(".99","1.04",".98","1.01")]),
        "add_stop_ambiguous":("favorable_add",[flat,("1.01","1.03",".97","1.01")]),
        "partial_then_stop":("partial_profit",[flat,("1.01","1.08","1.005","1.07"),("1.06","1.08",".96","1")]),
        "partial_then_target":("partial_profit",[flat,("1.01","1.08","1.005","1.07"),("1.08","1.16","1.07","1.15")]),
    }
    result=[]
    for name,(template,raw) in specs.items():
        raw=raw+[flat]*(30-len(raw));bars=tuple(Bar(at+i*STEP,*map(D,x)) for i,x in enumerate(raw))
        result.append({"name":name,"template":template,"stress_source":digest(bars),"result":evaluate(plan_for(template,H,at+10*STEP),bars,at,m),
                       "part_of_historical_sample":False})
    return plain(result)

def run(root,phase="audit",variant="complete"):
    root=Path(root)
    if phase not in ("audit","status") or root.is_symlink():raise ValueError("invalid path state")
    root.mkdir(parents=True,exist_ok=True);path=root/"path-stress.sqlite3"
    with lease(root/"path-stress.lock"):
        if any(x.name not in {"path-stress.sqlite3","path-stress.lock"} or x.is_symlink() for x in root.iterdir()):raise ValueError("foreign path state")
        if phase=="status" and not path.exists():raise ValueError("path roster not sealed")
        j=Journal(path)
        try:
            old=rows(j);spec=precommit(variant)
            if len(old)>3 or (phase=="status" and len(old)!=3):raise ValueError("incomplete or foreign path state")
            def seal(i,kind,payload):
                nonlocal old
                if len(old)==i:append(j,kind,payload,old);old=rows(j)
                elif old[i][1]!=kind or old[i][2]!=payload:raise ValueError("changed sealed path evidence")
            seal(0,"plan",spec)
            frozen=freeze(spec);seal(1,"frozen",frozen)
            result=observe(spec,frozen);stress=stress_cases()
            out=plain({"observed":result,"separate_stress_cases":stress});seal(2,"evaluated",out)
            return {"schema":SCHEMA,"plan":spec,"frozen":frozen,"evaluated":out,"actual_data":False,"promotion_allowed":False}
        finally:j.close()
