"""Deterministic fictional allocation candidates; no trades, holdings or approvals."""
from collections import Counter
from dataclasses import dataclass, replace
from decimal import Decimal as D, ROUND_DOWN, ROUND_UP
from .contracts import digest, Horizon
from .trader_risk import (Pool, Lot, Limits, ProfileRegistry, amount, ident, hash_ok, exposure)
from .central_risk import (Intent, Observation, CrisisState, FIXTURE_VERSIONS, evaluate,
    observation_issues, tick, demo_inputs)

MODE = "FICTIONAL_ALLOCATION"
MODES = ("equal_weight","risk_based","opportunity_based","regime_aware")
CENT = D(".01")
RISK_UNIT = D(".00000001")
RESIZABLE = {"trade_risk_limit","aggregate_trade_risk_limit","insufficient_uncommitted_cash",
    "restricted_recovery_budget","aggregate_portfolio_veto","fixture_capacity_limit"}

def floor(x): return x.quantize(CENT, rounding=ROUND_DOWN)

def risk_for(intent,value):
    return min(value,(intent.risk*value/intent.value).quantize(RISK_UNIT,rounding=ROUND_UP))


@dataclass(frozen=True,slots=True)
class Policy:
    mode: str
    version: int = 1
    fee_rate: D = D(".002")
    cycle_budget_fraction: D = D(".10")
    def __post_init__(self):
        if self.mode not in MODES or type(self.version) is not int or self.version!=1 or self.fee_rate!=D(".002") or not isinstance(self.fee_rate,D) or not isinstance(self.cycle_budget_fraction,D) or self.cycle_budget_fraction!=D(".10"):
            raise ValueError("registered illustrative policy only")

    @property
    def sha256(self): return digest(self)


@dataclass(frozen=True,slots=True)
class Candidate:
    intent: Intent
    observation_sha256: str
    opportunity: int
    regime_fit: int
    def __post_init__(self):
        if type(self.intent) is not Intent or self.intent.direction!="increase":
            raise ValueError("increase candidate required")
        if (not hash_ok(self.observation_sha256) or self.observation_sha256!=self.intent.observation_sha256
            or type(self.opportunity) is not int or not 1<=self.opportunity<=100
            or type(self.regime_fit) is not int or not 1<=self.regime_fit<=100):
            raise ValueError("bounded fictional scores bound to observation required")


def weights(policy,candidates):
    counts=Counter((c.intent.strategy,c.intent.version,c.intent.horizon) for c in candidates)
    out={}
    for c in candidates:
        i=c.intent;k=(i.strategy,i.version,i.horizon)
        if policy.mode=="equal_weight": w=D(1)
        elif policy.mode=="risk_based": w=min(D(100),i.value/i.risk)
        elif policy.mode=="opportunity_based": w=D(c.opportunity)
        else: w=D(c.opportunity)*D(c.regime_fit)/100
        out[i.ref]=w/counts[k]
    return out


def allocation(registry,pool,obs,now,previous,candidates,reductions,policy,policy_sha256,*,review=None,reduction_capacity=None):
    """Deterministic weighted caps then bounded proportional shrink, central veto last.
    No redistribution, no sell funding, no assumed fills. Costs conservatively
    reserve gross fictional fees; allocations are candidate comparisons only.
    """
    if (type(policy) is not Policy or policy_sha256!=policy.sha256 or not isinstance(candidates,tuple)
        or not isinstance(reductions,tuple) or len(candidates)+len(reductions)>100
        or any(type(c) is not Candidate for c in candidates)
        or any(type(i) is not Intent or i.direction!="reduce" for i in reductions)):
        raise ValueError("exact bounded fixture policy and batch required")
    full=tuple(c.intent for c in candidates)+reductions
    if len({i.ref for i in full})!=len(full): raise ValueError("duplicate reference")
    # No additional same-version same-symbol candidate can game the weights.
    keys=[(c.intent.strategy,c.intent.version,c.intent.horizon,c.intent.symbol) for c in candidates]
    if len(set(keys))!=len(keys): raise ValueError("duplicate sleeve/symbol candidate")
    initial=evaluate(registry,pool,obs,now,previous,full,review=review,reduction_capacity=reduction_capacity)
    initial_reject={r["ref"]:r["reasons"] for r in initial["rejections"]}
    admissible=tuple(sorted((c for c in candidates if not set(initial_reject.get(c.intent.ref,()))-RESIZABLE),
                            key=lambda c:c.intent.ref))
    profile=registry.status()["fixture_selected"]
    limits=Limits.parse(profile["limits"]) if profile else None
    if profile and profile["profile_sha256"]!=initial["profile_sha256"]:
        raise ValueError("profile changed during allocation")
    # Gross reduction cost reservation is not a credit for sale proceeds.
    sell_fees=sum((i.value*policy.fee_rate for i in reductions),D(0))
    available=max(D(0),pool.cash-pool.nav*limits.cash_floor-sell_fees) if limits else D(0)
    available=min(available,pool.nav*policy.cycle_budget_fraction)
    if initial["crisis"].phase=="restricted": available/=2
    budget=floor(available/(1+policy.fee_rate))
    w=weights(policy,admissible)
    total=sum(w.values(),D(0))
    targets={c.intent.ref:floor(min(c.intent.value,budget*w[c.intent.ref]/total)) for c in admissible}
    # Retain rejected originals in every central evaluation so their protective
    # flags and classification conflicts cannot disappear when sizing.
    excluded=tuple(c.intent for c in candidates if c not in admissible)

    def probe(scale):
        sized=[]
        for c in admissible:
            i=c.intent; v=floor(targets[i.ref]*D(scale)/1000000)
            if v>0: sized.append(replace(i,value=v,risk=risk_for(i,v)))
        r=evaluate(registry,pool,obs,now,previous,tuple(sized)+excluded+reductions,review=review,reduction_capacity=reduction_capacity)
        accepted={x["ref"] for x in r["accepted_fixture_intents"]}
        if r["profile_sha256"]!=initial["profile_sha256"] or r["crisis"]!=initial["crisis"]:
            raise ValueError("profile or crisis changed during allocation")
        # Check all sized increases and costs against post-fee NAV as well.
        if any(i.ref not in accepted for i in sized) or any(i.ref in accepted for i in excluded):
            return False,sized,r
        fees=sum((i.value*policy.fee_rate for i in sized),D(0))+sell_fees
        gross=sum((i.value for i in sized),D(0))
        if not sized: return True,sized,r
        if gross+fees>pool.cash or fees>=pool.nav: return False,sized,r
        prospective=[]; used={l.lot_id for l in pool.lots};n=0
        for i in sized:
            while f"FIXTURE_ALLOCATION_{n}" in used:n+=1
            key=f"FIXTURE_ALLOCATION_{n}";used.add(key)
            prospective.append(Lot(key,i.symbol,i.sector,i.group,i.strategy,i.version,i.horizon,i.value,i.risk,i.adv))
        if len(pool.lots)+len(prospective)>10000:return False,sized,r
        # Round total cost upward to preserve the input precision contract.
        fees=fees.quantize(RISK_UNIT,rounding=ROUND_UP)
        if gross+fees>pool.cash:return False,sized,r
        post=Pool(pool.cash-gross-fees,pool.peak_nav,pool.lots+tuple(prospective))
        ok=not exposure(post,limits)["fixture_increase_blocked"]
        ok=ok and all(i.risk<=post.nav*limits.risk_trade for i in sized)
        return ok,sized,r

    lo,hi=0,1000000
    ok,selected,report=probe(0)
    if not ok: raise ValueError("invalid excluded candidate accepted")
    # Monotone conservative cap; bounded search, deterministic tie handling.
    while lo<hi:
        mid=(lo+hi+1)//2
        ok,sized,r=probe(mid)
        if ok:lo=mid;selected=sized;report=r
        else:hi=mid-1
    ok,selected,report=probe(lo)
    if not ok: raise ValueError("final allocation failed central veto")
    selected_by_ref={i.ref:i for i in selected}
    details=[]
    for c in sorted(candidates,key=lambda c:c.intent.ref):
        i=c.intent;s=selected_by_ref.get(i.ref)
        v=s.value if s else D(0)
        details.append({"ref":i.ref,"strategy":i.strategy,"version":i.version,"horizon":i.horizon,
            "symbol":i.symbol,"requested":i.value,"weight":w.get(i.ref,D(0)),"weighted_cap":targets.get(i.ref,D(0)),
            "allocated_fixture":v,"unallocated":i.value-v,"risk":s.risk if s else D(0),
            "reasons":(initial_reject[i.ref] if c not in admissible else ([] if v==i.value else ["weighted_or_risk_capacity"]))})
    gross=sum((i.value for i in selected),D(0))
    return {"mode":MODE,"actual_data":False,"live_approved":False,"real_approved_strategies":0,
        "orders":[],"fills":[],"policy":policy,"policy_sha256":policy.sha256,
        "profile_sha256":initial["profile_sha256"],"observation_sha256":digest(obs),
        "input_sha256":digest((tuple(sorted(candidates,key=lambda c:c.intent.ref)),tuple(sorted(reductions,key=lambda i:i.ref)))),
        "gross_increase":gross,"gross_reduction_requested":sum((i.value for i in reductions),D(0)),
        "conservative_fee_reserve":gross*policy.fee_rate+sell_fees,
        "available_purchase_budget":budget,"scale_millionths":lo,"candidates":details,
        "central":report,"central_inputs":tuple(sorted(tuple(selected)+excluded+reductions,key=lambda i:i.ref)),"actual_allocation_created":False}


def run_fixture(root):
    registry=ProfileRegistry(root)
    pool,obs,(b,s)=demo_inputs(registry)
    a=replace(b,ref="FIXTURE_A_INCREASE",strategy="FIXTURE_A",horizon=Horizon.SWING,
        strategy_sha256=FIXTURE_VERSIONS[("FIXTURE_A",1,Horizon.SWING)],value=D(80),risk=D(6))
    b=replace(b,value=D(100),risk=D(10),symbol="FIXTURE_Y")
    candidates=(Candidate(a,digest(obs),80,30),Candidate(b,digest(obs),40,90))
    return {m:allocation(registry,pool,obs,101,CrisisState(),candidates,(s,),Policy(m),Policy(m).sha256)
            for m in MODES}
