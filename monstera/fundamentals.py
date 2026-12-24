"""Deterministic, provenance-preserving features for one profile's independent use."""
from dataclasses import dataclass
from datetime import date,datetime
from decimal import Decimal as D
from calendar import monthrange
from .evidence import *

@dataclass(frozen=True,slots=True)
class Value:
    value:D|None
    unit:Unit|None
    record_ids:tuple[str,...]
    reason:str|None=None

def unavailable(reason,records=()):
    return Value(None,None,tuple(record_id(r) for r in records),reason)

class ResearchView:
    def __init__(self,store:EvidenceStore,cutoff:datetime,clock:Clock=Clock.LIVE):
        aware(cutoff);self.store=store;self.cutoff=cutoff;self.clock=clock
    def facts(self,isin,scope,period,start,end,metric):
        """Never mix reporting periods or scopes. Conflicting sources fail closed."""
        isin_check(isin);day(start);day(end)
        if not isinstance(scope,Scope) or not isinstance(period,Period) or not isinstance(metric,Metric) or start>end:raise ValueError("typed financial query required")
        rows=[r for r in self.store.asof(self.cutoff,self.clock,Kind.FINANCIAL) if r.key==(isin,scope,period,start,end)]
        observations=[(r,f.normalized) for r in rows for f in r.facts if f.metric==metric]
        if not observations:return unavailable("not reported at cutoff",rows)
        if len({v for _,v in observations})!=1:return unavailable("conflicting financial sources",rows)
        value,unit=observations[0][1]
        return Value(value,unit,tuple(record_id(r) for r,_ in observations))
    def free_cash_flow(self,isin,scope,period,start,end):
        a=self.facts(isin,scope,period,start,end,Metric.CFO);b=self.facts(isin,scope,period,start,end,Metric.CAPEX)
        ids=tuple(dict.fromkeys(a.record_ids+b.record_ids))
        if a.value is None or b.value is None:return Value(None,None,ids,"missing or conflicting CFO/capex")
        return Value(a.value-b.value,Unit.INR,ids)
    def cash_conversion(self,isin,scope,period,start,end):
        a=self.facts(isin,scope,period,start,end,Metric.CFO);b=self.facts(isin,scope,period,start,end,Metric.PAT)
        ids=tuple(dict.fromkeys(a.record_ids+b.record_ids))
        if a.value is None or b.value is None or b.value<=0:return Value(None,None,ids,"missing inputs or nonpositive PAT")
        return Value(a.value/b.value*100,Unit.PERCENT,ids)
    def yoy(self,isin,scope,period,start,end,metric):
        def prev(d):
            y=d.year-1;return date(y,d.month,min(d.day,monthrange(y,d.month)[1]))
        a=self.facts(isin,scope,period,start,end,metric);b=self.facts(isin,scope,period,prev(start),prev(end),metric)
        ids=tuple(dict.fromkeys(a.record_ids+b.record_ids))
        if a.value is None or b.value is None or a.unit!=b.unit or b.value<=0:return Value(None,None,ids,"missing/comparability gap or nonpositive base")
        return Value((a.value/b.value-1)*100,Unit.PERCENT,ids)
    def macro(self,series_id,region,frequency,seasonal_adjustment,unit,start=None,end=None):
        if (start is None)!=(end is None):raise ValueError("both macro period bounds or neither")
        rows=[r for r in self.store.asof(self.cutoff,self.clock,Kind.MACRO) if
          (r.series_id,r.region,r.frequency,r.seasonal_adjustment,r.unit)==(series_id,region,frequency,seasonal_adjustment,unit)]
        if start is not None:rows=[r for r in rows if (r.start,r.end)==(start,end)]
        if not rows:return unavailable("macro release not known at cutoff")
        latest=max(r.end for r in rows);rows=[r for r in rows if r.end==latest]
        if len({(r.start,r.value) for r in rows})!=1:return unavailable("conflicting macro vintages",rows)
        return Value(rows[0].value,unit,tuple(record_id(r) for r in rows))
    def events(self,isin=None,kind=None,since=None):
        if isin is not None:isin_check(isin)
        if kind is not None and kind not in (Kind.FILING,Kind.NEWS):raise ValueError("event kind")
        if since is not None:aware(since)
        # Source-supplied event identity; no inferred sentiment or importance.
        groups={}
        for r in self.store.asof(self.cutoff,self.clock):
            if not isinstance(r,Document) or (isin is not None and isin not in r.entity_ids) or (kind is not None and r.kind!=kind):continue
            if since is not None and r.stamp.available(self.clock)<since:continue
            k=(r.event_key,tuple(sorted(r.entity_ids)))
            groups.setdefault(k,[]).append({"kind":r.kind,"category":r.category,"title":r.stamp.title,"url":r.stamp.url,
              "published_at":r.stamp.published_at,"available_at":r.stamp.available(self.clock),"record_id":record_id(r),"raw_text":r.stamp.body})
        return tuple({"event_key":k[0],"entities":k[1],"sources":tuple(v)} for k,v in sorted(groups.items()))
