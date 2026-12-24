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
        or target_minutes % source_minutes or session_close<=session_open or cutoff<session_close):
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
