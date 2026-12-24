"""Fictional local Trader suitability, versioned profile and exposure rehearsal.

No real questionnaire answers, balances, holdings, orders, market data or
personal profile labels are accepted. Thresholds are illustrative software
fixtures, not financial advice or a validated allocation methodology.
"""
from dataclasses import dataclass, asdict
from decimal import Decimal as D
from pathlib import Path
from collections import defaultdict
import json,re,sqlite3

from .contracts import Horizon,canonical,digest,dec
from .journal import Journal
from .ledger import rows,append

MODE="FICTIONAL_TRADER_RISK"
NOTICE="Fictional risk contract only; no real allocation, signals or orders."
LEVELS={1:"low",2:"moderate",3:"high",4:"very_high"}
OPTIONS=("default","low","moderate","high","very_high","custom","personal")
QUESTIONS=("investment_horizon","liquidity_capacity","loss_tolerance","financial_capacity",
    "income_stability","defensive_allocations","objective","constraints")
CAPACITY=("investment_horizon","liquidity_capacity","financial_capacity","income_stability",
    "defensive_allocations","constraints")
APPETITE=("loss_tolerance","objective")
ID=re.compile(r"FIXTURE_[A-Z0-9_]{1,40}")
HEX=re.compile(r"[a-f0-9]{64}")


def ident(value):
    if not isinstance(value,str) or not ID.fullmatch(value):
        raise ValueError("fictional identifier only")


def hash_ok(value):
    return isinstance(value,str) and HEX.fullmatch(value) is not None


def amount(value, *, positive=False):
    dec(value,positive=positive,nonnegative=not positive)
    if value>D("1000000000000") or value.as_tuple().exponent < -8:
        raise ValueError("bounded fictional monetary units required")


def exact(value,fields):
    if not isinstance(value,dict) or set(value)!=set(fields):
        raise ValueError("exact fixture schema required")


def suitability(answers):
    exact(answers,QUESTIONS)
    if any(type(v) is not int or not 0<=v<=4 for v in answers.values()):
        raise ValueError("each fictional response must be an integer 0–4")
    appetite=min(answers[k] for k in APPETITE)
    capacity=min(answers[k] for k in CAPACITY)
    ceiling=min(appetite,capacity)
    return {"appetite":appetite,"capacity":capacity,"ceiling":ceiling,
        "recommended":LEVELS.get(ceiling,"no_equity_capacity"),
        "limiting_factors":[k for k in QUESTIONS if answers[k]==ceiling]}


@dataclass(frozen=True,slots=True)
class Limits:
    stock_cap:D
    sector_cap:D
    group_cap:D
    strategy_cap:D
    horizon_cap:D
    risk_trade:D
    open_risk:D
    cash_floor:D
    adv_fraction:D
    drawdown_warn:D
    drawdown_reduce:D
    drawdown_pause:D
    max_positions:int

    def __post_init__(self):
        for k,v in asdict(self).items():
            if k=="max_positions":continue
            dec(v,positive=True)
            if v>1:raise ValueError("fraction above one")
        if (not self.stock_cap<=min(self.sector_cap,self.group_cap,self.strategy_cap,self.horizon_cap)
            or not self.risk_trade<=self.open_risk
            or not self.drawdown_warn<self.drawdown_reduce<self.drawdown_pause
            or not self.adv_fraction<=D(".05")
            or self.cash_floor>=1 or self.stock_cap>1-self.cash_floor
            or type(self.max_positions) is not int or not 1<=self.max_positions<=100):
            raise ValueError("inconsistent fictional risk constraints")

    @classmethod
    def parse(cls,value):
        exact(value,cls.__dataclass_fields__)
        numeric={k:v for k,v in value.items() if k!="max_positions"}
        if any(not isinstance(v,str) or len(v)>24 or not re.fullmatch(r"\d+(?:\.\d{1,8})?",v) for v in numeric.values()):
            raise ValueError("bounded decimal strings required")
        return cls(**{k:D(v) for k,v in numeric.items()},max_positions=value["max_positions"])


def presets():
    # Generic illustrative constraints, not a real user's private values.
    def p(*args):
        return Limits(*(D(x) for x in args[:-1]),args[-1])
    return {
        "low":p(".04",".12",".15",".20",".35",".003",".015",".40",".002",".04",".06",".09",12),
        "moderate":p(".06",".17",".20",".25",".45",".005",".025",".30",".003",".06",".09",".13",16),
        "high":p(".08",".22",".25",".30",".55",".008",".04",".20",".004",".08",".12",".17",20),
        "very_high":p(".12",".28",".33",".40",".65",".012",".06",".12",".006",".12",".17",".23",24)}


def tighter(candidate,ceiling):
    for k in Limits.__dataclass_fields__:
        a=getattr(candidate,k);b=getattr(ceiling,k)
        if (k=="cash_floor" and a<b) or (k!="cash_floor" and a>b):
            return False
    return True


def choose(answers,option,custom=None,personal_label=None):
    if option not in OPTIONS:raise ValueError("unknown risk option")
    assessment=suitability(answers)
    if option=="default":
        raise PermissionError("Default requires a genuinely validated Lab recommendation; none available")
    if assessment["ceiling"]==0:
        raise PermissionError("no suitable equity risk capacity in fixture")
    maximum=presets()[assessment["recommended"]]
    if option in ("custom","personal"):
        if not isinstance(custom,Limits):raise ValueError("explicit custom limits required")
        if not tighter(custom,maximum):raise PermissionError("custom limits exceed suitability ceiling")
        if option=="personal":
            ident(personal_label)
        elif personal_label is not None:raise ValueError("personal label not allowed for Custom")
        selected=custom
    else:
        if custom is not None or personal_label is not None:raise ValueError("preset cannot override constraints")
        selected=presets()[option]
        if not tighter(selected,maximum):raise PermissionError("requested risk exceeds suitability ceiling")
    return assessment,selected


def proposal(answers,option,version=1,parent=None,custom=None,personal_label=None):
    if (type(version) is not int or not 1<=version<=1000
        or (version==1)!=(parent is None) or (parent is not None and not hash_ok(parent))):
        raise ValueError("exact profile version lineage required")
    assessment,limits=choose(answers,option,custom,personal_label)
    p={"schema":1,"mode":MODE,"actual_data":False,"live_approved":False,
        "version":version,"parent":parent,"answers":dict(answers),"assessment":assessment,
        "option":option,"personal_label":personal_label,"limits":json.loads(canonical(limits))}
    p["profile_sha256"]=digest(p)
    return p


def validate_proposal(p):
    exact(p,{"schema","mode","actual_data","live_approved","version","parent","answers","assessment",
        "option","personal_label","limits","profile_sha256"})
    if type(p["schema"]) is not int or p["schema"]!=1 or p["mode"]!=MODE or p["actual_data"] is not False or p["live_approved"] is not False:
        raise PermissionError("fictional profile contract only")
    limits=Limits.parse(p["limits"])
    expected=proposal(p["answers"],p["option"],p["version"],p["parent"],
        limits if p["option"] in ("custom","personal") else None,p["personal_label"])
    if canonical(p)!=canonical(expected):raise ValueError("profile digest or suitability mismatch")
    return p


class ProfileRegistry:
    """Local fictional selections; separate from Lab catalog and actual records."""
    def __init__(self,root):
        self.path=Path(root)/"fictional-trader-profile.sqlite3"

    def _load(self,j):
        old=rows(j);proposals={};latest=None;active=None;reviews={}
        for _,kind,e,_ in old:
            if kind=="fixture_risk_proposal":
                p=validate_proposal(e);key=p["profile_sha256"]
                if key in proposals or (latest is None and p["version"]!=1) or (
                    latest is not None and (p["version"]!=proposals[latest]["version"]+1 or p["parent"]!=latest)):
                    raise ValueError("invalid profile chain")
                proposals[key]=p;latest=key
            elif kind=="fixture_selection_rehearsed":
                exact(e,{"reference","profile_sha256","version","status","live_approved"})
                ident(e["reference"])
                key=e["profile_sha256"]
                if (key!=latest or key not in proposals or type(e["version"]) is not int
                    or e["version"]!=proposals[key]["version"] or e["reference"] in reviews
                    or e["status"]!="FIXTURE_SELECTED_NOT_LIVE" or e["live_approved"] is not False):
                    raise ValueError("invalid fictional selection event")
                active=key;reviews[e["reference"]]=e
            else:raise ValueError("foreign profile journal")
        return old,proposals,latest,active,reviews

    def _write(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        return Journal(self.path)

    def submit(self,p):
        p=validate_proposal(json.loads(canonical(p)));key=p["profile_sha256"]
        j=self._write()
        try:
            old,proposals,latest,_,_=self._load(j)
            if key in proposals:return key
            if latest is None:
                if p["version"]!=1:raise ValueError("initial profile required")
            elif p["version"]!=proposals[latest]["version"]+1 or p["parent"]!=latest:
                raise ValueError("immutable predecessor required")
            append(j,"fixture_risk_proposal",p,old)
            return key
        finally:j.close()

    def select_fixture(self,key,version,reference):
        if not hash_ok(key) or type(version) is not int:raise ValueError("exact profile reference required")
        ident(reference)
        if not self.path.is_file():raise ValueError("no profile proposal")
        j=self._write()
        try:
            old,proposals,latest,_,reviews=self._load(j)
            e={"reference":reference,"profile_sha256":key,"version":version,
                "status":"FIXTURE_SELECTED_NOT_LIVE","live_approved":False}
            if reference in reviews:
                if reviews[reference]!=e:raise ValueError("reference reused")
                return e
            if key!=latest or key not in proposals or proposals[key]["version"]!=version:
                raise ValueError("only latest exact profile version eligible for fictional selection")
            append(j,"fixture_selection_rehearsed",e,old)
            return e
        finally:j.close()

    def status(self):
        result={"mode":MODE,"notice":NOTICE,"actual_data":False,"live_approved":False,
            "options":list(OPTIONS),"default_available":False,"latest":None,"fixture_selected":None,
            "proposal_count":0,"selection_count":0}
        if not self.path.is_file():return result
        j=Journal.__new__(Journal);j.db=sqlite3.connect(self.path.resolve().as_uri()+"?mode=ro",uri=True)
        try:
            j.db.execute("BEGIN")
            _,proposals,latest,active,reviews=self._load(j)
        finally:j.close()
        # Return only the local fictional constraints and version state. No
        # actual input or portfolio fields are exposed to any cloud service.
        result.update(latest=proposals.get(latest),fixture_selected=proposals.get(active),
            proposal_count=len(proposals),selection_count=len(reviews))
        return result


@dataclass(frozen=True,slots=True)
class Lot:
    lot_id:str
    symbol:str
    sector:str
    group:str
    strategy:str
    strategy_version:int
    horizon:Horizon
    marked_value:D
    open_risk:D
    median_daily_value:D
    designated:bool=True

    def __post_init__(self):
        for k in ("lot_id","symbol","sector","group","strategy"):ident(getattr(self,k))
        if (type(self.strategy_version) is not int or not 1<=self.strategy_version<=1000
            or not isinstance(self.horizon,Horizon) or type(self.designated) is not bool):
            raise ValueError("invalid fictitious attribution")
        amount(self.marked_value,positive=True);amount(self.open_risk)
        amount(self.median_daily_value,positive=True)
        if self.open_risk>self.marked_value:raise ValueError("cash equity risk exceeds lot value")


@dataclass(frozen=True,slots=True)
class Pool:
    cash:D
    peak_nav:D
    lots:tuple[Lot,...]

    def __post_init__(self):
        amount(self.cash);amount(self.peak_nav,positive=True)
        if not isinstance(self.lots,tuple) or len(self.lots)>10000 or any(type(l) is not Lot for l in self.lots):
            raise ValueError("typed fixture lots required")
        if len({l.lot_id for l in self.lots})!=len(self.lots):raise ValueError("duplicate lot identity")
        if self.nav<=0 or self.peak_nav<self.nav:raise ValueError("invalid designated NAV/peak")
        seen={}
        for l in self.lots:
            if not l.designated:continue
            identity=(l.sector,l.group,l.median_daily_value)
            if l.symbol in seen and seen[l.symbol]!=identity:raise ValueError("inconsistent stock classification")
            seen[l.symbol]=identity

    @property
    def nav(self):
        return self.cash+sum((l.marked_value for l in self.lots if l.designated),D(0))


def exposure(pool,limits):
    if type(pool) is not Pool or type(limits) is not Limits:raise ValueError("fixture pool/limits required")
    nav=pool.nav;groups={k:defaultdict(lambda:D(0)) for k in ("stock","sector","group","strategy","horizon","version")}
    adv={};risk=D(0);unrelated=D(0)
    for l in pool.lots:
        if not l.designated:
            unrelated+=l.marked_value;continue
        for k,v in (("stock",l.symbol),("sector",l.sector),("group",l.group),("strategy",l.strategy),
                    ("horizon",l.horizon.value),("version",f"{l.strategy}:v{l.strategy_version}")):
            groups[k][v]+=l.marked_value
        adv[l.symbol]=l.median_daily_value
        risk+=l.open_risk
    breaches=[]
    for k,cap in (("stock",limits.stock_cap),("sector",limits.sector_cap),("group",limits.group_cap),
                  ("strategy",limits.strategy_cap),("horizon",limits.horizon_cap)):
        for item,value in sorted(groups[k].items()):
            if value>nav*cap:
                breaches.append({"kind":k,"key":item,"excess":value-nav*cap})
    for symbol,value in sorted(groups["stock"].items()):
        if value>adv[symbol]*limits.adv_fraction:
            breaches.append({"kind":"liquidity","key":symbol,"excess":value-adv[symbol]*limits.adv_fraction})
    if len(groups["stock"])>limits.max_positions:
        breaches.append({"kind":"position_count","key":"unique_stocks","excess":len(groups["stock"])-limits.max_positions})
    cash_gap=max(D(0),nav*limits.cash_floor-pool.cash)
    if cash_gap:breaches.append({"kind":"cash_floor","key":"cash","excess":cash_gap})
    if risk>nav*limits.open_risk:breaches.append({"kind":"open_risk","key":"aggregate","excess":risk-nav*limits.open_risk})
    drawdown=(pool.peak_nav-nav)/pool.peak_nav
    band=("pause" if drawdown>=limits.drawdown_pause else "reduce" if drawdown>=limits.drawdown_reduce
          else "warning" if drawdown>=limits.drawdown_warn else "normal")
    # Any breach prevents new increases in this fixture policy; exits are not
    # generated automatically, and overlap means excesses cannot be summed.
    return {"mode":MODE,"actual_data":False,"live_approved":False,"designated_nav":nav,
        "cash":pool.cash,"unrelated_value":unrelated,"unique_stocks":len(groups["stock"]),
        "exposures":{k:dict(sorted(v.items())) for k,v in groups.items()},
        "open_risk":risk,"drawdown":drawdown,"drawdown_band":band,
        "cash_gap":cash_gap,"breaches":breaches,"fixture_increase_blocked":bool(breaches) or band in ("reduce","pause"),
        "real_risk_increase_allowed":False,"protective_exit_policy":"retain_existing_reviewed_rules",
        "forced_liquidation":False,"excesses_are_not_additive":True}


def profile_impact(pool,old,new):
    old=validate_proposal(old);new=validate_proposal(new)
    if new["parent"]!=old["profile_sha256"] or new["version"]!=old["version"]+1:
        raise ValueError("profile impact requires explicit successor")
    before=exposure(pool,Limits.parse(old["limits"]));after=exposure(pool,Limits.parse(new["limits"]))
    return {"mode":MODE,"from":old["profile_sha256"],"to":new["profile_sha256"],
        "before":before,"after":after,"requires_explicit_fixture_selection":True,
        "review_required":bool(after["breaches"]) or after["drawdown_band"]!="normal",
        "forced_liquidation":False,"orders":[]}


def fixture_answers(level=4):
    return {k:level for k in QUESTIONS}


def fixture_pool():
    return Pool(D(600),D(1000),(
        Lot("FIXTURE_LOT_A","FIXTURE_X","FIXTURE_SECTOR","FIXTURE_GROUP","FIXTURE_STRATEGY_A",1,Horizon.SWING,D(55),D(4),D(20000)),
        Lot("FIXTURE_LOT_B","FIXTURE_X","FIXTURE_SECTOR","FIXTURE_GROUP","FIXTURE_STRATEGY_B",1,Horizon.INTRADAY,D(55),D(4),D(20000)),
        Lot("FIXTURE_LOT_C","FIXTURE_Y","FIXTURE_SECTOR","FIXTURE_GROUP","FIXTURE_STRATEGY_A",2,Horizon.SWING,D(140),D(7),D(50000)),
        Lot("FIXTURE_LOT_D","FIXTURE_Z","FIXTURE_OTHER","FIXTURE_OTHER_GROUP","FIXTURE_STRATEGY_C",1,Horizon.LONG,D(150),D(5),D(50000)),
        Lot("FIXTURE_OUTSIDE","FIXTURE_OTHER_ASSET","FIXTURE_OTHER","FIXTURE_OTHER_GROUP","FIXTURE_UNRELATED",1,Horizon.LONG,D(900),D(20),D(50000),False)))


def run_fixture(root):
    registry=ProfileRegistry(root)
    a=proposal(fixture_answers(),"very_high")
    key=registry.submit(a)
    registry.select_fixture(key,1,"FIXTURE_FIRST_SELECTION")
    b=proposal(fixture_answers(2),"moderate",2,key)
    registry.submit(b)
    # Rehearse impact before selection; current fixture remains the first version.
    return {"status":registry.status(),"impact":profile_impact(fixture_pool(),a,b)}
