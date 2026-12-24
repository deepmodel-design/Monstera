"""Per-profile deterministic risk gate and independent report envelope."""
from dataclasses import dataclass
from decimal import Decimal as D, ROUND_FLOOR
from datetime import datetime
from .contracts import Agent,AgentReport,Idea,Quote,Action,Stage,Decision,digest,aware,dec
from .access import Rights,Use
from .state import ProfileState
REQUIRED=frozenset({Agent.DATA,Agent.NEWS,Agent.FUNDAMENTAL,Agent.TECHNICAL,Agent.MACRO,Agent.QUANT,Agent.BEAR})

@dataclass(frozen=True,slots=True)
class ProfileIdea:
    profile: str
    idea: Idea
    @property
    def id(self): return digest(self)

@dataclass(frozen=True,slots=True)
class ProfileReport:
    profile: str
    idea_id: str
    report: AgentReport

@dataclass(frozen=True,slots=True)
class Liquidity:
    # Module 2 independently derives these numbers from six calendar months.
    isin: str
    at: datetime
    median_value: D
    mean_value: D
    months: int
    verified: bool=False
    def __post_init__(self):
        aware(self.at);dec(self.median_value,nonnegative=True);dec(self.mean_value,nonnegative=True)
        if type(self.months)!=int or self.months<1 or type(self.verified)!=bool: raise ValueError("liquidity contract")

@dataclass(frozen=True,slots=True)
class Cost:
    per_share_roundtrip: D
    entry_cost_per_share: D
    fixed_cost: D
    verified: bool=False
    def __post_init__(self):
        for x in (self.per_share_roundtrip,self.entry_cost_per_share,self.fixed_cost): dec(x,nonnegative=True)
        if self.entry_cost_per_share>self.per_share_roundtrip or type(self.verified)!=bool: raise ValueError("cost contract")

@dataclass(frozen=True,slots=True)
class Result:
    profile: str
    idea_id: str
    disposition: Decision
    quantity: int
    reasons: tuple[str,...]
    modeled_risk: D|None=None
    readiness: Stage=Stage.NOT_READY

def evaluate(envelope:ProfileIdea,quote:Quote,state:ProfileState,liquidity:Liquidity,cost:Cost,now:datetime,rights:dict[str,Rights],reports:tuple[ProfileReport,...]):
    """No market delivery or fills: result is RESEARCH_ONLY or REJECTED."""
    aware(now);i=envelope.idea;p=state.profile;cfg=state.config;s=state.snapshot
    errors=[]
    def require(ok,why):
        if not ok: errors.append(why)
    def result(d,q,reasons,risk=None):return Result(p.id,envelope.id,d,q,tuple(dict.fromkeys(reasons)),risk)
    require(envelope.profile==p.id,"foreign profile")
    require(state.current(),"stale or corrupt profile journal; reopen")
    require(not p.passive,"Vidura is passive")
    try: model_ok=i.model_id==p.model_namespace(i.model_id.split(":",1)[-1])
    except ValueError: model_ok=False
    require(model_ok,"foreign or missing model namespace")
    require(isinstance(reports,tuple),"immutable reports")
    require(len(reports)==len(REQUIRED) and {r.report.agent for r in reports}==REQUIRED,"missing, duplicate or unauthorized agents")
    for r in reports:
        require(r.profile==p.id and r.idea_id==envelope.id,"cross-profile report or wrong idea")
        require(r.report.supports,f"{r.report.agent}: {r.report.reason}")
        require(bool(r.report.evidence) and all(e.usable_at(i.generated_at) and digest(e) in {digest(x) for x in i.evidence} for e in r.report.evidence),"report evidence missing/future")
    inst=i.instrument
    require(inst.eligibility_verified and inst.mainboard and inst.listed and inst.liquid and not inst.restrictions,"ineligible instrument")
    require(inst.exchange!="NSE" or inst.series=="EQ","non-EQ NSE series")
    require(inst.exchange!="BSE" or inst.series in ("A","B"),"non-mainboard or unapproved BSE group")
    require(0<=(now-inst.status_asof).total_seconds()<=86400,"stale/future eligibility")
    require(quote.isin==inst.isin and quote.exchange==inst.exchange,"quote identity")
    require(0<=(now-quote.at).total_seconds()<=120 and quote.at<=i.generated_at,"stale/future quote")
    require(quote.spread_fraction<=D(".005"),"wide spread")
    require(i.generated_at<=now<i.expires_at,"inactive idea")
    for e in (*i.evidence,quote.evidence):
        rule=rights.get(e.rights_id)
        require(e.usable_at(i.generated_at) and rule is not None and rule.id==e.rights_id and rule.allows(Use.PAPER),"future evidence / unverified rights")
        # Initial module only computes with synthetic fixtures, regardless of claimed permission.
        require(e.synthetic,"real data not enabled in Module 1")
    require(s.verified and 0<=(now-s.at).total_seconds()<=120,"stale/unverified portfolio")
    require(liquidity.verified and liquidity.isin==inst.isin and 0<=(i.generated_at-liquidity.at).total_seconds()<=86400 and liquidity.months==cfg.liquidity_months,"liquidity unverified or stale")
    require(liquidity.median_value>=cfg.liquidity_median_value and liquidity.mean_value>0,"liquidity below floor")
    require(cost.verified,"unverified cost")
    held=next((h for h in s.holdings if h.isin==inst.isin),None)
    require(held is None or held.horizon==i.horizon,"open holding cannot change horizon")
    require(i.action!=Action.AVERAGE_DOWN,"averaging down not validated")
    if i.action==Action.AVERAGE_UP:
        require(held is not None,"averaging requires existing holding")
        require(False,"averaging up cost-basis verification deferred to ledger")
    if i.action==Action.ENTRY: require(held is None,"entry cannot silently average")
    if i.action in (Action.EXIT,Action.PROFIT_BOOK): require(False,"exit sizing deferred; risk locks do not prevent later reduction advice")
    require(i.entry_low<=quote.ask<=i.entry_high,"entry out of range")
    if cfg.kill_switch or state.halted:errors.append("alert kill switch engaged")
    if state.drawdown_locked or state.day_locked or state.week_locked:errors.append("profile loss lock")
    if errors:return result(Decision.REJECTED,0,errors)
    if not cfg.limits_confirmed or i.horizon not in cfg.enabled_paper_horizons:
        return result(Decision.RESEARCH,0,["limits or paper horizon not approved"])
    l=p.limits;nav=s.nav
    require(nav>0,"no equity remaining")
    require(len(s.holdings)<l.max_positions or held is not None,"position count cap")
    if errors:return result(Decision.REJECTED,0,errors)
    loss=i.entry_high-i.stop*(1-D(".02"))+cost.per_share_roundtrip
    reward=i.target-i.entry_high-cost.per_share_roundtrip
    require(reward>0,"nonpositive modeled reward")
    budget=min(nav*l.risk_trade,nav*l.open_risk-s.total_risk)
    sector=sum((h.value for h in s.holdings if h.sector==inst.sector),D(0))
    sleeve=sum((h.value for h in s.holdings if h.horizon==i.horizon),D(0))
    unit=i.entry_high+cost.entry_cost_per_share
    # Strict < ADV percentage even when exactly integer; include fees conservatively.
    adv_limit=liquidity.mean_value*cfg.liquidity_adv_fraction
    limits=[(budget-cost.fixed_cost)/loss,(s.cash-cost.fixed_cost)/unit,
        (nav*l.stock_cap-(held.value if held else D(0))-cost.fixed_cost)/unit,
        (nav*l.sector_cap-sector-cost.fixed_cost)/unit,
        (nav*dict(cfg.time_allocations)[i.horizon]-sleeve-cost.fixed_cost)/unit,
        (adv_limit-cost.fixed_cost)/unit]
    n=max(0,int(min(limits).to_integral_value(rounding=ROUND_FLOOR)))
    if n>0 and n*unit+cost.fixed_cost>=adv_limit:n-=1
    require(n>0,"no whole shares within risk/cash/liquidity limits")
    if errors:return result(Decision.REJECTED,0,errors)
    return result(Decision.RESEARCH,n,["synthetic sizing only; NOT READY"],n*loss+cost.fixed_cost)
