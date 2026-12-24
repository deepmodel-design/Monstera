"""Bitemporal security master, exchange calendar and conservative eligibility.

No live source is fetched. Inputs must have verified identity/rights and an explicit
complete coverage snapshot. Historical delistings remain queryable.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal as D
from datetime import timezone
from calendar import monthrange
import re
from .contracts import Evidence, Instrument, aware, dec, digest
from .access import Rights, Use

IST=timezone(timedelta(hours=5,minutes=30))

@dataclass(frozen=True,slots=True)
class SecurityRecord:
    isin: str
    exchange: str
    symbol: str
    sector: str
    series: str
    token: int | None
    effective_at: datetime
    evidence: Evidence
    listed: bool
    mainboard: bool
    verified: bool
    def __post_init__(self):
        aware(self.effective_at)
        if not re.fullmatch(r"IN[A-Z0-9]{10}",self.isin) or self.exchange not in {"NSE","BSE"} or not self.symbol or not self.sector or not self.series:
            raise ValueError("bad security identity")
        if self.token is not None and (type(self.token) is not int or self.token<=0): raise ValueError("invalid token")
        if self.listed and self.token is None: raise ValueError("listed token missing")
    @property
    def key(self):return self.exchange,self.isin

@dataclass(frozen=True,slots=True)
class RestrictionSnapshot:
    exchange: str
    session: date
    effective_at: datetime
    evidence: Evidence
    complete: bool
    # Complete allow/exclusion universe is verified separately from individual records.
    restricted: tuple[tuple[str,frozenset[str]],...]
    def __post_init__(self):
        aware(self.effective_at)
        if self.exchange not in {"NSE","BSE"} or self.effective_at.astimezone(IST).date()!=self.session: raise ValueError("restriction scope mismatch")
        keys=[k for k,_ in self.restricted]
        if len(keys)!=len(set(keys)) or not isinstance(self.restricted,tuple):raise ValueError("duplicate or mutable entries")
        if any(not isinstance(v,frozenset) or not v or not re.fullmatch(r"IN[A-Z0-9]{10}",k) for k,v in self.restricted):raise ValueError("invalid restriction entries")

@dataclass(frozen=True,slots=True)
class MasterSnapshot:
    exchange: str
    session: date
    effective_at: datetime
    evidence: Evidence
    complete: bool
    expected_isins: frozenset[str]
    def __post_init__(self):
        aware(self.effective_at)
        if self.exchange not in {"NSE","BSE"} or self.effective_at.astimezone(IST).date()!=self.session or not isinstance(self.expected_isins,frozenset):raise ValueError("invalid scope")
        if any(not re.fullmatch(r"IN[A-Z0-9]{10}",k) for k in self.expected_isins):raise ValueError("invalid ISIN coverage")

@dataclass(frozen=True,slots=True)
class Session:
    exchange:str
    date:date
    opens:datetime|None
    closes:datetime|None
    evidence:Evidence
    def __post_init__(self):
        if self.exchange not in {"NSE","BSE"}:raise ValueError("exchange")
        if (self.opens is None)!=(self.closes is None):raise ValueError("incomplete session")
        if self.opens is not None:
            aware(self.opens);aware(self.closes)
            if not self.opens<self.closes or any(t.astimezone(IST).date()!=self.date for t in (self.opens,self.closes)):raise ValueError("invalid session time")
    @property
    def is_open_day(self):return self.opens is not None
    def during(self,ts):
        aware(ts)
        return self.is_open_day and self.opens<=ts<self.closes

class Calendar:
    def __init__(self,sessions:tuple[Session,...]):self.sessions=sessions
    def resolve(self,exchange,day,cutoff):
        aware(cutoff)
        rows=[r for r in self.sessions if r.exchange==exchange and r.date==day and r.evidence.usable_at(cutoff)]
        return latest(rows,lambda x:x.evidence.available_at)
    def prior_completed(self,exchange,cutoff,n):
        sessions=[]
        day=cutoff.astimezone(IST).date()
        earliest=min((r.date for r in self.sessions if r.exchange==exchange),default=day)
        while day>=earliest and len(sessions)<n:
            s=self.resolve(exchange,day,cutoff)
            if s is None: break  # Missing date is not a verified holiday.
            if s.is_open_day and s.closes<=cutoff:sessions.append(s.date)
            day-=timedelta(days=1)
        return tuple(reversed(sessions))

def latest(rows,key):
    if not rows:return None
    ordered=sorted(rows,key=key,reverse=True)
    if len(ordered)>1 and key(ordered[0])==key(ordered[1]) and ordered[0]!=ordered[1]:
        raise ValueError("ambiguous conflicting records")
    return ordered[0]

def known(e,cutoff,rights):
    r=rights.get(e.rights_id)
    return e.synthetic and e.usable_at(cutoff) and r is not None and r.id==e.rights_id and r.provider=="synthetic" and r.allows(Use.RESEARCH)

class Universe:
    def __init__(self, records:tuple[SecurityRecord,...], masters:tuple[MasterSnapshot,...],
                 restrictions:tuple[RestrictionSnapshot,...], calendar:Calendar, rights:dict[str,Rights]):
        self.records=tuple(records);self.masters=tuple(masters);self.restrictions=tuple(restrictions)
        self.calendar=calendar;self.rights=dict(rights)
    def historical(self,exchange,isin,at):
        aware(at)
        return latest([r for r in self.records if r.key==(exchange,isin) and r.effective_at<=at and known(r.evidence,at,self.rights)],
                      lambda r:(r.effective_at,r.evidence.available_at))
    def lookup_token(self,exchange,token,at):
        if type(token) is not int or token<=0:raise LookupError("invalid token")
        # Never resolve a token against today's master for an older date.
        rows=[self.historical(exchange,k,at) for k in {r.isin for r in self.records if r.exchange==exchange}]
        hits=[r for r in rows if r and r.listed and r.token==token and r.verified]
        if len(hits)!=1:raise LookupError("missing or ambiguous live token at cutoff")
        return hits[0]
    def snapshot(self,exchange,at):
        day=at.astimezone(IST).date()
        cal=self.calendar.resolve(exchange,day,at)
        if not cal or not cal.is_open_day or not known(cal.evidence,at,self.rights):raise ValueError("unknown/closed market session")
        def sel(items):
            return latest([x for x in items if x.exchange==exchange and x.session==day and x.effective_at<=at and known(x.evidence,at,self.rights)],
                          lambda x:(x.effective_at,x.evidence.available_at))
        m,rs=sel(self.masters),sel(self.restrictions)
        if not m or not rs or not m.complete or not rs.complete:raise ValueError("security master / surveillance coverage incomplete")
        known_listed={r.isin for key in {r.isin for r in self.records if r.exchange==exchange}
                      if (r:=self.historical(exchange,key,at)) and r.listed}
        if m.expected_isins!=known_listed:raise ValueError("master membership mismatch")
        records=[self.historical(exchange,isin,at) for isin in sorted(m.expected_isins)]
        if any(r is None or not r.verified for r in records):raise ValueError("unverified identity")
        if len({r.token for r in records})!=len(records) or len({r.symbol for r in records})!=len(records):raise ValueError("duplicate active token or symbol")
        restrictions=dict(rs.restricted)
        return tuple((r,restrictions.get(r.isin,frozenset()),max(m.effective_at,rs.effective_at)) for r in records)

@dataclass(frozen=True,slots=True)
class DailyLiquidity:
    isin:str
    exchange:str
    session:date
    turnover:D
    trades:int
    evidence:Evidence
    def __post_init__(self):
        dec(self.turnover,nonnegative=True)
        if type(self.trades) is not int or self.trades<0:raise ValueError("invalid trades")

@dataclass(frozen=True,slots=True)
class LiquidityPolicy:
    months:int=6
    min_median_turnover:D=D("50000000")
    max_adv_fraction:D=D(".01")
    def __post_init__(self):
        dec(self.min_median_turnover,positive=True);dec(self.max_adv_fraction,positive=True)
        if type(self.months)!=int or self.months<1 or self.max_adv_fraction>1:raise ValueError("invalid liquidity policy")
    @classmethod
    def from_config(cls,cfg):return cls(cfg.liquidity_months,cfg.liquidity_median_value,cfg.liquidity_adv_fraction)

def months_ago(day,months):
    month_index=day.year*12+day.month-1-months
    y,m=divmod(month_index,12);m+=1
    return date(y,m,min(day.day,monthrange(y,m)[1]))

def completed_window(universe,exchange,at,months):
    end=at.astimezone(IST).date(); start=months_ago(end,months)
    days=[]; cursor=start
    while cursor<=end:
        s=universe.calendar.resolve(exchange,cursor,at)
        if s is None or not known(s.evidence,at,universe.rights):
            raise ValueError("incomplete or unverified six-month calendar: "+str(cursor))
        if s.is_open_day and s.closes<=at: days.append(s)
        cursor+=timedelta(days=1)
    if not days:raise ValueError("no completed sessions")
    return start,tuple(days)

@dataclass(frozen=True,slots=True)
class EligibleRow:
    instrument:Instrument
    token:int
    median_turnover:D|None
    issues:tuple[str,...]
    mean_turnover:D|None=None
    completed_sessions:int=0
    expected_sessions:int=0
    window_start:date|None=None
    window_end:date|None=None
    computed_at:datetime|None=None
    months:int=6
    provenance:str|None=None
    def liquidity(self):
        from .decision import Liquidity
        if self.issues or self.median_turnover is None or self.mean_turnover is None or self.computed_at is None or not self.provenance or self.completed_sessions!=self.expected_sessions:
            raise ValueError("ineligible or missing verified liquidity")
        return Liquidity(self.instrument.isin,self.computed_at,self.median_turnover,self.mean_turnover,self.months,True)

def median(values):
    a=sorted(values);n=len(a)
    return D(a[n//2]) if n%2 else (D(a[n//2-1])+D(a[n//2]))/2

def screen(universe:Universe,exchanges:tuple[str,...],at:datetime,bars:tuple[DailyLiquidity,...],policy=LiquidityPolicy()):
    """All completed sessions from six calendar months; no filling missing dates with zero."""
    aware(at); rows=[]; failures={}
    if not exchanges or len(set(exchanges))!=len(exchanges) or any(x not in ("NSE","BSE") for x in exchanges):raise ValueError("invalid venue list")
    indexed={}
    for b in bars:indexed.setdefault((b.exchange,b.isin,b.session),[]).append(b)
    for exchange in exchanges:
        try:
            snapshot=universe.snapshot(exchange,at)
            start,sessions=completed_window(universe,exchange,at,policy.months)
        except ValueError as exc:failures[exchange]=str(exc);continue
        for r,restrictions,status_at in snapshot:
            issues=[];turnover=None;mean=None;provenance=None
            if not r.mainboard:issues.append("SME/non-mainboard")
            if r.exchange=="NSE" and r.series!="EQ":issues.append("non-EQ")
            if r.exchange=="BSE" and r.series not in {"A","B"}:issues.append("non-approved BSE group")
            if restrictions:issues.extend(sorted(restrictions))
            eligible_bars=[]
            for session in sessions:
                try:
                    v=latest([b for b in indexed.get((exchange,r.isin,session.date),[]) if known(b.evidence,at,universe.rights)],lambda x:x.evidence.available_at)
                except ValueError:
                    issues.append("conflicting liquidity revision");continue
                hist=universe.historical(exchange,r.isin,session.closes)
                if v and hist and hist.listed and hist.verified and v.evidence.available_at>=session.closes and v.evidence.observed_at>=session.closes and v.evidence.observed_at.astimezone(IST).date()==session.date:
                    eligible_bars.append(v)
            liquid=False
            if len(eligible_bars)!=len(sessions):issues.append("missing completed-session liquidity")
            else:
                turnover=median([x.turnover for x in eligible_bars]);mean=sum((x.turnover for x in eligible_bars),D(0))/len(sessions)
                liquid=turnover>=policy.min_median_turnover and mean>0
                if not liquid:issues.append("low liquidity")
                provenance=digest((tuple(eligible_bars),tuple(sessions),policy,at))
            inst=Instrument(r.isin,r.symbol,exchange,r.sector,r.series,status_at,r.mainboard,r.listed,liquid,restrictions,True)
            rows.append(EligibleRow(inst,r.token,turnover,tuple(dict.fromkeys(issues)),mean,len(eligible_bars),len(sessions),start,sessions[-1].date,at,policy.months,provenance))
    # Restrictions and non-mainboard/trade-to-trade status disqualify both venues.
    blocked={r.instrument.isin for r in rows if r.instrument.restrictions or not r.instrument.mainboard or
             (r.instrument.exchange=="NSE" and r.instrument.series!="EQ") or (r.instrument.exchange=="BSE" and r.instrument.series not in {"A","B"})}
    choices={}
    for r in sorted(rows,key=lambda x:(-(x.median_turnover or D(0)),x.instrument.exchange,x.instrument.isin)):
        if not failures and not r.issues and r.instrument.isin not in blocked:choices.setdefault(r.instrument.isin,r)
    return {"rows":tuple(rows),"eligible":tuple(choices[k] for k in sorted(choices)),
            "failed_exchanges":failures,"coverage_complete":not failures,"blocked_cross_venue":tuple(sorted(blocked))}
