"""Exact offline candle aggregation of complete source bars only.

This is not a WebSocket parser. Snapshot packets cannot certify full trade-level
coverage. Gaps/reconnections and incomplete source coverage block eligibility.
"""
from datetime import timedelta
from dataclasses import dataclass
from .contracts import aware, digest, Evidence
from .feed import Candle

@dataclass(frozen=True, slots=True)
class Coverage:
    complete_trade_coverage: bool
    gap_free: bool
    reconnect_pending: bool
    reference_verified: bool

    def exact_eligible(self):
        return (self.complete_trade_coverage is True and self.gap_free is True
            and self.reconnect_pending is False and self.reference_verified is True)


def aggregate_session(bars, session_open, session_close, source_minutes, target_minutes, cutoff, coverage):
    """Aggregate a full session, retaining its partial final bucket.

    All required source timestamps and completed/retrieved timestamps must be
    present and valid. Source and target intervals must be aligned multiples.
    Reject a gap rather than fill or silently discard it.
    """
    for t in (session_open,session_close,cutoff):aware(t)
    if type(coverage) is not Coverage or not coverage.exact_eligible():
        raise PermissionError("unverified candle completeness or reconnect")
    if (type(source_minutes) is not int or type(target_minutes) is not int
        or source_minutes not in (1,5,15,60) or target_minutes not in (1,5,15,60)
        or target_minutes % source_minutes or not timedelta(0)<session_close-session_open<=timedelta(days=1) or cutoff<session_close):
        raise ValueError("invalid interval or unfinished session")
    if not isinstance(bars,tuple) or not bars or any(type(b) is not Candle for b in bars):
        raise ValueError("immutable nonempty source candles required")
    step=timedelta(minutes=source_minutes); wider=timedelta(minutes=target_minutes)
    expected=[];at=session_open
    while at<session_close:
        expected.append(at);at+=step
    if tuple(b.at for b in bars)!=tuple(expected):
        raise ValueError("missing, duplicated or out-of-order source buckets")
    if len({(b.isin,b.exchange,b.evidence.rights_id) for b in bars})!=1:
        raise ValueError("mixed identity or rights")
    for b in bars:
        e=b.evidence
        if (e.synthetic is not True or e.observed_at!=b.at or not e.url.startswith("fixture:")
            or e.available_at < min(b.at+step,session_close) or e.retrieved_at>cutoff):
            raise PermissionError("unverified, real, unfinished or future source candle")
    result=[]; group=[]; begin=session_open
    def pack(group,begin):
        end=min(begin+wider,session_close)
        available=max(end,*(b.evidence.available_at for b in group))
        received=max(available,*(b.evidence.retrieved_at for b in group))
        e=Evidence("Fictional complete source aggregation","fixture:aggregated",begin,available,received,
            digest(tuple(b.evidence.content_sha256 for b in group)),group[0].evidence.rights_id,True)
        return Candle(group[0].isin,group[0].exchange,begin,group[0].open,max(b.high for b in group),
            min(b.low for b in group),group[-1].close,sum(b.volume for b in group),e)
    for b in bars:
        if b.at>=begin+wider:
            result.append(pack(group,begin)); group=[];begin+=wider
        group.append(b)
    result.append(pack(group,begin))
    return tuple(result)


def aggregate_completed_prefix(bars, session_open, session_close, source_minutes, target_minutes, cutoff, coverage):
    """Validate every completed source bucket through the cutoff, emit only
    completed target buckets. The final short bucket is eligible only at the
    real session close. Pure offline arithmetic; no source certification.
    """
    for t in (session_open,session_close,cutoff):aware(t)
    if type(coverage) is not Coverage or not coverage.exact_eligible():
        raise PermissionError("unverified candle completeness or reconnect")
    if (type(source_minutes) is not int or type(target_minutes) is not int
        or source_minutes not in (1,5,15,60) or target_minutes not in (1,5,15,60)
        or target_minutes%source_minutes or not timedelta(0)<session_close-session_open<=timedelta(days=1)):
        raise ValueError("invalid session or interval")
    if not isinstance(bars,tuple) or any(type(b) is not Candle for b in bars):
        raise ValueError("immutable source candles required")
    step=timedelta(minutes=source_minutes)
    end=session_open
    until=min(cutoff,session_close)
    # Count the complete original grid, including the true final short bucket.
    while end<session_close and min(end+step,session_close)<=until:
        end=min(end+step,session_close)
    if end==session_open:
        if bars:raise ValueError("source includes an unfinished or future bucket")
        return ()
    # Reuse the existing strict exact coverage, identity and evidence checks
    # on *all* completed source bars, including those in a still-open target.
    staged=aggregate_session(bars,session_open,end,source_minutes,target_minutes,cutoff,coverage)
    if end==session_close:return staged
    width=timedelta(minutes=target_minutes)
    # aggregate_session's last bucket may be partial for this shortened prefix.
    # Never expose it as a complete target before its true close.
    return tuple(b for b in staged if b.at+width<=end)


def aggregate_calendar_period(bars, expected_sessions, period_start, period_end, interval, cutoff, coverage):
    """Offline daily -> complete calendar week/month using an explicit session calendar.

    The supplied fixture session dates must be independently verified outside this
    arithmetic function. No inference that a missing day was a market holiday.
    """
    from datetime import date, datetime, time
    from .universe import IST
    for t in (period_start,period_end):
        if type(t) is not date:raise ValueError("calendar date required")
    aware(cutoff)
    if interval=="week":
        if period_start.weekday()!=0 or period_end!=period_start+timedelta(days=6):
            raise ValueError("complete Monday-Sunday period required")
    elif interval=="month":
        if period_start.day!=1 or (period_end+timedelta(days=1)).day!=1 or period_end.month!=period_start.month or period_end.year!=period_start.year:
            raise ValueError("complete calendar month required")
    else:raise ValueError("unsupported calendar interval")
    if cutoff<datetime.combine(period_end+timedelta(days=1),time.min,IST):
        raise ValueError("calendar period not closed")
    if type(coverage) is not Coverage or not coverage.exact_eligible():
        raise PermissionError("calendar/source coverage unverified")
    if (not isinstance(expected_sessions,tuple) or not expected_sessions or any(type(x) is not date or not period_start<=x<=period_end for x in expected_sessions)
        or tuple(sorted(set(expected_sessions)))!=expected_sessions):
        raise ValueError("explicit ordered unique sessions required")
    if not isinstance(bars,tuple) or not bars or any(type(b) is not Candle for b in bars):
        raise ValueError("immutable daily candle tuple required")
    if tuple(b.at.astimezone(IST).date() for b in bars)!=expected_sessions:
        raise ValueError("missing, extra, duplicate or out-of-order sessions")
    if len({(b.isin,b.exchange,b.evidence.rights_id) for b in bars})!=1:raise ValueError("mixed calendar identity")
    for b in bars:
        e=b.evidence;day=b.at.astimezone(IST).date()
        if (e.synthetic is not True or e.observed_at!=b.at or not e.url.startswith("fixture:")
            or e.available_at < datetime.combine(day,time(15,30),IST) or e.retrieved_at>cutoff):
            raise PermissionError("daily source not complete or not fictional")
    begin=datetime.combine(period_start,time.min,IST)
    available=max(datetime.combine(period_end+timedelta(days=1),time.min,IST),*(b.evidence.available_at for b in bars))
    received=max(available,*(b.evidence.retrieved_at for b in bars))
    e=Evidence("Fictional complete calendar aggregation","fixture:calendar/"+interval,begin,available,received,
        digest(tuple(b.evidence.content_sha256 for b in bars)),bars[0].evidence.rights_id,True)
    return Candle(bars[0].isin,bars[0].exchange,begin,bars[0].open,max(b.high for b in bars),
        min(b.low for b in bars),bars[-1].close,sum(b.volume for b in bars),e)
