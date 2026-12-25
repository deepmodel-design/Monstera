"""Point-in-time fictional non-price feature composition, no factual news or AI.

Source coverage is explicit fixture evidence; a missing or conflicting typed
input is not silently replaced by neutral. Future records may exist in the
fixture vault but do not enter the live-cutoff manifest or feature proof.
"""
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D
from .contracts import aware, digest
from .evidence import (Kind,Clock,Scope,Period,Metric,Unit,Financial,Macro,Document,
                       Source,EvidenceStore,record_id)
from .access import Use
from .evidence_demo import fixture, s
from .fundamentals import ResearchView
from .forecast_research import ev

CONTEXT_SCHEMA="fixture-current-context-v3"
CONTEXT_VARIANTS=("context-complete","context-empty","context-missing","context-conflict","context-late","context-withdrawn")
POLICY="fictional-live-context-v1:quarter-sep2026:macro-nov2026-dec23:news60d"
BEGIN=datetime(2025,1,1,tzinfo=timezone.utc)
QSTART,QEND=date(2026,7,1),date(2026,9,30)
REQUIRED={"financial_issuer":Kind.FINANCIAL,"financial_exchange":Kind.FINANCIAL,
          "macro_domestic":Kind.MACRO,"macro_global":Kind.MACRO,
          "filing_exchange":Kind.FILING,"news_a":Kind.NEWS,"news_b":Kind.NEWS}

@dataclass(frozen=True,slots=True)
class Coverage:
    source:str
    since:datetime
    through:datetime
    received:datetime
    complete:bool
    record_ids:tuple[str,...]

    def __post_init__(self):
        for t in (self.since,self.through,self.received):aware(t)
        if not self.since<=self.through<=self.received:raise ValueError("invalid source coverage clocks")
        if type(self.complete) is not bool or not isinstance(self.record_ids,tuple) or tuple(sorted(set(self.record_ids)))!=self.record_ids:
            raise ValueError("exact immutable source IDs required")

@dataclass(frozen=True,slots=True)
class Batch:
    isin:str
    cutoff:datetime
    sources:tuple
    rights:tuple
    records:tuple
    coverage:tuple[Coverage,...]

    @property
    def visible(self):
        unique={}
        for r in self.records:
            if r.stamp.received_at<=self.cutoff and r.stamp.event_at<=self.cutoff:unique.setdefault(record_id(r),r)
        return tuple(unique.values())
    @property
    def fingerprint(self):
        # No future or late record IDs are included, even in the metadata hash.
        return digest((POLICY,self.isin,self.cutoff,self.sources,self.rights,self.visible,self.coverage))

@dataclass(frozen=True,slots=True)
class Result:
    features:tuple[D,D,D]|None
    proof:dict
    issues:tuple[str,...]

def fixture_batch(isin,cutoff,variant="context-complete"):
    if variant not in CONTEXT_VARIANTS:raise ValueError("unknown context fixture variant")
    aware(cutoff)
    st=fixture()
    # This source fixture is for the one synthetic universe security.
    if isin!="INE000A01001":raise ValueError("unknown fictional context identity")
    src=tuple(st.sources.values())+(Source("financial_exchange",Kind.FINANCIAL,"Fictional independent filing copy","fixture",True),)
    records=list(st.records)
    # Independent comparable copies of the prior and current revised quarter.
    for r in st.records:
        if isinstance(r,Financial) and r.period==Period.QUARTER and (r.start.year==2025 or r.stamp.revision==2):
            fam=f"copy_{r.start.year}"
            facts=r.facts
            if variant=="context-conflict" and r.start.year==2026:
                facts=tuple(replace(f,value=f.value+D(1)) if f.metric==Metric.REVENUE else f for f in facts)
            records.append(replace(r,stamp=s("financial_exchange",fam,"2026-12-02T10:00:00"),facts=facts))
    cpi=Macro(s("macro_domestic","cpi_nov","2026-12-12T12:00:00",
                 receipt="2026-12-24T05:00:00" if variant=="context-late" else "2026-12-12T12:05:00"),
              "cpi_yoy","IN","monthly","NSA",date(2026,11,1),date(2026,11,30),D("4.1"),Unit.PERCENT)
    rate=Macro(s("macro_global","policy_dec23","2026-12-23T18:00:00"),
               "policy_rate","US","daily","NA",date(2026,12,23),date(2026,12,23),D("3.25"),Unit.PERCENT)
    records.extend((cpi,rate))
    # One additional distinct event and a second source's exact event identity.
    for source in ("news_a","news_b"):
        records.append(Document(s(source,"story_distinct","2026-12-20T10:00:00"),
                                Kind.NEWS,(isin,),"business","fictional_event_2"))
    # This published but not received revision must not change live selection,
    # and its record hash must not enter the manifest either.
    records.append(replace(rate,stamp=s("macro_global","policy_dec23","2026-12-24T02:00:00",
                    receipt="2026-12-24T05:00:00",revision=2,supersedes=record_id(rate)),value=D("9")))
    records.append(Document(s("news_a","late_story","2026-12-24T02:00:00",receipt="2026-12-24T05:00:00"),
                            Kind.NEWS,(isin,),"business","fictional_late_event"))
    if variant=="context-withdrawn":
        current=next(r for r in records if isinstance(r,Financial) and r.stamp.source_id=="financial_issuer" and r.start==QSTART and r.stamp.revision==2)
        records.append(replace(current,stamp=s("financial_issuer","quarter_2026","2026-12-23T10:00:00",
                        revision=3,supersedes=record_id(current),withdrawn=True),facts=()))
    if variant=="context-empty":records=[r for r in records if not isinstance(r,Document)]
    # Fixture-only closed coverage reports. Their exact IDs are precommitted
    # before fit; in real use these would require independent source attestation.
    visible=[r for r in records if r.stamp.received_at<=cutoff and r.stamp.event_at<=cutoff]
    coverage=tuple(Coverage(k,BEGIN,cutoff,cutoff,True,
                           tuple(sorted({record_id(r) for r in visible if r.stamp.source_id==k})))
                   for k in sorted(REQUIRED) if not(variant=="context-missing" and k=="news_b"))
    return Batch(isin,cutoff,src,tuple(st.rights.values()),tuple(records),coverage)

def _clip(x,limit):
    return max(-limit,min(limit,x))

def compose(batch):
    if type(batch) is not Batch:raise TypeError("typed fictional context batch required")
    aware(batch.cutoff)
    issues=[]
    proof={"policy":POLICY,"source_digest":batch.fingerprint,"cutoff":batch.cutoff,"clock":Clock.LIVE,
           "coverage":batch.coverage,"inputs":{},"events":[]}
    if batch.isin!="INE000A01001":return Result(None,proof,("foreign context identity",))
    try:
        # Validate only live-visible records, not future vault entries;
        # a later malformed record cannot modify an earlier cutoff.
        store=EvidenceStore(batch.sources,batch.rights,batch.visible)
    except (ValueError,PermissionError,TypeError) as exc:
        return Result(None,proof,("invalid visible evidence: "+str(exc),))
    if set(store.sources)!=set(REQUIRED) or any(store.sources[k].kind!=v for k,v in REQUIRED.items() if k in store.sources):
        issues.append("required source registry mismatch")
    for k,source in store.sources.items():
        rights=store.rights.get(source.rights_id)
        if not source.synthetic or rights is None or rights.provider!="synthetic" or not all(rights.allows(u) for u in (Use.RESEARCH,Use.STORAGE,Use.PAPER)):
            issues.append("unverified fictional source rights:"+k)
    cov={c.source:c for c in batch.coverage}
    if len(cov)!=len(batch.coverage) or set(cov)!=set(REQUIRED):
        issues.append("required source coverage missing or duplicated")
    for k in sorted(REQUIRED):
        c=cov.get(k)
        ids=tuple(sorted({record_id(r) for r in batch.visible if r.stamp.source_id==k}))
        if c is None:continue
        if (not c.complete or c.since!=BEGIN or c.through!=batch.cutoff or c.received!=batch.cutoff or c.record_ids!=ids
            or any(r.stamp.event_at<c.since for r in batch.visible if r.stamp.source_id==k)):
            issues.append("incomplete or mismatched coverage:"+k)
    if issues:return Result(None,proof,tuple(issues))
    view=ResearchView(store,batch.cutoff,Clock.LIVE)
    active={record_id(r):r for r in store.asof(batch.cutoff,Clock.LIVE)}
    proof["active_record_ids"]=tuple(sorted(active))
    # Exact comparable quarters, same scope, both required sources active.
    query=(batch.isin,Scope.CONSOLIDATED,Period.QUARTER,QSTART,QEND)
    prev=(batch.isin,Scope.CONSOLIDATED,Period.QUARTER,date(2025,7,1),date(2025,9,30))
    for source in ("financial_issuer","financial_exchange"):
        for key,metrics in ((query,{Metric.REVENUE,Metric.PAT,Metric.CFO,Metric.CAPEX}),(prev,{Metric.REVENUE})):
            matching=[r for r in active.values() if isinstance(r,Financial) and r.key==key and r.stamp.source_id==source]
            if len(matching)!=1 or not metrics<={f.metric for f in matching[0].facts}:
                issues.append("required comparable financial inputs missing:"+source+":"+str(key[-1]))
    if (batch.cutoff.date()-QEND).days>100 or batch.cutoff.date()<QEND:
        issues.append("financial period stale or future")
    inputs={
        "revenue_yoy":view.yoy(*query,Metric.REVENUE),
        "cash_conversion":view.cash_conversion(*query),
        "free_cash_flow":view.free_cash_flow(*query),
        "domestic_cpi":view.macro("cpi_yoy","IN","monthly","NSA",Unit.PERCENT,date(2026,11,1),date(2026,11,30)),
        "global_policy_rate":view.macro("policy_rate","US","daily","NA",Unit.PERCENT,date(2026,12,23),date(2026,12,23))}
    units={"revenue_yoy":Unit.PERCENT,"cash_conversion":Unit.PERCENT,"free_cash_flow":Unit.INR,
           "domestic_cpi":Unit.PERCENT,"global_policy_rate":Unit.PERCENT}
    for k,v in inputs.items():
        proof["inputs"][k]=v
        if v.value is None or v.unit!=units[k] or not v.record_ids or any(i not in active for i in v.record_ids):
            issues.append("missing/conflicting or wrong-unit input:"+k)
    for k,days,owner in (("domestic_cpi",45,"macro_domestic"),("global_policy_rate",7,"macro_global")):
        for i in inputs[k].record_ids:
            r=active.get(i)
            if not isinstance(r,Macro) or r.stamp.source_id!=owner or not 0<=(batch.cutoff.date()-r.end).days<=days:
                issues.append("stale or foreign macro input:"+k)
    # Use event-time window, not re-publication time. ResearchView groups
    # explicit event+entity identity across news and filings; retain only
    # record IDs/times/categories (raw text never exits this calculation).
    since=batch.cutoff-timedelta(days=60)
    groups=view.events(batch.isin)
    for g in groups:
        selected=[]
        for source in g["sources"]:
            r=active[source["record_id"]]
            if since<=r.stamp.event_at<=batch.cutoff:
                selected.append({"record_id":source["record_id"],"source_id":r.stamp.source_id,
                                 "kind":r.kind,"category":r.category,"event_at":r.stamp.event_at,
                                 "published_at":r.stamp.published_at,"received_at":r.stamp.received_at,
                                 "revision":r.stamp.revision})
        if selected:proof["events"].append({"event_key":g["event_key"],"entities":g["entities"],"sources":tuple(selected)})
    news_groups=sum(any(x["kind"]==Kind.NEWS for x in g["sources"]) for g in proof["events"])
    news_copies=sum(x["kind"]==Kind.NEWS for g in proof["events"] for x in g["sources"])
    proof["news_activity"]={"unique_events":news_groups,"source_copies":news_copies,
                            "copies_deduplicated":news_copies-news_groups,"complete":True,
                            "no_events":news_groups==0,"since":since,"sentiment":None}
    if issues:return Result(None,proof,tuple(issues))
    # Bounded fixture scaling only; no empirically validated economic mapping.
    # Unsigned news activity is a count, not positive/negative sentiment.
    f=_clip((inputs["revenue_yoy"].value+inputs["cash_conversion"].value-D(100))/D(10000),D(".02"))
    m=_clip(-(inputs["domestic_cpi"].value+inputs["global_policy_rate"].value)/D(1000),D(".01"))
    n=min(D(".01"),D(news_groups)/D(1000))
    features=(f,m,n)
    proof["feature_digest"]=digest((POLICY,batch.isin,batch.cutoff,features))
    return Result(features,proof,())

def apply(snapshot,result):
    """Bind actual current numerical features to the pre-existing Snapshot."""
    if result.features is None or result.issues:raise ValueError("invalid context feature")
    f,m,n=result.features
    if result.proof["cutoff"]!=snapshot.issued or result.proof["feature_digest"]!=digest((POLICY,snapshot.target.removeprefix("FIXTURE_"),snapshot.issued,result.features)):
        raise ValueError("foreign context snapshot")
    return replace(snapshot,fundamental=f,macro=m,news=n,
                   context=ev(snapshot.issued,"asof-fixture-context",digest((snapshot.target,snapshot.issued,f,m,n))))
