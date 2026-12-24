"""Profile-local specifications; only raw evidence is shared across competitors."""
from dataclasses import dataclass
from decimal import Decimal as D
from datetime import datetime
from pathlib import Path
import re,json
from .contracts import Horizon, aware, dec, digest

@dataclass(frozen=True, slots=True)
class Limits:
    risk_trade: D
    drawdown: D
    stock_cap: D
    sector_cap: D
    max_positions: int
    daily_loss: D
    weekly_loss: D
    open_risk: D
    def __post_init__(self):
        for key in ("risk_trade","drawdown","stock_cap","sector_cap","daily_loss","weekly_loss","open_risk"):
            val=getattr(self,key); dec(val,positive=True)
            if val>1: raise ValueError(key)
        if type(self.max_positions)!=int or self.max_positions<1: raise ValueError("max_positions")
        if not self.risk_trade<=self.open_risk or not self.stock_cap<=self.sector_cap: raise ValueError("inconsistent limits")
        if not self.daily_loss<=self.weekly_loss<=self.drawdown: raise ValueError("inconsistent loss thresholds")

@dataclass(frozen=True, slots=True)
class Profile:
    id: str
    style: str
    strategy: str
    limits: Limits|None
    passive: bool=False
    def __post_init__(self):
        if not re.fullmatch("[a-z][a-z0-9_]{1,39}",self.id): raise ValueError("invalid profile id")
        if not self.style or not self.strategy or type(self.passive)!=bool: raise ValueError("invalid profile")
        if self.passive != (self.limits is None): raise ValueError("passive must not have active risk settings")
    def model_namespace(self, model_id):
        if not re.fullmatch("[a-zA-Z0-9_.-]{1,64}",model_id): raise ValueError("invalid model name")
        return self.id+":"+model_id

def presets():
    def p(i,style,s,r,dd,stock,sector,n,day,week,op):
        return Profile(i,style,s,Limits(*map(D,(r,dd,stock,sector)),n,*map(D,(day,week,op))))
    return (
        p("bheema","Very aggressive","momentum_and_event_catalyst",".02",".35",".20",".35",8,".04",".08",".06"),
        p("arjuna","Aggressive","trend_and_growth",".015",".25",".15",".30",10,".03",".06",".045"),
        p("bhisma","Balanced","quality_value_and_momentum",".01",".18",".10",".25",12,".02",".04",".03"),
        p("yudhishtir","Safe","defensive_quality_low_volatility",".005",".10",".07",".20",15,".01",".02",".015"),
        Profile("vidura","Passive benchmark","nifty_500_index_fund",None,True))

@dataclass(frozen=True, slots=True)
class LeagueConfig:
    profiles: tuple[Profile,...]
    virtual_capital: D|None
    start: datetime|None
    # Explicit user-confirmed capital/allocation only in a later live-readiness gate.
    actual_capital: D|None=None
    time_allocations: tuple[tuple[Horizon,D],...]=()
    enabled_paper_horizons: frozenset[Horizon]=frozenset()
    permitted_actual_horizons: frozenset[Horizon]=frozenset()
    liquidity_median_value: D=D("50000000")
    liquidity_adv_fraction: D=D(".01")
    liquidity_months: int=6
    limits_confirmed: bool=False
    kill_switch: bool=True
    def __post_init__(self):
        if not isinstance(self.profiles,tuple) or not all(isinstance(p,Profile) for p in self.profiles): raise ValueError("typed profiles")
        ids=[p.id for p in self.profiles]
        if len(set(ids))!=len(ids) or not {p.id for p in presets()}<=set(ids): raise ValueError("five unique required profiles")
        if sum(p.passive for p in self.profiles)!=1 or not next(p for p in self.profiles if p.id=="vidura").passive: raise ValueError("Vidura alone is passive")
        if self.virtual_capital is not None: dec(self.virtual_capital,positive=True)
        if self.start is not None: aware(self.start)
        if (self.virtual_capital is None)!=(self.start is None): raise ValueError("capital and start together")
        if self.actual_capital is not None: dec(self.actual_capital,positive=True)
        if not isinstance(self.time_allocations,tuple): raise ValueError("immutable allocations")
        alloc=dict(self.time_allocations)
        if len(alloc)!=len(self.time_allocations): raise ValueError("duplicate horizon")
        if alloc:
            if set(alloc)!=set(Horizon) or not all(isinstance(h,Horizon) for h in alloc): raise ValueError("all four horizons required")
            for v in alloc.values(): dec(v,nonnegative=True)
            if sum(alloc.values())!=1: raise ValueError("allocations must total 100%")
        for hs in (self.enabled_paper_horizons,self.permitted_actual_horizons):
            if not isinstance(hs,frozenset) or not all(isinstance(h,Horizon) for h in hs): raise ValueError("invalid horizon set")
        if self.enabled_paper_horizons and (not alloc or any(alloc[h]==0 for h in self.enabled_paper_horizons)): raise ValueError("enabled horizon requires positive allocation")
        dec(self.liquidity_median_value,positive=True); dec(self.liquidity_adv_fraction,positive=True)
        if self.liquidity_adv_fraction>1 or type(self.liquidity_months)!=int or self.liquidity_months<1: raise ValueError("invalid liquidity")
        if type(self.limits_confirmed)!=bool or type(self.kill_switch)!=bool: raise ValueError("boolean required")
    @property
    def live_alerts(self): return False
    def profile(self,profile_id):
        return next(p for p in self.profiles if p.id==profile_id)
    @property
    def fingerprint(self): return digest(self)

def load_config(path):
    raw=json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw,dict): raise ValueError("object required")
    allowed={"profiles","virtual_capital","start","actual_capital","time_allocations","enabled_paper_horizons","permitted_actual_horizons","liquidity_median_value","liquidity_adv_fraction","liquidity_months","limits_confirmed","kill_switch"}
    if set(raw)-allowed: raise ValueError("unknown/unsupported setting")
    def money(v):
        if not isinstance(v,str): raise ValueError("decimal strings required")
        return D(v)
    if "profiles" in raw:
        ps=[]
        for x in raw["profiles"]:
            if set(x)!={"id","style","strategy","limits","passive"}: raise ValueError("profile schema")
            lim=x["limits"]
            if lim is not None:
                if set(lim)!=set(Limits.__dataclass_fields__): raise ValueError("limits schema")
                lim=Limits(**{k:v if k=="max_positions" else money(v) for k,v in lim.items()})
            ps.append(Profile(x["id"],x["style"],x["strategy"],lim,x["passive"]))
        raw["profiles"]=tuple(ps)
    else: raw["profiles"]=presets()
    for k in ("virtual_capital","actual_capital","liquidity_median_value","liquidity_adv_fraction"):
        if k in raw and raw[k] is not None: raw[k]=money(raw[k])
    if raw.get("start") is not None: raw["start"]=datetime.fromisoformat(raw["start"])
    raw.setdefault("virtual_capital",None);raw.setdefault("start",None)
    if "time_allocations" in raw:
        raw["time_allocations"]=tuple((Horizon(k),money(v)) for k,v in raw["time_allocations"].items())
    for k in ("enabled_paper_horizons","permitted_actual_horizons"):
        if k in raw:
            if not isinstance(raw[k],list): raise ValueError("horizon list")
            raw[k]=frozenset(Horizon(v) for v in raw[k])
    return LeagueConfig(**raw)
