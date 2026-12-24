"""Independent per-profile agent pipeline with real execution events, fixture-only."""
from dataclasses import dataclass
from datetime import datetime,date,timedelta,timezone
from decimal import Decimal as D
from enum import StrEnum
from .contracts import *
from .models import *
from .evidence import EvidenceStore,Kind,Metric,Scope,Period,Unit,Clock,record_id
from .fundamentals import ResearchView
from .decision import ProfileIdea,ProfileReport,Liquidity,Cost,evaluate
from .state import ProfileState
from .access import Use

@dataclass(frozen=True,slots=True)
class Policy:
    revenue_growth:D
    eps_growth:D
    conversion:D
    debt_equity:D
    max_pe:D
    min_momentum:D
    max_volatility:D
    stop_atr:D
    regimes:frozenset[Regime]
POLICY={
 "bheema":Policy(D(15),D(15),D(70),D("1.5"),D(75),D(".005"),D(".06"),D("2.5"),frozenset(Regime)),
 "arjuna":Policy(D(12),D(10),D(80),D("1.25"),D(50),D(".001"),D(".04"),D("2"),frozenset({Regime.UP,Regime.SIDE,Regime.VOLATILE})),
 "bhisma":Policy(D(5),D(5),D(90),D(1),D(35),D(0),D(".025"),D("1.8"),frozenset({Regime.UP,Regime.SIDE})),
 "yudhishtir":Policy(D(4),D(3),D(100),D(".6"),D(25),D("-.005"),D(".015"),D("1.5"),frozenset({Regime.UP,Regime.SIDE}))
}
# Fixed conservative forecast attenuation, not fitted or calibrated. Never
# increase exposure above the profile risk cap in an adverse regime.
REGIME_MULTIPLIER={Regime.UP:D(1),Regime.SIDE:D(".8"),Regime.DOWN:D(".45"),Regime.VOLATILE:D(".5")}
ADVERSE={"default","fraud","auditor_resignation","regulatory_action","insolvency","material_dilution"}
@dataclass(frozen=True,slots=True)
class Inputs:
    instrument:Instrument
    quote:Quote
    stock:PriceHistory
    market:PriceHistory
    store:EvidenceStore
    cutoff:datetime
    horizon:Horizon
    financial_start:date
    financial_end:date
    annual_start:date
    annual_end:date
    business_type:str
    coverage:Evidence
    liquidity:Liquidity
    cost:Cost
    rights:dict
    def __post_init__(self):
        aware(self.cutoff)
        if not isinstance(self.horizon,Horizon):raise ValueError("typed horizon")
        if self.business_type not in ("nonfinancial","lender"):raise ValueError("explicit business class")
        if self.stock.candles[0].isin!=self.instrument.isin or self.stock.candles[0].exchange!=self.instrument.exchange:raise ValueError("stock identity mismatch")
        if self.quote.isin!=self.instrument.isin or self.quote.exchange!=self.instrument.exchange:raise ValueError("quote identity mismatch")
        if self.market.candles[0].isin==self.instrument.isin:raise ValueError("benchmark must be separate")
        if self.financial_start>self.financial_end or self.annual_start>self.annual_end:raise ValueError("financial date range")
        from types import MappingProxyType
        object.__setattr__(self,"rights",MappingProxyType(dict(self.rights)))

class EventState(StrEnum):
    RUNNING="running"
    COMPLETE="complete"
    REJECTED="rejected"
    VETO="veto"
    ERROR="error"
    SKIPPED="skipped"

@dataclass(frozen=True,slots=True)
class WorkflowEvent:
    run_id:str
    profile:str
    seq:int
    agent:Agent
    status:EventState
    processed_at:datetime
    data_cutoff:datetime
    reason:str
    evidence_hashes:tuple[str,...]

@dataclass(frozen=True,slots=True)
class Opinion:
    agent:Agent
    supports:bool
    reason:str
    evidence:tuple[Evidence,...]

@dataclass(frozen=True,slots=True)
class Run:
    profile:str
    horizon:Horizon
    run_id:str
    regime:Regime|None
    forecast_return:D|None
    model:Baseline|None
    idea:ProfileIdea|None
    result:object|None
    opinions:tuple[Opinion,...]
    events:tuple[WorkflowEvent,...]
    readiness:Stage=Stage.NOT_READY
    probability:None=None

def unique(e):return tuple({digest(x):x for x in e}.values())

def run_profile(state:ProfileState,inp:Inputs,*,event_sink=None):
    """Run all seven analysts, then a real risk gate and committee. Sink receives
    genuine start/end workflow records. No alert delivery. Exceptions fail closed."""
    # Reject non-fictional evidence before any workflow/journal writes.
    provenance=(inp.quote.evidence,inp.coverage,*(b.evidence for b in inp.stock.candles),*(b.evidence for b in inp.market.candles))
    if any(e.synthetic is not True or not e.url.startswith("fixture:") for e in provenance):
        raise PermissionError("offline fixture research only")
    p=state.profile; now=inp.cutoff;h=inp.horizon
    if p.passive:raise ValueError("Vidura cannot run active analysts")
    if p.id not in POLICY:raise ValueError("new profile needs distinct approved model policy")
    if state.snapshot.at>now:raise ValueError("future portfolio state")
    policy=POLICY[p.id]
    rid=digest((p.id,h,now,inp.instrument.isin,inp.quote,tuple(inp.stock.expected_times),state.head))
    events=[];opinions=[];v=ResearchView(inp.store,now,Clock.LIVE)
    current=None;pred=None;model=None;idea=None;result=None
    def emit(agent,status,reason="",e=()):
        x=WorkflowEvent(rid,p.id,len(events)+1,agent,status,datetime.now(timezone.utc),now,reason,tuple(digest(z) for z in unique(e)))
        state.record_workflow(x);events.append(x)
        if event_sink is not None:event_sink(x)
    def op(agent,fn):
        emit(agent,EventState.RUNNING)
        try:
            ok,reason,ev=fn(); ev=unique(ev)
            if not ev or any(not e.synthetic or not e.usable_at(now) or e.rights_id not in inp.rights or not inp.rights[e.rights_id].allows(Use.PAPER) for e in ev):
                raise ValueError("unusable or missing evidence")
            o=Opinion(agent,bool(ok),reason,ev);opinions.append(o);emit(agent,EventState.COMPLETE if ok else EventState.REJECTED,reason,ev)
        except (ValueError,PermissionError,KeyError,ArithmeticError) as e:
            o=Opinion(agent,False,str(e),());opinions.append(o);emit(agent,EventState.ERROR,str(e))
        return o
    def evidence_values(*values):
        ids=set(k for x in values for k in x.record_ids)
        return tuple(inp.store.evidence(r) for r in inp.store.asof(now) if record_id(r) in ids)
    def data():
        nonlocal a,b,current
        a=inp.stock.asof(now,inp.rights);b=inp.market.asof(now,inp.rights)
        if inp.stock.interval_minutes!=SPECS[h].minutes or inp.market.interval_minutes!=SPECS[h].minutes:raise ValueError("wrong horizon interval")
        current=features(a,b,SPECS[h].minutes)
        if not inp.coverage.synthetic or not inp.coverage.usable_at(now):raise ValueError("synthetic coverage missing")
        maxage=900 if SPECS[h].minutes else 4*86400
        ok=(now-a[-1].evidence.available_at).total_seconds()<=maxage and inp.instrument.eligibility_verified and inp.instrument.liquid
        return ok,"completed aligned price history and eligible identity" if ok else "stale/unverified data",(inp.coverage,a[-1].evidence,b[-1].evidence,inp.quote.evidence)
    a=b=()
    data_o=op(Agent.DATA,data)
    def news():
        docs=[r for r in inp.store.asof(now) if getattr(r,'entity_ids',()) and inp.instrument.isin in r.entity_ids and (now-r.stamp.available(Clock.LIVE)).total_seconds()<=90*86400]
        bad=[r.category for r in docs if r.category in ADVERSE]
        # Only structured category, never interpret arbitrary article text.
        ev=(inp.coverage,)+tuple(inp.store.evidence(r) for r in docs)
        return not bad,("verified classified adverse event: "+", ".join(sorted(set(bad)))) if bad else "no classified adverse event in supplied verified fixture coverage",ev
    op(Agent.NEWS,news)
    fundamentals={}
    def fundamental():
        q=(inp.instrument.isin,Scope.CONSOLIDATED,Period.QUARTER,inp.financial_start,inp.financial_end)
        ann=(inp.instrument.isin,Scope.CONSOLIDATED,Period.YEAR,inp.annual_start,inp.annual_end)
        if (now.date()-inp.financial_end).days>180 or (now.date()-inp.annual_end).days>550:raise ValueError("stale financial reporting periods")
        g=v.yoy(*q,Metric.REVENUE);eps=v.yoy(*q,Metric.EPS);annual=v.facts(*ann,Metric.EPS)
        if inp.business_type=="lender":
            point=(inp.instrument.isin,Scope.CONSOLIDATED,Period.POINT,inp.financial_end,inp.financial_end)
            gn=v.facts(*point,Metric.GNPA);car=v.facts(*point,Metric.CAR);nim=v.facts(*q,Metric.NIM)
            vs=(g,eps,annual,gn,car,nim)
            if any(x.value is None for x in vs):raise ValueError("lender evidence incomplete")
            if annual.value<=0:raise ValueError("nonpositive annual EPS")
            pe=inp.quote.last/annual.value
            limit={"bheema":D(5),"arjuna":D(4),"bhisma":D(3),"yudhishtir":D(2)}[p.id]
            ok=g.value>=policy.revenue_growth and eps.value>=policy.eps_growth and gn.value<=limit and car.value>=15 and nim.value>0 and pe<=policy.max_pe
            fundamentals.update(pe=pe,gnpa=gn.value)
            return ok,"lender growth, asset quality, capital and P/E checked",evidence_values(*vs)
        c=v.cash_conversion(*q);point=(inp.instrument.isin,Scope.CONSOLIDATED,Period.POINT,inp.financial_end,inp.financial_end)
        debt=v.facts(*point,Metric.DEBT);eq=v.facts(*point,Metric.EQUITY);fcf=v.free_cash_flow(*q)
        vs=(g,eps,annual,c,debt,eq,fcf)
        if any(x.value is None for x in vs) or eq.value<=0 or annual.value<=0:raise ValueError("fundamentals incomplete or nonpositive base")
        de=debt.value/eq.value;pe=inp.quote.last/annual.value
        ok=g.value>=policy.revenue_growth and eps.value>=policy.eps_growth and c.value>=policy.conversion and de<=policy.debt_equity and pe<=policy.max_pe and (fcf.value>=0 or p.id=="bheema")
        fundamentals.update(de=de,pe=pe,fcf=fcf.value)
        return ok,f"growth {g.value}% / EPS {eps.value}%, cash conversion {c.value}%, D/E {de}, P/E {pe:.2f}",evidence_values(*vs)
    op(Agent.FUNDAMENTAL,fundamental)
    def tech():
        if current is None:raise ValueError("features unavailable")
        yes=current.momentum20>=policy.min_momentum and current.volatility<=policy.max_volatility
        return yes,f"momentum20={current.momentum20:.5f}; volatility={current.volatility:.5f}; volume ratio={current.volume_ratio:.3f}",(a[-1].evidence,b[-1].evidence)
    op(Agent.TECHNICAL,tech)
    def macro():
        india=v.macro("cpi_yoy","IN","monthly","NSA",Unit.PERCENT);global_rate=v.macro("policy_rate","US","daily","NA",Unit.PERCENT)
        if india.value is None or global_rate.value is None or current is None:raise ValueError("macro/regime input missing")
        cap={"bheema":D(10),"arjuna":D(8),"bhisma":D(7),"yudhishtir":D(6)}[p.id]
        rate_cap={"bheema":D(9),"arjuna":D(7),"bhisma":D(6),"yudhishtir":D(5)}[p.id]
        ok=current.regime in policy.regimes and india.value<=cap and global_rate.value<=rate_cap
        me=evidence_values(india,global_rate)
        if not me or any((now-e.available_at).total_seconds()>120*86400 for e in me):raise ValueError("macro release stale")
        return ok,f"{current.regime}; domestic inflation {india.value}%; global policy rate {global_rate.value}%",me+(b[-1].evidence,)
    op(Agent.MACRO,macro)
    def quant():
        nonlocal model,pred
        if current is None:raise ValueError("features unavailable")
        model=fit(p,h,inp.stock,inp.market,now,inp.rights)
        pred=model.predict(p,h,current)
        return pred>0,f"unvalidated {model.samples} nonoverlapping label baseline; forecast {pred:.6f}",(a[-1].evidence,b[-1].evidence)
    op(Agent.QUANT,quant)
    def bear():
        if current is None or not fundamentals:raise ValueError("bear evidence incomplete")
        bad=any(o.agent==Agent.NEWS and not o.supports for o in opinions)
        maxdraw={"bheema":D(".45"),"arjuna":D(".30"),"bhisma":D(".20"),"yudhishtir":D(".12")}[p.id]
        recent=a[-21:];dd=(max(x.close for x in recent)-recent[-1].close)/max(x.close for x in recent)
        stretch=fundamentals["pe"]>policy.max_pe*D(".9")
        ok=not bad and dd<=maxdraw and not stretch and current.volatility<=policy.max_volatility
        e=next((o.evidence for o in opinions if o.agent==Agent.FUNDAMENTAL),())
        return ok,f"bear case: recent fall {dd:.4f}; valuation stretched={stretch}; adverse classified news={bad}",(a[-1].evidence,)+e
    op(Agent.BEAR,bear)
    if any(not o.supports for o in opinions) or model is None or pred is None or current is None:
        emit(Agent.RISK,EventState.SKIPPED,"no sufficiently supported idea")
        emit(Agent.COMMITTEE,EventState.REJECTED,"independent evidence gate failed")
    else:
        emit(Agent.RISK,EventState.RUNNING)
        entry=inp.quote.ask*D("1.0015");stop=inp.quote.ask-current.atr*policy.stop_atr;target=entry*(1+pred*REGIME_MULTIPLIER[current.regime])
        if stop<=0 or stop>=inp.quote.bid or target<=entry or (target-entry)/(entry-stop)<D("1.1"):
            emit(Agent.RISK,EventState.VETO,"invalid geometry or insufficient hypothetical reward/risk")
            emit(Agent.COMMITTEE,EventState.REJECTED,"risk veto")
        else:
            evidence=unique(tuple(e for o in opinions for e in o.evidence))
            core=Idea(inp.instrument,h,Action.ENTRY,now,now+(timedelta(minutes=15) if h==Horizon.INTRADAY else timedelta(days=4)),SPECS[h].duration_sessions,
                      inp.quote.bid,entry,stop,target,model.model_id,Stage.NOT_READY,
                      tuple(o.reason for o in opinions if o.agent!=Agent.BEAR)+(f"regime haircut {REGIME_MULTIPLIER[current.regime]}",),tuple(o.reason for o in opinions if o.agent==Agent.BEAR),evidence,None)
            idea=ProfileIdea(p.id,core)
            reports=tuple(ProfileReport(p.id,idea.id,AgentReport(o.agent,o.supports,o.reason,o.evidence)) for o in opinions)
            if idea.id in state.disposed:
                emit(Agent.RISK,EventState.VETO,"duplicate previously assessed idea",evidence)
                emit(Agent.COMMITTEE,EventState.REJECTED,"duplicate idea",evidence)
            else:
                result=evaluate(idea,inp.quote,state,inp.liquidity,inp.cost,now,dict(inp.rights),reports)
                state.record_assessment(idea.id,result)
                veto=result.disposition==Decision.REJECTED
                emit(Agent.RISK,EventState.VETO if veto else EventState.COMPLETE,"; ".join(result.reasons),evidence)
                emit(Agent.COMMITTEE,EventState.REJECTED if veto else EventState.COMPLETE,"risk veto" if veto else "RESEARCH ONLY; unvalidated, no probability or live delivery",evidence)
    return Run(p.id,h,rid,current.regime if current else None,pred,model,idea,result,tuple(opinions),tuple(events))
