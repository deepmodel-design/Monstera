"""Module 3: immutable raw evidence, strict fixture-only ingestion, as-of release vintages.

No network, no real issuer data, no model, no interpretation of document text.
The historical publication and live receipt clocks are deliberately distinct.
"""
from dataclasses import dataclass
from datetime import date,datetime
from enum import StrEnum
from decimal import Decimal as D
from pathlib import Path
from urllib.parse import urlsplit
import json,re,hashlib
from .contracts import Evidence,aware,dec,digest
from .access import Rights,Use

class Kind(StrEnum):
    FILING="filing"
    FINANCIAL="financial"
    MACRO="macro"
    NEWS="news"

class Clock(StrEnum):
    LIVE="live_receipt"
    ARCHIVE="verified_archival_release"

class Scope(StrEnum):
    CONSOLIDATED="consolidated"
    STANDALONE="standalone"

class Period(StrEnum):
    QUARTER="quarter"
    HALF="half_year"
    YEAR="year"
    POINT="balance_sheet_point"

class Unit(StrEnum):
    INR="INR"
    INR_LAKH="INR_lakh"
    INR_CRORE="INR_crore"
    PER_SHARE="INR_per_share"
    COUNT="count"
    PERCENT="percent"
    INDEX="index"
    USD="USD"
    INR_PER_USD="INR_per_USD"
    USD_PER_BARREL="USD_per_barrel"
    BPS="basis_points"

class Metric(StrEnum):
    REVENUE="revenue"
    OPERATING_PROFIT="operating_profit"
    PAT="profit_after_tax"
    EPS="basic_eps"
    CFO="operating_cash_flow"
    CAPEX="capital_expenditure_cash_outflow"
    EQUITY="total_equity"
    DEBT="total_debt"
    CASH="cash_and_cash_equivalents"
    SHARES="shares_outstanding"
    RECEIVABLES="trade_receivables"
    GNPA="gross_npa_ratio"
    NNPA="net_npa_ratio"
    NIM="net_interest_margin"
    CAR="capital_adequacy_ratio"

POINT={Metric.EQUITY,Metric.DEBT,Metric.CASH,Metric.SHARES,Metric.RECEIVABLES,Metric.GNPA,Metric.NNPA,Metric.CAR}
CURRENCY={Metric.REVENUE,Metric.OPERATING_PROFIT,Metric.PAT,Metric.CFO,Metric.CAPEX,Metric.EQUITY,Metric.DEBT,Metric.CASH,Metric.RECEIVABLES}
RATIOS={Metric.GNPA,Metric.NNPA,Metric.NIM,Metric.CAR}
NAME=re.compile(r"[A-Za-z0-9_.:-]{1,120}\Z")
ISIN=re.compile(r"IN[A-Z0-9]{10}\Z")

def ident(value):
    if not isinstance(value,str) or not NAME.fullmatch(value):raise ValueError("invalid identifier")
def isin_check(value):
    if not isinstance(value,str) or not ISIN.fullmatch(value):raise ValueError("invalid ISIN")
def day(value):
    if type(value)!=date:raise ValueError("date required")

@dataclass(frozen=True,slots=True)
class Source:
    id:str
    kind:Kind
    label:str
    rights_id:str
    synthetic:bool
    def __post_init__(self):
        ident(self.id);ident(self.rights_id)
        if not isinstance(self.kind,Kind) or not self.label.strip() or type(self.synthetic)!=bool:raise ValueError("invalid source")

@dataclass(frozen=True,slots=True)
class Stamp:
    """A document revision, its event time and exact publication / receipt times."""
    source_id:str
    family:str
    revision:int
    supersedes:str|None
    event_at:datetime
    published_at:datetime
    received_at:datetime
    url:str
    title:str
    body:str
    archived_release_verified:bool=False
    withdrawn:bool=False
    def __post_init__(self):
        ident(self.source_id);ident(self.family)
        if type(self.revision)!=int or self.revision<1:raise ValueError("invalid revision")
        if self.revision==1 and self.supersedes is not None or self.revision>1 and (not isinstance(self.supersedes,str) or not re.fullmatch("[a-f0-9]{64}",self.supersedes)):raise ValueError("invalid supersession")
        for t in (self.event_at,self.published_at,self.received_at):aware(t)
        if not self.event_at<=self.published_at<=self.received_at:raise ValueError("invalid release clocks")
        if not isinstance(self.body,str) or len(self.body)>1_000_000 or not isinstance(self.title,str) or not self.title.strip() or len(self.title)>1000:raise ValueError("invalid inert document")
        if not isinstance(self.url,str) or not (self.url.startswith("fixture:") or self.url.startswith("https://")):raise ValueError("invalid source URL")
        if type(self.archived_release_verified)!=bool or type(self.withdrawn)!=bool:raise ValueError("strict booleans")
    @property
    def body_sha256(self):return hashlib.sha256(self.body.encode("utf-8")).hexdigest()
    def available(self,clock:Clock):
        if not isinstance(clock,Clock):raise ValueError("invalid clock")
        if clock==Clock.ARCHIVE and self.archived_release_verified:return self.published_at
        return self.received_at

@dataclass(frozen=True,slots=True)
class Fact:
    metric:Metric
    value:D
    unit:Unit
    def __post_init__(self):
        if not isinstance(self.metric,Metric) or not isinstance(self.unit,Unit):raise ValueError("typed fact")
        dec(self.value)
        allowed={Unit.INR,Unit.INR_LAKH,Unit.INR_CRORE} if self.metric in CURRENCY else {Unit.PER_SHARE} if self.metric==Metric.EPS else {Unit.COUNT} if self.metric==Metric.SHARES else {Unit.PERCENT,Unit.BPS}
        if self.unit not in allowed:raise ValueError("metric/unit mismatch")
        if self.metric in {Metric.CASH,Metric.DEBT,Metric.SHARES,Metric.RECEIVABLES,Metric.CAPEX,Metric.GNPA,Metric.NNPA,Metric.CAR} and self.value<0:raise ValueError("negative stock/outflow/ratio")
        if self.metric==Metric.SHARES and (self.value!=self.value.to_integral_value() or self.value<=0):raise ValueError("invalid share count")
    @property
    def normalized(self):
        if self.unit==Unit.INR_LAKH:return self.value*100000,Unit.INR
        if self.unit==Unit.INR_CRORE:return self.value*10000000,Unit.INR
        if self.unit==Unit.BPS:return self.value/100,Unit.PERCENT
        return self.value,self.unit

@dataclass(frozen=True,slots=True)
class Financial:
    stamp:Stamp
    isin:str
    scope:Scope
    period:Period
    start:date
    end:date
    facts:tuple[Fact,...]
    def __post_init__(self):
        isin_check(self.isin);day(self.start);day(self.end)
        if not isinstance(self.scope,Scope) or not isinstance(self.period,Period):raise ValueError("typed period and scope")
        if self.start>self.end or self.end>self.stamp.event_at.date():raise ValueError("future or invalid financial period")
        if self.period==Period.POINT and self.start!=self.end:raise ValueError("point must have equal start/end")
        if self.period!=Period.POINT:
            days=(self.end-self.start).days+1
            limits={Period.QUARTER:(89,93),Period.HALF:(181,185),Period.YEAR:(365,366)}
            lo,hi=limits[self.period]
            if not lo<=days<=hi: raise ValueError("period length not compatible with standard quarter/half/year")
        if not isinstance(self.facts,tuple) or not all(isinstance(f,Fact) for f in self.facts) or len({f.metric for f in self.facts})!=len(self.facts):raise ValueError("duplicate or mutable facts")
        if not self.facts and not self.stamp.withdrawn:raise ValueError("empty financial release")
        if self.stamp.withdrawn and self.facts:raise ValueError("withdrawn release cannot carry active facts")
        if any((f.metric in POINT)!=(self.period==Period.POINT) for f in self.facts):raise ValueError("stock versus flow period mismatch")
    @property
    def key(self):return (self.isin,self.scope,self.period,self.start,self.end)
    @property
    def kind(self):return Kind.FINANCIAL

@dataclass(frozen=True,slots=True)
class Macro:
    stamp:Stamp
    series_id:str
    region:str
    frequency:str
    seasonal_adjustment:str
    start:date
    end:date
    value:D|None
    unit:Unit
    def __post_init__(self):
        ident(self.series_id);ident(self.region);day(self.start);day(self.end)
        if self.frequency not in ("daily","monthly","quarterly","annual") or self.seasonal_adjustment not in ("SA","NSA","NA") or self.start>self.end or self.end>self.stamp.event_at.date():raise ValueError("series metadata")
        if not isinstance(self.unit,Unit) or self.unit not in {Unit.INR,Unit.USD,Unit.PERCENT,Unit.BPS,Unit.INDEX,Unit.COUNT,Unit.INR_PER_USD,Unit.USD_PER_BARREL}:raise ValueError("macro unit")
        days=(self.end-self.start).days+1
        lo,hi={"daily":(1,1),"monthly":(28,31),"quarterly":(89,93),"annual":(365,366)}[self.frequency]
        if not lo<=days<=hi:raise ValueError("macro period length mismatch")
        if self.stamp.withdrawn:
            if self.value is not None:raise ValueError("withdrawn macro value must be absent")
        else:dec(self.value)
    @property
    def key(self):return (self.series_id,self.region,self.frequency,self.seasonal_adjustment,self.start,self.end,self.unit)
    @property
    def kind(self):return Kind.MACRO

@dataclass(frozen=True,slots=True)
class Document:
    stamp:Stamp
    kind:Kind
    entity_ids:tuple[str,...]
    category:str
    event_key:str
    def __post_init__(self):
        if self.kind not in {Kind.NEWS,Kind.FILING} or not isinstance(self.kind,Kind):raise ValueError("document type")
        if not isinstance(self.entity_ids,tuple) or len(set(self.entity_ids))!=len(self.entity_ids):raise ValueError("entity ids")
        for i in self.entity_ids:isin_check(i)
        ident(self.category);ident(self.event_key)
    @property
    def key(self):return (self.kind,tuple(sorted(self.entity_ids)),self.category,self.event_key)

Record=Financial|Macro|Document

def record_id(r:Record):return digest(r)

@dataclass(frozen=True,slots=True,init=False)
class EvidenceStore:
    sources:object
    rights:object
    _records:tuple[Record,...]
    """Append-only immutable in-memory versions. Store raw records only.

    Registry & rights copied on construction; no fetch, no real source even if
    a caller sets an authorization flag. Consumers each derive their own features.
    """
    def __init__(self,sources:tuple[Source,...],rights:tuple[Rights,...],records:tuple[Record,...]=()):
        from types import MappingProxyType
        if not isinstance(sources,tuple) or not isinstance(rights,tuple) or not isinstance(records,tuple):raise ValueError("immutable collections")
        if len({s.id for s in sources})!=len(sources) or len({r.id for r in rights})!=len(rights):raise ValueError("duplicate registry id")
        object.__setattr__(self,"sources",MappingProxyType({s.id:s for s in sources}));object.__setattr__(self,"rights",MappingProxyType({r.id:r for r in rights}))
        acc=[];byid={};families={};series_families={}
        for r in records:
            if not isinstance(r,(Financial,Macro,Document)):raise ValueError("unknown raw type")
            s=self.sources.get(r.stamp.source_id)
            rule=self.rights.get(s.rights_id) if s else None
            if s is None or s.kind!=r.kind or not s.synthetic or not r.stamp.url.startswith("fixture:") or rule is None or rule.provider!="synthetic" or not all(rule.allows(u) for u in (Use.RESEARCH,Use.STORAGE,Use.PAPER)):
                raise PermissionError("fixture source and all usage rights required")
            rid=record_id(r)
            if rid in byid:continue # idempotent exact duplicate
            family=(r.stamp.source_id,r.stamp.family);prev=families.get(family)
            if isinstance(r,(Financial,Macro)):
                observation=(r.stamp.source_id,r.kind,r.key)
                existing=series_families.get(observation)
                if existing is not None and existing!=family:raise ValueError("same source observation requires revision chain")
                series_families[observation]=family
            if prev is None:
                if r.stamp.revision!=1:raise ValueError("revision missing initial release")
            else:
                if r.stamp.revision!=prev.stamp.revision+1 or r.stamp.supersedes!=record_id(prev) or r.key!=prev.key or r.kind!=prev.kind or r.stamp.published_at<=prev.stamp.published_at or r.stamp.received_at<prev.stamp.received_at:
                    raise ValueError("conflicting or broken revision chain")
            families[family]=r;byid[rid]=r;acc.append(r)
        object.__setattr__(self,"_records",tuple(acc))
    @property
    def records(self):return self._records
    def append(self,*records:Record):
        return EvidenceStore(tuple(self.sources.values()),tuple(self.rights.values()),self.records+tuple(records))
    def asof(self,cutoff:datetime,clock:Clock=Clock.LIVE,kind:Kind|None=None):
        aware(cutoff)
        if not isinstance(clock,Clock):raise ValueError("invalid clock")
        chosen={}
        for r in self.records:
            if kind is not None and r.kind!=kind:continue
            if r.stamp.available(clock)<=cutoff and r.stamp.event_at<=cutoff:
                fam=(r.stamp.source_id,r.stamp.family)
                # If a predecessor's archive publication wasn't independently verified,
                # do not jump to a later verified revision ahead of the predecessor's availability.
                prev=chosen.get(fam)
                if r.stamp.revision==1 or prev is not None and r.stamp.revision==prev.stamp.revision+1:chosen[fam]=r
        return tuple(r for _,r in sorted(chosen.items()) if not r.stamp.withdrawn)
    def evidence(self,r:Record,clock:Clock=Clock.LIVE):
        if record_id(r) not in {record_id(x) for x in self.records}:raise ValueError("unknown evidence")
        s=self.sources[r.stamp.source_id]
        return Evidence(s.label,r.stamp.url,r.stamp.event_at,r.stamp.available(clock),r.stamp.received_at,r.stamp.body_sha256,s.rights_id,True)
