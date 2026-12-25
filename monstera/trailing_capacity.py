"""Separate constructed trailing and correlated capacity stress. No real inputs,
portfolio records, fills, probabilities, or optimization."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime,timedelta
from decimal import Decimal as D
from pathlib import Path
from .candidate_contract import Plan, RiskState, evaluate_risk, plan_for, POLICY
from .contracts import Horizon, aware, dec, digest
from .forecast_research import ACTIVE
from .journal import Journal
from .ledger import rows,append
from .path_stress import Bar, STEP, TrailingPolicy, evaluate
from .profiles import presets
from .review_protocol import plain
from .runner import lease

SCHEMA="fictional-trailing-capacity-v1"
AT=datetime.fromisoformat("2026-12-24T04:00:00+00:00")
TRAIL=TrailingPolicy(D(".04"),D(".02"))
EXTRA_GAP=D(".03") # stress assumption, not a worst-case bound
MAX_AGE=timedelta(minutes=1)
POLICIES={"trailing":TRAIL,"correlated_extra_gap":EXTRA_GAP,"freshness_seconds":60,
          "capacity":"fully reserve each proposed leg and fee; no proceeds or offsets; one alternative per identity/horizon",
          "scope":"constructed fictional cases, no actual or historical positions, no live promotion",
          "correlation":"all proposed and existing exposures stressed concurrently; no diversification credit"}

@dataclass(frozen=True,slots=True)
class Exposure:
    stock:str
    sector:str
    notional:D
    open_risk:D
    def __post_init__(self):
        if not self.stock or not self.sector:raise ValueError("identity required")
        dec(self.notional,positive=True);dec(self.open_risk,nonnegative=True)
        if self.notional>1 or self.open_risk>1:raise ValueError("fraction exceeds NAV")

@dataclass(frozen=True,slots=True)
class Capacity:
    profile:str
    asof:datetime
    cash:D
    exposure:tuple[Exposure,...]
    day_loss:D
    week_loss:D
    drawdown:D
    def __post_init__(self):
        aware(self.asof)
        if self.profile not in ACTIVE or type(self.exposure) is not tuple or any(type(e) is not Exposure for e in self.exposure):
            raise ValueError("profile-local typed exposure required")
        for x in (self.cash,self.day_loss,self.week_loss,self.drawdown):
            dec(x,nonnegative=True)
            if x>1:raise ValueError("fraction exceeds NAV")
        if self.cash+sum(e.notional for e in self.exposure)>1:raise ValueError("inconsistent NAV")
        identities={}
        for e in self.exposure:
            if identities.setdefault(e.stock,e.sector)!=e.sector:raise ValueError("inconsistent exposure identity")

@dataclass(frozen=True,slots=True)
class Candidate:
    profile:str
    stock:str
    sector:str
    horizon:Horizon
    plan:Plan
    notional:D
    adv:D
    issued:datetime
    asof:datetime
    state_digest:str
    def __post_init__(self):
        if self.profile not in ACTIVE or not self.stock or not self.sector or type(self.horizon) is not Horizon or type(self.plan) is not Plan:
            raise ValueError("typed candidate identity required")
        for x in (self.notional,self.adv):dec(x,positive=True)
        if self.notional>1:raise ValueError("notional exceeds NAV")
        aware(self.issued);aware(self.asof)
        if self.issued<self.asof:raise ValueError("future evidence at issue")


def check_capacity(state,candidates,now):
    if type(state) is not Capacity or type(candidates) is not tuple or not candidates or any(type(c) is not Candidate for c in candidates):
        raise ValueError("typed nonempty profile-local batch required")
    aware(now)
    limits=next(p.limits for p in presets() if p.id==state.profile)
    stock=defaultdict(D);sector=defaultdict(D);identities={}; adv={}; orders=defaultdict(D)
    issues=set();fees=D(0);gross=D(0);existing=D(0);existing_risk=D(0);keys=set();details=[]
    def add_identity(s,sec):
        if s in identities and identities[s]!=sec:issues.add("inconsistent_sector")
        identities[s]=sec
    for e in state.exposure:
        add_identity(e.stock,e.sector);stock[e.stock]+=e.notional;sector[e.sector]+=e.notional
        existing+=e.notional;existing_risk+=e.open_risk
    base_stock=dict(stock);base_sector=dict(sector)
    if not timedelta(0)<=now-state.asof<=MAX_AGE:issues.add("stale_capacity")
    for c in candidates:
        if c.profile!=state.profile:issues.add("foreign_profile");continue
        key=(c.stock,c.horizon)
        if key in keys:issues.add("mutually_exclusive_alternatives")
        keys.add(key)
        if c.state_digest!=digest(state) or c.asof!=state.asof:issues.add("unbound_capacity")
        if not timedelta(0)<=now-c.asof<=MAX_AGE:issues.add("stale_candidate")
        if c.stock in identities and identities[c.stock]!=c.sector:
            issues.add("inconsistent_sector");continue
        add_identity(c.stock,c.sector)
        if c.stock in adv and adv[c.stock]!=c.adv:issues.add("inconsistent_adv")
        adv[c.stock]=min(adv.get(c.stock,c.adv),c.adv)
        risk=RiskState(state.cash,base_stock.get(c.stock,D(0)),base_sector.get(c.sector,D(0)),
                       min(D(1),existing_risk),state.drawdown,state.day_loss,state.week_loss,c.adv,len(state.exposure))
        r=evaluate_risk(state.profile,c.plan,risk,c.notional,now,c.issued)
        details.append({"identity":key,"plan_digest":digest(c.plan),"risk":r})
        issues.update("individual_"+k for k in r["issues"])
        fees+=r["fee_bound"];gross+=r["gross_stressed_loss"]
        stock[c.stock]+=c.notional;sector[c.sector]+=c.notional;orders[c.stock]+=c.notional
    proposed=sum(orders.values(),D(0))
    combined=existing_risk+gross+(existing+proposed)*EXTRA_GAP
    gates={"cash":proposed+fees<=state.cash,
           "stock_cap":all(v<=limits.stock_cap for v in stock.values()),
           "sector_cap":all(v<=limits.sector_cap for v in sector.values()),
           "adv":all(v<=adv[k]*POLICY["adv_fraction"] for k,v in orders.items()),
           "position_count":len(state.exposure)+len(candidates)<=limits.max_positions,
           "open_risk":existing_risk+gross<=limits.open_risk,
           "correlated_open_risk":combined<=limits.open_risk,
           "correlated_daily_loss":state.day_loss+combined<limits.daily_loss,
           "correlated_weekly_loss":state.week_loss+combined<limits.weekly_loss,
           "correlated_drawdown":state.drawdown+combined<limits.drawdown}
    issues.update("aggregate_"+k for k,v in gates.items() if not v)
    return plain({"profile":state.profile,"state_digest":digest(state),"candidate_details":details,"gates":gates,
                  "issues":sorted(issues),"passed":not issues,"reserved_notional":proposed,"reserved_fees":fees,
                  "combined_stop_stress":existing_risk+gross,"correlated_gap_stress":combined,
                  "stock_exposure":dict(stock),"sector_exposure":dict(sector),
                  "actual_data":False,"promotion_allowed":False,"readiness":"NOT_READY"})


def trail_cases():
    f=("1","1.001",".999","1")
    rise=("1.02","1.06","1.001","1.05")
    # A 1.06 high implies next-bar 1.0388 stop; low in rise bar
    # must not trigger retroactively.
    return {
        "prior_high_only":("single",[f,rise,("1.05","1.06","1.039","1.05")],("1.05","1.06","1.04","1.05")),
        "next_bar_gap":("single",[f,rise,("1.02","1.1","1.01","1.08")],f),
        "next_bar_touch":("single",[f,rise,("1.05","1.06","1.03","1.04")],f),
        "next_bar_both":("single",[f,rise,("1.05","1.16","1.03","1.1")],f),
        "never_widens":("single",[f,rise,("1.05","1.055","1.04","1.05"),("1.045","1.05","1.038","1.04")],f),
        "range_entry_high_unknown":("single",[("1.1","1.12",".999","1.001"),f],f),
        "entry_add_ambiguity":("favorable_add",[("1","1.06",".999","1.04")],f),
        "partial_then_trail":("partial_profit",[f,("1.05","1.08","1.04","1.075"),("1.075","1.08","1.05","1.06")],f),
        "add_then_trail":("favorable_add",[f,("1.01","1.03","1.005","1.025"),("1.03","1.06","1.02","1.055"),("1.05","1.06","1.03","1.04")],f),
        "below_activation":("single",[f,("1.02","1.039",".99","1.03")],f),
    }


def capacity_cases(p):
    from dataclasses import replace
    base=Capacity(p,AT,D(".75"),(),D(0),D(0),D(0))
    def c(s="FICT_A",sec="FICT_TECH",h=Horizon.INTRADAY,n=".02",adv="10",state=base,template="single"):
        return Candidate(p,s,sec,h,plan_for(template,h,AT+10*STEP),D(n),D(adv),AT,AT,digest(state))
    a=c();b=c("FICT_B","FICT_MEDIA")
    limits=next(x.limits for x in presets() if x.id==p)
    cap=limits.stock_cap
    h=Horizon.SWING
    existing=replace(base,cash=D(".50"),exposure=(Exposure("FICT_A","FICT_TECH",cap-D(".03"),D(".001")),))
    sec_existing=replace(base,cash=D(".50"),exposure=tuple(
        Exposure("FICT_EXIST_"+str(i),"FICT_TECH",(limits.sector_cap-D(".03"))/D(5),D(".0001")) for i in range(5)))
    return {
        "small_distinct":(base,(a,b),AT),
        "alternatives":(base,(a,c(template="partial_profit")),AT),
        "cross_horizon_concentration":(existing,(c(state=existing),c(h=h,state=existing)),AT),
        "aggregate_adv":(base,(c(adv="3"),c(h=h,adv="3")),AT),
        "aggregate_sector":(sec_existing,(c(state=sec_existing),c(s="FICT_B",state=sec_existing)),AT),
        "sector_conflict":(base,(a,c(sec="FICT_OTHER",h=h)),AT),
        "foreign_profile":(base,(replace(a,profile=next(x for x in ACTIVE if x!=p)),),AT),
        "stale_capacity":(base,(a,),AT+2*STEP),
        "unbound_state":(base,(replace(a,state_digest="0"*64),),AT),
        "correlated_loss":(replace(base,day_loss=next(x.limits.daily_loss for x in presets() if x.id==p)-D(".001")),(),AT),
        "aggregate_cash":(replace(base,cash=D(".03")),(),AT),
        "correlated_week":(replace(base,week_loss=limits.weekly_loss-D(".001")),(),AT),
        "correlated_drawdown":(replace(base,drawdown=limits.drawdown-D(".001")),(),AT),
        "aggregate_position_count":(replace(base,cash=D(".50"),exposure=tuple(
            Exposure("FICT_EXIST_"+str(i),"FICT_OTHER",D(".001"),D(".0001")) for i in range(limits.max_positions-1))),(),AT),
        "aggregate_open":(replace(base,cash=D(".50"),exposure=(Exposure("FICT_EXIST","FICT_OTHER",D(".01"),limits.open_risk-D(".001")),)),(),AT),
    }


def inputs():
    from dataclasses import replace
    trails=[];capacities=[]
    for name,(template,raw,pad) in trail_cases().items():
        bars=tuple(Bar(AT+i*STEP,*map(D,x)) for i,x in enumerate(raw+[pad]*(30-len(raw))))
        plan=plan_for(template,Horizon.INTRADAY,AT+10*STEP)
        trails.append((name,plan,bars))
    for p in ACTIVE:
        for name,(state,batch,now) in capacity_cases(p).items():
            if not batch:
                # Bind deliberately constructed batches to the modified state.
                a=Candidate(p,"FICT_A","FICT_TECH",Horizon.INTRADAY,plan_for("single",Horizon.INTRADAY,AT+10*STEP),
                            D(".02"),D("10"),AT,AT,digest(state))
                batch=(a,) if name in ("correlated_loss","correlated_week","correlated_drawdown") else (a,replace(a,stock="FICT_B"))
            capacities.append((name,state,batch,now))
    return trails,capacities


def run(root,phase="audit"):
    root=Path(root)
    if phase not in ("audit","status") or root.is_symlink():raise ValueError("invalid trailing/capacity state")
    root.mkdir(parents=True,exist_ok=True);path=root/"trailing-capacity.sqlite3"
    with lease(root/"trailing-capacity.lock"):
        if any(x.name not in {"trailing-capacity.sqlite3","trailing-capacity.lock"} or x.is_symlink() for x in root.iterdir()):
            raise ValueError("foreign state")
        if phase=="status" and not path.exists():raise ValueError("state missing")
        t,c=inputs()
        spec=plain({"schema":SCHEMA,"policy":POLICIES,"trailing_roster":[(n,digest(p),digest(b)) for n,p,b in t],
                    "capacity_roster":[(n,s.profile,digest(s),digest(b),now) for n,s,b,now in c],
                    "actual_data":False,"promotion_allowed":False})
        j=Journal(path)
        try:
            old=rows(j)
            if len(old)>2 or (phase=="status" and len(old)!=2):raise ValueError("incomplete or foreign state")
            def seal(i,kind,value):
                nonlocal old
                if len(old)==i:append(j,kind,value,old);old=rows(j)
                elif old[i][1]!=kind or old[i][2]!=value:raise ValueError("changed sealed evidence")
            seal(0,"plan",spec)
            result=plain({"trailing":[{"name":n,"result":evaluate(p,b,AT,AT+30*STEP,trailing=TRAIL)} for n,p,b in t],
                          "capacity":[{"name":n,"result":check_capacity(s,b,now)} for n,s,b,now in c],
                          "readiness":"NOT_READY","historical_independent_observations":0,"actual_data":False,"promotion_allowed":False})
            seal(1,"evaluated",result)
            return {"plan":spec,"evaluated":result}
        finally:j.close()
