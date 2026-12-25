"""Forecast-only candidate evidence: fictional terminal scenarios and risk arithmetic.

No orders, portfolio ledger, real model calls, path-probability estimates or
promotion. A separate journal preserves v1-v3 and historical folds unchanged.
"""
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from decimal import Decimal as D
from collections import Counter
from pathlib import Path
from .contracts import Evidence, Horizon, aware, dec, digest
from .forecast import Forecast
from .forecast_research import ACTIVE
from .experiment_registry import fixture_manifest, build
from .universe_demo import fixture_universe
from .profiles import presets
from .review_protocol import Case, Primary, Review, State, Disposition, roster, plain
from .journal import Journal
from .ledger import rows, append
from .runner import lease

SCHEMA = "fictional-candidate-evidence-v1"
TEMPLATES = ("single", "favorable_add", "partial_profit")
VARIANTS = ("complete", "missing-benchmark", "late-benchmark", "volatile", "context-missing", "late-review")
POLICY = {"benchmark_closes":21, "trend_threshold":D(".03"), "volatile_daily_move":D(".035"),
          "entry_fee":D(".001"), "exit_fee":D(".001"), "stop_gap":D(".01"),
          "adv_fraction":D(".01"), "normalized_nav":D(1),
          "benchmark_scope":"21 completed daily sessions; common contextual filter, not horizon-specific validated regime",
          "historical_training":"toy-snapshot-v1", "path_probability":None}

@dataclass(frozen=True, slots=True)
class BenchmarkClose:
    at: datetime
    close: D
    evidence: Evidence
    def __post_init__(self):
        aware(self.at); dec(self.close, positive=True)
        if (type(self.evidence) is not Evidence or not self.evidence.synthetic
            or self.evidence.url != "fixture:benchmark/close" or self.evidence.rights_id != "fixture"
            or self.evidence.observed_at != self.at
            or self.evidence.content_sha256 != digest((self.at,self.close))):
            raise ValueError("unverified fictional benchmark close")

def benchmark_dates(at):
    u,cutoff,_=fixture_universe()
    if at!=cutoff: raise ValueError("wrong fixture cutoff")
    return tuple(s.closes for s in u.calendar.sessions if s.exchange=="NSE" and s.is_open_day
                 and s.closes<at and s.evidence.retrieved_at<=at)[-21:]

def benchmark_source(at, variant):
    dates=benchmark_dates(at)
    vals=[D(100)+D(i)/D(4) for i in range(21)]
    if variant=="volatile": vals=[D(100)+D(i%2)*D(6) for i in range(21)]
    result=[]
    for i,(t,v) in enumerate(zip(dates,vals)):
        if variant=="missing-benchmark" and i==4: continue
        receipt=at+timedelta(seconds=1) if variant=="late-benchmark" and i==20 else t
        e=Evidence("Fictional daily benchmark","fixture:benchmark/close",t,t,receipt,digest((t,v)),"fixture",True)
        result.append(BenchmarkClose(t,v,e))
    return tuple(result)

def regime(at, observations, expected_hash):
    expected=benchmark_dates(at)
    issues=[]
    if len(expected)!=21 or type(observations) is not tuple or any(type(x) is not BenchmarkClose for x in observations):
        issues.append("invalid_benchmark_type_or_calendar")
    elif tuple(x.at for x in observations)!=expected:
        issues.append("incomplete_or_foreign_benchmark_dates")
    elif any(x.evidence.retrieved_at>at for x in observations):
        issues.append("late_benchmark_receipt")
    if digest(observations)!=expected_hash: issues.append("benchmark_precommit_mismatch")
    if issues:return {"regime":None,"issues":issues,"source_digest":digest(observations)}
    vals=[x.close for x in observations]
    trend=vals[-1]/vals[0]-1
    maximum=max(abs(b/a-1) for a,b in zip(vals,vals[1:]))
    state=("volatile" if maximum>=POLICY["volatile_daily_move"] else
           "uptrend" if trend>=POLICY["trend_threshold"] else
           "downtrend" if trend<=-POLICY["trend_threshold"] else "sideways")
    return {"regime":state,"issues":[],"source_digest":digest(observations),
            "first_close_at":observations[0].at,"last_close_at":observations[-1].at,
            "trend":trend,"max_daily_move":maximum}

@dataclass(frozen=True, slots=True)
class EntryLeg:
    kind: str
    weight: D
    price: D
    stop: D
    def __post_init__(self):
        if self.kind not in ("entry","favorable_add"):raise ValueError("unapproved entry leg")
        for x in (self.weight,self.price,self.stop):dec(x,positive=True)
        if self.weight>1 or self.stop>=self.price:raise ValueError("invalid long-only risk")

@dataclass(frozen=True, slots=True)
class ExitLeg:
    kind: str
    weight: D
    price: D
    def __post_init__(self):
        if self.kind not in ("profit","target"):raise ValueError("unapproved exit leg")
        for x in (self.weight,self.price):dec(x,positive=True)
        if self.weight>1:raise ValueError("invalid exit fraction")

@dataclass(frozen=True, slots=True)
class Plan:
    template: str
    entry: tuple[EntryLeg,...]
    exit: tuple[ExitLeg,...]
    expiry: datetime
    def __post_init__(self):
        aware(self.expiry)
        if self.template not in TEMPLATES or type(self.entry) is not tuple or type(self.exit) is not tuple:
            raise ValueError("immutable known plan required")
        if (not self.entry or not self.exit or any(type(x) is not EntryLeg for x in self.entry)
            or any(type(x) is not ExitLeg for x in self.exit)
            or sum(x.weight for x in self.entry)!=1 or sum(x.weight for x in self.exit)!=1
            or self.entry[0].kind!="entry" or self.exit[-1].kind!="target"):
            raise ValueError("complete typed legs required")
        if any(x.kind!="favorable_add" for x in self.entry[1:]) or any(a.price>=b.price or a.stop>b.stop for a,b in zip(self.entry,self.entry[1:])):
            raise ValueError("no averaging down or widening stops")
        if any(x.kind!="profit" for x in self.exit[:-1]) or any(a.price>=b.price for a,b in zip(self.exit,self.exit[1:])):
            raise ValueError("exit ordering")
        if min(x.price for x in self.exit)<=max(x.price for x in self.entry):raise ValueError("targets must exceed all entries")
        if (len(self.entry),len(self.exit))!={"single":(1,1),"favorable_add":(2,1),"partial_profit":(1,2)}[self.template]:
            raise ValueError("template shape mismatch")

@dataclass(frozen=True, slots=True)
class RiskState:
    """Dimensionless fictional NAV fractions, no user capital or positions."""
    cash:D
    stock:D
    sector:D
    open_risk:D
    drawdown:D
    day_loss:D
    week_loss:D
    adv:D
    positions:int
    def __post_init__(self):
        for x in (self.cash,self.stock,self.sector,self.open_risk,self.drawdown,self.day_loss,self.week_loss):
            dec(x,nonnegative=True)
            if x>1:raise ValueError("fraction exceeds NAV")
        dec(self.adv,positive=True)
        if type(self.positions) is not int or self.positions<0 or self.stock>self.sector:raise ValueError("invalid illustrative state")

def plan_for(template,h,expiry):
    # Predeclared normalized price offsets (not optimization or a real quote).
    stop={"intraday":D(".98"),"swing":D(".96"),"short_term":D(".94"),"long_term":D(".90")}[h]
    entry=(EntryLeg("entry",D(1),D(1),stop),)
    exits=(ExitLeg("target",D(1),D("1.15")),)
    if template=="favorable_add":
        entry=(EntryLeg("entry",D(".60"),D(1),stop),EntryLeg("favorable_add",D(".40"),D("1.02"),max(stop,D(1))))
    elif template=="partial_profit":
        exits=(ExitLeg("profit",D(".50"),D("1.07")),ExitLeg("target",D(".50"),D("1.15")))
    return Plan(template,entry,exits,expiry)

def evaluate_risk(profile, plan, state, notional, now, issued):
    if type(plan) is not Plan or type(state) is not RiskState:raise ValueError("typed fictional evidence required")
    aware(now);aware(issued);dec(notional,positive=True)
    p=next(p for p in presets() if p.id==profile and not p.passive);l=p.limits
    legs=[]
    for leg in plan.entry:
        value=notional*leg.weight
        units=value/leg.price # normalized arithmetic, not shares/lots
        fees=value*POLICY["entry_fee"]+units*max(x.price for x in plan.exit)*POLICY["exit_fee"]
        # Loss at stressed stop, no optimistic netting of later exits or fees.
        risk=units*(leg.price-max(D(0),leg.stop-leg.price*POLICY["stop_gap"]))+fees
        legs.append({"kind":leg.kind,"notional_fraction":value,"roundtrip_fee_bound":fees,"stressed_loss_fraction":risk})
    gross=sum(x["stressed_loss_fraction"] for x in legs)
    fees=sum(x["roundtrip_fee_bound"] for x in legs)
    gates={"expiry":issued<=now<plan.expiry,
           "cash":notional+fees<=state.cash,
           "stock_cap":state.stock+notional<=l.stock_cap,
           "sector_cap":state.sector+notional<=l.sector_cap,
           "position_count":state.positions<l.max_positions,
           "adv":notional<=state.adv*POLICY["adv_fraction"],
           "trade_risk":gross<=l.risk_trade,"open_risk":state.open_risk+gross<=l.open_risk,
           "drawdown":state.drawdown<l.drawdown,"daily_loss":state.day_loss<l.daily_loss,
           "weekly_loss":state.week_loss<l.weekly_loss}
    return {"legs":legs,"gross_stressed_loss":gross,"fee_bound":fees,"notional":notional,
            "gates":gates,"passed":all(gates.values()),"issues":[k for k,v in gates.items() if not v],
            "add_condition":"only after favorable price, verified prior attributed entry, valid thesis and fresh risk check; not evaluated here",
            "exit_condition":"conditional on existing attributed exposure, no fill or proceeds assumed",
            "protective_stop":"entry-leg stop applies if entered; entry deadline is not maturity",
            "state_digest":digest(state),"profile_limits_digest":digest(l),"stop_gap_is_not_worst_possible_loss":True}

def precommit(variant):
    if variant not in VARIANTS:raise ValueError("unknown fixture variant")
    source=fixture_manifest("context-missing" if variant=="context-missing" else "context-complete")
    at=datetime.fromisoformat(source["cutoff"])
    b=benchmark_source(at,variant)
    grid=[(t,h,p,k) for t,h,p in source["grid"] if p in ACTIVE for k in TEMPLATES]
    return plain({"schema":SCHEMA,"variant":variant,"source_manifest":source,"benchmark_hash":digest(b),
                 "benchmark_dates":benchmark_dates(at),"policy":POLICY,"grid":grid,
                 "risk_state":RiskState(D(".8"),D(0),D(".10"),D(".002"),D(0),D(0),D(0),D(20),2),
                 "notional_policy":"fixed 80% of profile stock cap; each template is a separate alternative, never combined or executed",
                 "actual_data":False,"promotion_allowed":False})

def compose(manifest):
    if manifest!=precommit(manifest["variant"]):raise ValueError("changed candidate roster")
    variant=manifest["variant"];source=manifest["source_manifest"];at=datetime.fromisoformat(source["cutoff"])
    market=regime(at,benchmark_source(at,variant),manifest["benchmark_hash"])
    cases,predictions,_,_=build(source)
    state=RiskState(D(".8"),D(0),D(".10"),D(".002"),D(0),D(0),D(0),D(20),2)
    out=[];review_cases=[]
    for row in cases:
        p=row["profile"];h=Horizon(row["horizon"]);target=row["target"]
        if p not in ACTIVE:continue
        f,e=predictions.get((p,row["forecast_key"]),(None,None))
        if f is not None and (type(f) is not Forecast or f.key!=row["forecast_key"] or f.target!=target or f.horizon!=h or f.issued!=at):
            raise ValueError("foreign forecast linkage")
        m=row["model_report"];sub=[]
        for k in TEMPLATES:
            expiry=at+timedelta(minutes=10 if h==Horizon.INTRADAY else 120)
            plan=plan_for(k,h,expiry)
            notional=next(x.limits.stock_cap for x in presets() if x.id==p)*D(".8")
            risk=evaluate_risk(p,plan,state,notional,at,at)
            issues=[]
            if row["blocked"]:issues.append(row["blocked"])
            if market["regime"] is None:issues.extend(market["issues"])
            elif market["regime"] in ("downtrend","volatile"):issues.append("fixture_regime_veto")
            if m is not None and not m["shortlisted"]:issues.append("toy_holdout_screen_failed")
            issues.extend(risk["issues"])
            scenarios=[{"name":name,"probability":s.probability,"terminal_return":s.expected_return,
                        "condition":group+" empirical calibration residual group; not a causal or price-path trigger"}
                        for name,group,s in zip(("bear","base","bull"),("lower","middle","upper"),f.scenarios)] if f else []
            item={"target":target,"horizon":h,"profile":p,"template":k,"source_case_digest":digest(row),
                  "forecast_key":f.key if f else None,"forecast_evidence":e,"forecast_digest":digest(f) if f else None,
                  "forecast_maturity":f.maturity if f else None,"entry_deadline":expiry,
                  "scenario_source":"v3 native current + toy historical calibration" if f else None,"scenarios":scenarios,
                  "regime_digest":digest(market),"plan":plan if f else None,"arithmetic":risk if f else None,
                  "target_before_stop_probability":None,"path_evidence":None,
                  "issues":issues,"status":"objective_veto" if issues else "deferred_unqualified_path_and_calibration",
                  "readiness":"NOT_READY","real_approved":False}
            item["candidate_digest"]=digest(item);sub.append(item);out.append(item)
        # Review all alternatives in a single exact candidate bundle per profile/target/horizon,
        # including every uncertainty, without granting permission to proceed.
        source_ok=not row["blocked"] and market["regime"] is not None
        quality=bool(m and m["shortlisted"])
        risk_ok=market["regime"] not in (None,"volatile","downtrend") and any(x["arithmetic"] and x["arithmetic"]["passed"] for x in sub)
        priority="routine" if row["blocked"]=="universe_ineligible" else "uncertain"
        review_cases.append(Case(p,target,h,f.model_version if f else "fixture-blocked",
                                 digest((digest(manifest),sub)),at,expiry,(source_ok,f is not None,quality,risk_ok),priority))
    if [(x["target"],x["horizon"],x["profile"],x["template"]) for x in out]!=[tuple(x) for x in manifest["grid"]]:
        raise ValueError("candidate coverage mismatch")
    spec=roster(review_cases,digest((digest(manifest),"review-sample")))
    result=plain({"manifest_digest":digest(manifest),"market":market,"candidates":out,"review_roster":spec,
                  "counts":Counter(x["status"] for x in out),"actual_data":False,"model_calls":0,"promotion_allowed":False})
    return result

def review(result, variant):
    spec=result["review_roster"];st=State(spec);primary=[]
    bundles={}
    for row in result["candidates"]:
        payload=dict(row);fingerprint=payload.pop("candidate_digest")
        if fingerprint!=digest(payload):raise ValueError("candidate digest mismatch")
        bundles.setdefault((row["profile"],row["target"],row["horizon"]),[]).append(row)
    if set(bundles)!={(c.profile,c.target,c.horizon) for c in st.cases.values()}:
        raise ValueError("review candidate bundle coverage")
    for c in st.cases.values():
        bundle=bundles[(c.profile,c.target,c.horizon)]
        if tuple(x["template"] for x in bundle)!=TEMPLATES or c.evidence!=digest((result["manifest_digest"],bundle)):
            raise ValueError("review candidate bundle mismatch")
    for c in st.cases.values():
        primary.append(Primary(c.key,c.fingerprint,1,None,digest(("fixture-primary",c.evidence)),Disposition.REJECT if c.vetoes else Disposition.UNCERTAIN,c.issued+timedelta(minutes=1)))
    st.advance("primary-1",[plain(x) for x in sorted(primary,key=lambda x:x.case)])
    replies=[]
    for k in st.required[1]:
        p=st.p[1][k];c=st.cases[k]
        t=c.deadline+timedelta(seconds=1) if variant=="late-review" and c.priority=="uncertain" else p.at+timedelta(minutes=1)
        replies.append(Review(k,p.fingerprint,digest(("fixture-sol",c.evidence)),True,t))
    st.advance("sol-1",[plain(x) for x in sorted(replies,key=lambda x:x.case)])
    st.advance("primary-2",[]);st.advance("sol-2",[])
    return plain({"candidate_evidence":digest(result),"history":st.history,"summary":st.summary(),
                  "real_reviews":0,"real_approvals":0,"promotion_allowed":False})

def run(root, phase="audit", variant="complete"):
    root=Path(root)
    if phase not in ("audit","status") or root.is_symlink():raise ValueError("invalid candidate contract state")
    root.mkdir(parents=True,exist_ok=True);path=root/"candidate-contract.sqlite3"
    with lease(root/"candidate-contract.lock"):
        if any(x.name not in {"candidate-contract.sqlite3","candidate-contract.lock"} or x.is_symlink() for x in root.iterdir()):raise ValueError("foreign candidate state")
        if phase=="status" and not path.exists():raise ValueError("candidate roster not sealed")
        j=Journal(path)
        try:
            old=rows(j);spec=precommit(variant)
            if len(old)>3 or (phase=="status" and len(old)!=3):raise ValueError("candidate state incomplete or foreign")
            def seal(i,kind,payload):
                nonlocal old
                if len(old)==i:append(j,kind,payload,old);old=rows(j)
                elif old[i][1]!=kind or old[i][2]!=payload:raise ValueError("changed sealed candidate evidence")
            seal(0,"plan",spec)
            result=compose(spec);seal(1,"candidates",result)
            evidence=review(result,variant);seal(2,"review",evidence)
            return {"schema":SCHEMA,"plan":spec,"candidates":result,"review":evidence,"actual_data":False,"promotion_allowed":False}
        finally:j.close()
