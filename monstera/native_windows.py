"""Native-shaped fictional OHLCV -> exact completed feature windows.

Explicit fixture identity, calendar, receipt clock and coverage; never a live
Kite parser invocation or a claim of certified real exchange history.
"""
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from decimal import Decimal as D
from functools import lru_cache
from .contracts import Evidence, digest, aware
from .universe import IST, Calendar, Session, Universe, known
from .universe_demo import fixture_universe
from .feed import parse_candles
from .candle_quality import Coverage, aggregate_completed_prefix, aggregate_calendar_period
from .forecast_research import Window, ev

START=date(2025,1,1)
RIGHTS="fixture"
INTERVALS=("1m","5m","15m","60m","day","week","month")
NATIVE_SCHEMA="fixture-native-current-v2"
NATIVE_VARIANTS=("native-complete","native-gap","native-calendar-gap")

@dataclass(frozen=True,slots=True)
class Batch:
    isin:str
    exchange:str
    token:int
    cutoff:datetime
    records:tuple
    sessions:tuple
    recent_dates:tuple
    minute_rows:tuple
    daily_rows:tuple
    received:datetime
    minute_coverage:Coverage
    daily_coverage:Coverage

    @property
    def fingerprint(self):return digest((NATIVE_SCHEMA,self))

@dataclass(frozen=True,slots=True)
class Result:
    windows:tuple
    proofs:tuple
    issues:tuple
    source_digest:str

def _raw(rows):
    return {"status":"success","data":{"candles":rows}}

def _session_time(day,t):
    return datetime.combine(day,t,IST)

def _evidence(tag,observed,available,content):
    return Evidence("Fictional native source "+tag,"fixture:native/"+tag,observed,available,available,digest(content),RIGHTS,True)

def _days(start,end):
    while start<=end:
        yield start;start+=timedelta(days=1)

def _ohlcv(day,i,j):
    # Same explicit linear within-session source for minute and daily bars.
    # Vary by session to avoid degenerate synthetic windows.
    n=(day-START).days
    base=D(100)+D(n)/D(50)+D(n%11)/D(10)
    slope=D(1 if n%3 else -1)/D(1000)
    o=base+slope*i;c=base+slope*j
    return (str(o),str(max(o,c)+D(".01")),str(min(o,c)-D(".01")),str(c),(j-i)*(100+n%13))

@lru_cache(maxsize=12)
def fixture_batch(isin,exchange,symbol,cutoff,variant="native-complete"):
    if variant not in NATIVE_VARIANTS:raise ValueError("unknown native fixture variant")
    aware(cutoff)
    source,at,_=fixture_universe()
    if cutoff!=at:raise ValueError("fixture source cutoff mismatch")
    current=source.historical(exchange,isin,cutoff)
    if current is None or not current.listed or not current.verified or current.symbol!=symbol:
        raise ValueError("unverified selected fixture identity")
    selected=tuple(r for r in source.records if r.isin==isin and r.exchange==exchange)
    initial=min(selected,key=lambda x:x.effective_at)
    start=_session_time(START,time.min)
    records=(replace(initial,effective_at=start,evidence=_evidence("historical-master",start,start,(isin,exchange,initial.symbol,initial.token,start))),
             *selected)
    # Extend only this separate native fixture calendar, retaining existing
    # recent session rows and the historical symbol rename and token identity.
    existing={s.date:s for s in source.calendar.sessions if s.exchange==exchange}
    sessions=[]
    day_end=cutoff.astimezone(IST).date()
    for d in _days(START,day_end):
        if d in existing:sessions.append(existing[d]);continue
        # weekends are explicit closed-session rows, not missing dates
        o,c=(_session_time(d,time(9,15)),_session_time(d,time(15,30))) if d.weekday()<5 else (None,None)
        sessions.append(Session(exchange,d,o,c,_evidence("calendar",start,start,(exchange,d,o,c))))
    full=tuple(s for s in sessions if s.is_open_day and s.closes<=cutoff)
    current_session=next(s for s in sessions if s.date==day_end)
    recent=(*full[-4:],current_session)
    minutes=[]
    for session in recent:
        stop=min(cutoff,session.closes)
        n=int((stop-session.opens).total_seconds()//60)
        rows=tuple(((session.opens+timedelta(minutes=i)).isoformat(),*_ohlcv(session.date,i,i+1)) for i in range(n))
        if variant=="native-gap" and session.date==day_end:rows=rows[:-1]
        minutes.append((session.date,rows))
    daily=tuple((_session_time(s.date,time.min).isoformat(),*_ohlcv(s.date,0,375)) for s in full)
    if variant=="native-calendar-gap":
        # A missing historical calendar day is not interpreted as a holiday.
        missing=date(2025,3,4)
        sessions=[s for s in sessions if s.date!=missing]
    return Batch(isin,exchange,current.token,cutoff,records,tuple(sessions),
                 tuple(s.date for s in recent),tuple(minutes),daily,cutoff,
                 Coverage(True,True,False,True),Coverage(True,True,False,True))

def _identity(b,u):
    r=u.lookup_token(b.exchange,b.token,b.cutoff)
    if r.isin!=b.isin or not r.verified or not r.listed:raise ValueError("foreign native identity")
    if b.received!=b.cutoff:raise ValueError("date of receipt must equal fixture cutoff")
    if any(s.exchange!=b.exchange for s in b.sessions):raise ValueError("foreign calendar venue")
    if len({s.date for s in b.sessions})!=len(b.sessions):raise ValueError("duplicate calendar date")

def _calendar_session(u,b,d):
    s=u.calendar.resolve(b.exchange,d,b.cutoff)
    if not s or not known(s.evidence,b.cutoff,u.rights) or s.evidence.retrieved_at>b.cutoff:
        raise ValueError("missing or unverified calendar date")
    if s.is_open_day and (s.opens!=_session_time(d,time(9,15)) or s.closes!=_session_time(d,time(15,30))):
        raise ValueError("fixture session bounds mismatch")
    return s

def _proof(b,interval,bars,source_hash):
    chosen=bars[-21:]
    if len(chosen)!=21 or any(c.evidence.retrieved_at>b.cutoff or c.evidence.available_at>b.cutoff for c in chosen):
        raise ValueError("insufficient completed feature window")
    if len({(x.isin,x.exchange,x.evidence.rights_id) for x in chosen})!=1 or (chosen[0].isin,chosen[0].exchange)!=(b.isin,b.exchange):
        raise ValueError("foreign feature identity")
    if any(a.at>=c.at for a,c in zip(chosen,chosen[1:])):raise ValueError("unordered feature bars")
    closes=tuple(c.close for c in chosen)
    window=Window(interval,b.cutoff,closes,ev(b.cutoff,"native-window",digest((interval,b.cutoff,closes))))
    proof={"interval":interval,"source_digest":source_hash,"bars_digest":digest(chosen),
           "window_digest":digest(window),"count":len(chosen),"available":len(bars),
           "first_at":chosen[0].at,"last_at":chosen[-1].at,"last_available":chosen[-1].evidence.available_at}
    return window,proof

def _combine_raw(b,u):
    day=b.cutoff.astimezone(IST).date()
    # Derive expected recent dates independently from the explicit calendar.
    expected=[];d=day-timedelta(days=1)
    while len(expected)<4:
        if d<START:raise ValueError("insufficient prior session calendar")
        s=_calendar_session(u,b,d)
        if s.is_open_day and s.closes<=b.cutoff:expected.append(d)
        d-=timedelta(days=1)
    dates=tuple(reversed(expected))+(day,)
    if dates!=b.recent_dates or tuple(d for d,_ in b.minute_rows)!=dates:
        raise ValueError("minute session coverage mismatch")
    chain={i:[] for i in (1,5,15,60)}
    exact_daily={};defects=[]
    for d,raw in b.minute_rows:
        try:
            s=_calendar_session(u,b,d)
            if not s.is_open_day:raise ValueError("minute data on closed session")
            parsed=parse_candles(_raw(raw),u,b.exchange,b.isin,b.token,b.cutoff,b.received,RIGHTS,1)
            groups={i:aggregate_completed_prefix(parsed,s.opens,s.closes,1,i,b.cutoff,b.minute_coverage) for i in chain}
            for i,bars in groups.items():chain[i].extend(bars)
            if s.closes<=b.cutoff:
                exact_daily[d]=(parsed[0].open,max(x.high for x in parsed),min(x.low for x in parsed),
                                parsed[-1].close,sum(x.volume for x in parsed))
        except (ValueError,LookupError,PermissionError,TypeError,ArithmeticError) as exc:
            defects.append((d,str(exc)))
    return chain,exact_daily,defects


def _combine_daily(b,u,exact_daily):
    sessions=tuple(_calendar_session(u,b,d) for d in _days(START,b.cutoff.astimezone(IST).date()))
    completed=tuple(s.date for s in sessions if s.is_open_day and s.closes<=b.cutoff)
    daily=parse_candles(_raw(b.daily_rows),u,b.exchange,b.isin,b.token,b.cutoff,b.received,RIGHTS)
    if type(b.daily_coverage) is not Coverage or not b.daily_coverage.exact_eligible():raise PermissionError("daily coverage not verified")
    if tuple(x.at for x in daily)!=tuple(_session_time(d,time.min) for d in completed):
        raise ValueError("daily session coverage mismatch")
    by_day={x.at.astimezone(IST).date():x for x in daily}
    for d,values in exact_daily.items():
        x=by_day[d]
        if (x.open,x.high,x.low,x.close,x.volume)!=values:raise ValueError("daily and minute OHLCV disagree")
    chains={"day":daily,"week":[],"month":[]}
    for interval in ("week","month"):
        begin=START
        if interval=="week":begin+=timedelta(days=(7-begin.weekday())%7)
        end_day=b.cutoff.astimezone(IST).date()
        while begin<end_day:
            if interval=="week":following=begin+timedelta(days=7)
            else:following=date(begin.year+(begin.month==12),begin.month%12+1,1)
            if _session_time(following,time.min)>b.cutoff:break
            stop=following-timedelta(days=1)
            expected=tuple(s.date for s in sessions if begin<=s.date<=stop and s.is_open_day)
            group=tuple(by_day[d] for d in expected)
            chains[interval].append(aggregate_calendar_period(group,expected,begin,stop,interval,b.cutoff,b.daily_coverage))
            begin=following
    return chains

def compose(b):
    """Return typed windows and scoped explicit evidence failure, never fill gaps."""
    if type(b) is not Batch:raise TypeError("typed fictional batch required")
    source,_,_=fixture_universe()
    u=Universe(b.records,(),(),Calendar(b.sessions),source.rights)
    proofs=[];windows=[];issues=[];exact_daily={}
    try:_identity(b,u)
    except (ValueError,LookupError,PermissionError) as exc:
        return Result((),(),tuple((i,str(exc)) for i in INTERVALS),b.fingerprint)
    try:
        chain,exact_daily,defects=_combine_raw(b,u)
        if defects:
            issues.extend((i,"; ".join(f"{d}: {why}" for d,why in defects)) for i in INTERVALS[:4])
        source_hash=digest((b.isin,b.exchange,b.token,b.cutoff,b.received,b.minute_coverage,b.records,b.sessions,b.minute_rows))
        if not defects:
            for i,bars in chain.items():
                w,p=_proof(b,str(i)+"m",tuple(bars),source_hash);windows.append(w);proofs.append(p)
    except (ValueError,LookupError,PermissionError) as exc:
        windows=[];proofs=[];exact_daily={}
        issues.extend((i,str(exc)) for i in INTERVALS[:4])
    try:
        chains=_combine_daily(b,u,exact_daily)
        source_hash=digest((b.isin,b.exchange,b.token,b.cutoff,b.received,b.daily_coverage,b.records,b.sessions,b.daily_rows))
        staged=[_proof(b,i,tuple(bars),source_hash) for i,bars in chains.items()]
        for w,p in staged:windows.append(w);proofs.append(p)
    except (ValueError,LookupError,PermissionError,KeyError,TypeError,ArithmeticError) as exc:
        if str(exc)=="daily and minute OHLCV disagree":
            # Conflicting overlapping reference cannot establish either source.
            return Result((),(),tuple((i,str(exc)) for i in INTERVALS),b.fingerprint)
        issues.extend((i,str(exc)) for i in INTERVALS[4:])
    return Result(tuple(windows),tuple(proofs),tuple(issues),b.fingerprint)
