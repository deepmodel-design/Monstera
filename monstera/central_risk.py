"""Offline central veto and conflict-netting rehearsal (not orders or allocations)."""
from dataclasses import dataclass, replace
from decimal import Decimal as D
from collections import defaultdict
from .contracts import Horizon, digest
from .trader_risk import (Pool, Lot, Limits, ProfileRegistry, ident, amount, hash_ok,
    validate_proposal, exposure, proposal, fixture_answers)

MODE = "FICTIONAL_CENTRAL_RISK"
MAX_AGE = 60  # illustrative fixture clock, not a production SLA

# A deliberately tiny, non-executable fixture strategy manifest. This is NOT
# the Lab approval registry; there are no approved operational strategies.
FIXTURE_VERSIONS = {
    ("FIXTURE_A",1,Horizon.SWING): digest({"mode":MODE,"id":"FIXTURE_A","version":1,"horizon":"swing"}),
    ("FIXTURE_B",1,Horizon.INTRADAY): digest({"mode":MODE,"id":"FIXTURE_B","version":1,"horizon":"intraday"}),
}


def tick(value):
    if type(value) is not int or not 0 <= value <= 10**12:
        raise ValueError("bounded fixture clock required")


@dataclass(frozen=True, slots=True)
class Observation:
    at: int
    pool_sha256: str
    complete: bool
    reconciled: bool
    broad_loss: D
    volatility_multiple: D
    liquidity_fraction: D

    def __post_init__(self):
        tick(self.at)
        if not hash_ok(self.pool_sha256) or type(self.complete) is not bool or type(self.reconciled) is not bool:
            raise ValueError("exact observation contract required")
        for x in (self.broad_loss, self.volatility_multiple, self.liquidity_fraction):
            amount(x)
        if self.broad_loss > 1 or self.liquidity_fraction > 1 or self.volatility_multiple > 100:
            raise ValueError("invalid fictional stress indicators")

    @property
    def stress(self):
        return self.broad_loss >= D(".07") or self.volatility_multiple >= D("2.5") or self.liquidity_fraction <= D(".4")

    @property
    def calm(self):
        return self.broad_loss < D(".03") and self.volatility_multiple < D("1.5") and self.liquidity_fraction > D(".7")


@dataclass(frozen=True, slots=True)
class CrisisState:
    at: int = 0
    phase: str = "normal"
    calm_count: int = 0
    review_refs: tuple = ()

    def __post_init__(self):
        tick(self.at)
        if (self.phase not in ("normal", "paused", "review", "restricted") or
            type(self.calm_count) is not int or not 0 <= self.calm_count <= 2 or
            not isinstance(self.review_refs, tuple) or len(set(self.review_refs)) != len(self.review_refs)):
            raise ValueError("invalid fixture crisis state")
        if self.phase in ("normal", "paused", "restricted") and self.calm_count != 0:
            raise ValueError("invalid calm count for phase")
        for ref in self.review_refs:
            ident(ref)


def observation_issues(obs, pool, now):
    tick(now)
    if type(pool) is not Pool or type(obs) is not Observation:
        raise ValueError("typed fictional observation and pool required")
    issues = []
    if not 0 <= now - obs.at <= MAX_AGE: issues.append("stale_or_future_observation")
    if obs.pool_sha256 != digest(pool): issues.append("pool_digest_mismatch")
    if not obs.complete: issues.append("incomplete_observation")
    if not obs.reconciled: issues.append("unreconciled_pool")
    return issues


def advance_crisis(previous, obs, pool, now, review=None, *, risk_pause=False):
    """Two distinct calm observations and explicit review; restricted then separate review.
    Pure transition; persistence/authentication are deliberately not implemented here.
    """
    if type(previous) is not CrisisState:
        raise ValueError("previous crisis state required")
    issues = observation_issues(obs, pool, now)
    if review is not None:
        ident(review)
        if review in previous.review_refs: raise ValueError("reused recovery review")
    if obs.at <= previous.at:
        return previous, issues + ["replayed_observation"]
    if issues:
        return CrisisState(obs.at if obs.at <= now else previous.at, "paused", 0, previous.review_refs), issues
    refs = previous.review_refs
    if obs.stress or risk_pause:
        return CrisisState(obs.at, "paused", 0, refs), ["market_stress" if obs.stress else "drawdown_risk_pause"]
    if previous.phase == "normal":
        return CrisisState(obs.at, "normal", 0, refs), []
    if not obs.calm:
        return CrisisState(obs.at, "paused", 0, refs), ["recovery_not_calm"]
    if previous.phase == "restricted":
        if review is not None:
            return CrisisState(obs.at, "normal", 0, refs + (review,)), []
        return CrisisState(obs.at, "restricted", 0, refs), []
    count = min(2, previous.calm_count + 1)
    if previous.calm_count == 2 and review is not None:
        return CrisisState(obs.at, "restricted", 0, refs + (review,)), []
    return CrisisState(obs.at, "review", count, refs), ["recovery_review_required"]


@dataclass(frozen=True, slots=True)
class Intent:
    ref: str
    strategy: str
    version: int
    horizon: Horizon
    symbol: str
    sector: str
    group: str
    adv: D
    direction: str
    value: D
    risk: D
    profile_sha256: str
    strategy_sha256: str
    observation_sha256: str
    expires: int
    lot_id: str | None = None
    protective: bool = False

    def __post_init__(self):
        for v in (self.ref, self.strategy, self.symbol, self.sector, self.group):
            ident(v)
        if type(self.version) is not int or not 1 <= self.version <= 1000 or not isinstance(self.horizon, Horizon):
            raise ValueError("invalid strategy attribution")
        if not all(hash_ok(v) for v in (self.profile_sha256,self.strategy_sha256,self.observation_sha256)):
            raise ValueError("exact profile and observation references required")
        tick(self.expires)
        amount(self.value, positive=True); amount(self.risk); amount(self.adv, positive=True)
        if type(self.protective) is not bool or self.direction not in ("increase", "reduce"):
            raise ValueError("cash-equity fixture direction required")
        if self.direction == "increase":
            if self.lot_id is not None or self.protective or not 0 < self.risk <= self.value:
                raise ValueError("invalid fictional increase")
        else:
            ident(self.lot_id)
            if self.risk != 0: raise ValueError("reduction cannot invent risk credit")


def evaluate(registry, pool, obs, now, previous, intents, *, review=None, reduction_capacity=None):
    """Gross increases checked before netting, never assume sale proceeds or risk relief.
    Results are informational; no fill, allocation, ownership transfer or order created.
    """
    if type(registry) is not ProfileRegistry or not isinstance(intents, tuple) or len(intents) > 1000 or any(type(i) is not Intent for i in intents):
        raise ValueError("typed bounded fixture inputs required")
    if len({i.ref for i in intents}) != len(intents):
        raise ValueError("duplicate intent reference")
    status = registry.status()
    profile = status["fixture_selected"]
    if profile is not None: validate_proposal(profile)
    limits = Limits.parse(profile["limits"]) if profile else None
    baseline = exposure(pool, limits) if limits else None
    risk_pause = bool(baseline and baseline["drawdown_band"] in ("reduce","pause"))
    crisis, issues = advance_crisis(previous, obs, pool, now, review, risk_pause=risk_pause)
    issues = sorted(set(issues + observation_issues(obs, pool, now)))
    invalid_data = bool(observation_issues(obs, pool, now)) or "replayed_observation" in issues
    key = profile["profile_sha256"] if profile else None
    lot_by_id = {l.lot_id:l for l in pool.lots if l.designated}
    # For durable Ledger calls, the confirmed holding units and explicit fixture
    # quote determine sell capacity, not the old accounting mark. The standalone
    # legacy notional preview has no unit source and retains its conservative cap.
    caps = reduction_capacity or {}
    if type(caps) is not dict:
        raise ValueError("typed reduction capacity required")
    requested_lots = {i.lot_id for i in intents if i.direction == "reduce"}
    for lot_id, cap in caps.items():
        if lot_id not in requested_lots or lot_id not in lot_by_id or type(cap) is not dict or set(cap) != {"quantity", "quote"}:
            raise ValueError("foreign reduction capacity")
        if type(cap["quantity"]) is not int or not 0 < cap["quantity"] <= 10**7:
            raise ValueError("invalid held quantity")
        amount(cap["quote"], positive=True)
        if cap["quote"] != cap["quote"].quantize(D(".01")):
            raise ValueError("fixture quote cents required")
    known = {l.symbol:(l.sector,l.group,l.median_daily_value) for l in lot_by_id.values()}
    identities = defaultdict(set)
    for i in intents: identities[i.symbol].add((i.sector,i.group,i.adv))
    for symbol, identity in known.items(): identities[symbol].add(identity)
    rejects = {}
    sells = defaultdict(list)
    buys = []
    for i in sorted(intents, key=lambda i:i.ref):
        reasons = []
        if invalid_data: reasons.append("unsafe_observation")
        if not key: reasons.append("no_selected_fixture_profile")
        if i.profile_sha256 != key: reasons.append("profile_reference_mismatch")
        if i.strategy_sha256 != FIXTURE_VERSIONS.get((i.strategy,i.version,i.horizon)):
            reasons.append("unknown_fixture_strategy_version")
        if i.observation_sha256 != digest(obs): reasons.append("observation_reference_mismatch")
        if not obs.at <= now <= i.expires <= obs.at + MAX_AGE: reasons.append("expired_or_invalid_intent")
        if len(identities[i.symbol]) != 1: reasons.append("conflicting_stock_classification")
        if i.direction == "reduce":
            lot = lot_by_id.get(i.lot_id)
            if lot is None or (i.symbol,i.strategy,i.version,i.horizon)!=(lot.symbol,lot.strategy,lot.strategy_version,lot.horizon):
                reasons.append("unowned_or_wrongly_attributed_lot")
        else:
            if crisis.phase not in ("normal","restricted"): reasons.append("crisis_veto")
            if baseline and baseline["fixture_increase_blocked"]: reasons.append("existing_portfolio_breach")
            if limits and i.risk > pool.nav * limits.risk_trade: reasons.append("trade_risk_limit")
        if reasons: rejects[i.ref] = reasons
        elif i.direction == "reduce": sells[i.lot_id].append(i)
        else: buys.append(i)
    reductions = []
    for lot_id, group in sorted(sells.items()):
        cap = caps.get(lot_id)
        ceiling = cap["quantity"] * cap["quote"] if cap is not None else lot_by_id[lot_id].marked_value
        if sum((i.value for i in group), D(0)) > ceiling:
            for i in group: rejects[i.ref] = ["aggregate_reduction_exceeds_held_value"]
        else: reductions.extend(group)
    # Never cancel a protective reduction by accepting an opposing increase.
    protected = {i.symbol for i in intents if i.direction == "reduce" and i.protective}
    for i in buys:
        if i.symbol in protected: rejects[i.ref] = ["protective_reduction_priority"]
    buys = [i for i in buys if i.ref not in rejects]
    risk_groups = defaultdict(list)
    for i in buys: risk_groups[(i.strategy,i.version,i.horizon,i.symbol)].append(i)
    for group in risk_groups.values():
        if sum((i.risk for i in group),D(0)) > pool.nav*limits.risk_trade:
            for i in group: rejects[i.ref] = ["aggregate_trade_risk_limit"]
    buys = [i for i in buys if i.ref not in rejects]
    gross = sum((i.value for i in buys), D(0))
    if buys:
        reason = None
        if gross > pool.cash:
            reason = "insufficient_uncommitted_cash"
        elif crisis.phase == "restricted" and gross > max(D(0),pool.cash-pool.nav*limits.cash_floor)/2:
            reason = "restricted_recovery_budget"
        else:
            used = {l.lot_id for l in pool.lots}
            potential = []
            n = 0
            for i in buys:
                lot_id = f"FIXTURE_VETO_NEW_{n}"
                while lot_id in used:
                    n += 1
                    lot_id = f"FIXTURE_VETO_NEW_{n}"
                used.add(lot_id)
                potential.append(Lot(lot_id,i.symbol,i.sector,i.group,i.strategy,i.version,
                    i.horizon,i.value,i.risk,i.adv))
            if len(pool.lots)+len(potential)>10000:
                reason = "fixture_capacity_limit"
            elif exposure(Pool(pool.cash-gross,pool.peak_nav,pool.lots+tuple(potential)),limits)["fixture_increase_blocked"]:
                reason = "aggregate_portfolio_veto"
        if reason:
            for i in buys: rejects[i.ref] = [reason]
            buys = []
    # Deterministic matched value by exact references. This is a conflict report,
    # not an internal transfer; gross attribution is retained and nothing is filled.
    remaining = {i.ref:i.value for i in (*buys,*reductions)}
    matches = []
    for b in sorted(buys,key=lambda i:i.ref):
        for s in sorted(reductions,key=lambda i:i.ref):
            if s.symbol != b.symbol or s.protective: continue
            v = min(remaining[b.ref],remaining[s.ref])
            if v:
                remaining[b.ref] -= v; remaining[s.ref] -= v
                matches.append({"increase_ref":b.ref,"reduce_ref":s.ref,"symbol":b.symbol,"offset":v})
    accepted = [{"ref":i.ref,"strategy":i.strategy,"version":i.version,"horizon":i.horizon,
        "symbol":i.symbol,"strategy_sha256":i.strategy_sha256,"direction":i.direction,"gross":i.value,"unmatched":remaining[i.ref],
        "lot_id":i.lot_id,"protective":i.protective}
        for i in sorted((*buys,*reductions),key=lambda i:i.ref)]
    by_ref = {i.ref:i for i in intents}
    return {**({"reduction_capacity": caps} if caps else {}), "mode":MODE,"actual_data":False,"real_approved_strategies":0,"live_approved":False,
        "real_risk_increase_allowed":False,"orders":[],"forced_liquidation":False,
        "profile_sha256":key,"observation_sha256":digest(obs),"pool_sha256":digest(pool),
        "intents_sha256":digest(tuple(sorted(intents,key=lambda i:i.ref))),
        "crisis":crisis,"observation_issues":issues,"baseline":baseline,
        "accepted_fixture_intents":accepted,"conflicts":matches,
        "rejections":[{"ref":ref,"strategy":by_ref[ref].strategy,"version":by_ref[ref].version,
            "horizon":by_ref[ref].horizon,"symbol":by_ref[ref].symbol,"reasons":v}
            for ref,v in sorted(rejects.items())],
        "protective_exit_policy":"retain_existing_reviewed_rules",
        "allocation_or_fill_created":False}


def demo_inputs(registry):
    p = proposal(fixture_answers(),"very_high")
    key = registry.submit(p)
    registry.select_fixture(key,1,"FIXTURE_VETO_SELECTION")
    pool = Pool(D(950),D(1000),(Lot("FIXTURE_OWNED","FIXTURE_X","FIXTURE_SECTOR","FIXTURE_GROUP",
        "FIXTURE_A",1,Horizon.SWING,D(50),D(2),D(50000)),))
    obs = Observation(100,digest(pool),True,True,D(".01"),D(1),D(".95"))
    base = dict(symbol="FIXTURE_X",sector="FIXTURE_SECTOR",group="FIXTURE_GROUP",adv=D(50000),
        profile_sha256=key,observation_sha256=digest(obs),expires=140)
    b = Intent("FIXTURE_BUY","FIXTURE_B",1,Horizon.INTRADAY,direction="increase",value=D(30),risk=D(2),
        strategy_sha256=FIXTURE_VERSIONS[("FIXTURE_B",1,Horizon.INTRADAY)],**base)
    s = Intent("FIXTURE_SELL","FIXTURE_A",1,Horizon.SWING,direction="reduce",value=D(20),risk=D(0),lot_id="FIXTURE_OWNED",
        strategy_sha256=FIXTURE_VERSIONS[("FIXTURE_A",1,Horizon.SWING)],**base)
    return pool,obs,(b,s)


def run_fixture(root):
    registry = ProfileRegistry(root)
    pool,obs,intents = demo_inputs(registry)
    normal = evaluate(registry,pool,obs,101,CrisisState(),intents)
    stress = replace(obs,at=110,broad_loss=D(".08"))
    shock_intents = tuple(replace(i,observation_sha256=digest(stress)) for i in intents)
    shock = evaluate(registry,pool,stress,111,normal["crisis"],shock_intents)
    return {"normal":normal,"shock":shock}
