"""Immutable, typed data contracts. Decimal for monetary values, UTC-aware times."""
from __future__ import annotations
from dataclasses import dataclass, asdict, is_dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from enum import StrEnum
import hashlib, json, re

class Horizon(StrEnum):
    INTRADAY = "intraday"
    SWING = "swing"
    SHORT = "short_term"
    LONG = "long_term"

class Stage(StrEnum):
    NOT_READY = "NOT_READY"
    PAPER = "PAPER_ONLY"
    VALIDATED = "VALIDATED"  # reserved for later signed validation registry

class Action(StrEnum):
    ENTRY = "entry"
    EXIT = "exit"
    PROFIT_BOOK = "profit_booking"
    AVERAGE_UP = "averaging_up"
    AVERAGE_DOWN = "averaging_down"

class Decision(StrEnum):
    REJECTED = "REJECTED"
    RESEARCH = "RESEARCH_ONLY"
    PAPER = "PAPER_ONLY"

class Agent(StrEnum):
    DATA = "data"
    NEWS = "news"
    FUNDAMENTAL = "fundamental"
    TECHNICAL = "technical"
    MACRO = "macro_sector"
    QUANT = "quant"
    BEAR = "bear_case"
    RISK = "risk"
    COMMITTEE = "committee"

def aware(t: datetime) -> None:
    if not isinstance(t, datetime) or t.utcoffset() is None:
        raise ValueError("timezone-aware timestamp required")

def dec(value: Decimal, *, positive=False, nonnegative=False) -> None:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError("finite Decimal required")
    if positive and value <= 0 or nonnegative and value < 0:
        raise ValueError("out of range")

def canonical(value) -> str:
    def encode(o):
        if is_dataclass(o): return asdict(o)
        if isinstance(o, datetime):
            aware(o); return o.astimezone(timezone.utc).isoformat()
        if isinstance(o, date): return o.isoformat()
        if isinstance(o, Decimal): return str(o)
        if isinstance(o, (set, frozenset)): return sorted(o)
        raise TypeError(type(o).__name__)
    return json.dumps(value, default=encode, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)

def digest(value) -> str:
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()

@dataclass(frozen=True, slots=True)
class Evidence:
    source: str
    url: str
    observed_at: datetime
    available_at: datetime  # when information actually became usable
    retrieved_at: datetime
    content_sha256: str
    rights_id: str
    synthetic: bool = False
    def __post_init__(self):
        for t in (self.observed_at,self.available_at,self.retrieved_at): aware(t)
        if self.available_at < self.observed_at or self.retrieved_at < self.available_at:
            raise ValueError("invalid evidence timing")
        if not self.source.strip() or not self.rights_id.strip(): raise ValueError("source and rights identifier required")
        if not re.fullmatch(r"[a-f0-9]{64}",self.content_sha256): raise ValueError("invalid content hash")
        if type(self.synthetic) is not bool or not (self.url.startswith("fixture:") if self.synthetic else self.url.startswith("https://")):
            raise ValueError("source must be HTTPS or synthetic fixture")
    def usable_at(self, ts: datetime) -> bool:
        aware(ts)
        # Retrieval today of a verified original release is allowed for historical replay;
        # available_at must be independently attested by future data module.
        return self.available_at <= ts and self.observed_at <= ts

@dataclass(frozen=True, slots=True)
class Instrument:
    isin: str
    symbol: str
    exchange: str
    sector: str
    series: str
    status_asof: datetime
    mainboard: bool
    listed: bool
    liquid: bool
    restrictions: frozenset[str]
    eligibility_verified: bool = False
    def __post_init__(self):
        aware(self.status_asof)
        if not re.fullmatch(r"IN[A-Z0-9]{10}",self.isin): raise ValueError("ISIN format required")
        if not self.symbol or self.exchange not in {"NSE","BSE"} or not self.sector: raise ValueError("missing security identity")
        if not isinstance(self.restrictions,frozenset): raise ValueError("immutable restriction set required")

@dataclass(frozen=True, slots=True)
class Quote:
    isin: str
    exchange: str
    last: Decimal
    bid: Decimal
    ask: Decimal
    at: datetime
    evidence: Evidence
    def __post_init__(self):
        for x in (self.last,self.bid,self.ask): dec(x,positive=True)
        aware(self.at)
        if self.ask < self.bid or self.at != self.evidence.observed_at: raise ValueError("crossed or mismatched quote")
    @property
    def spread_fraction(self): return (self.ask-self.bid)/((self.ask+self.bid)/2)

@dataclass(frozen=True, slots=True)
class Probability:
    value: Decimal
    sample_count: int
    calibration_id: str
    asof: datetime
    def __post_init__(self):
        dec(self.value,nonnegative=True); aware(self.asof)
        if self.value > 1 or self.sample_count <= 0 or not self.calibration_id: raise ValueError("invalid probability evidence")

@dataclass(frozen=True, slots=True)
class Idea:
    instrument: Instrument
    horizon: Horizon
    action: Action
    generated_at: datetime
    expires_at: datetime
    duration_sessions: int
    entry_low: Decimal
    entry_high: Decimal
    stop: Decimal
    target: Decimal
    model_id: str
    model_stage: Stage
    pro: tuple[str,...]
    contra: tuple[str,...]
    evidence: tuple[Evidence,...]
    probability: Probability | None = None
    def __post_init__(self):
        aware(self.generated_at); aware(self.expires_at)
        for x in (self.entry_low,self.entry_high,self.stop,self.target): dec(x,positive=True)
        if self.expires_at <= self.generated_at or self.duration_sessions <= 0: raise ValueError("invalid expiry or duration")
        if not self.stop < self.entry_low <= self.entry_high < self.target: raise ValueError("long-only price geometry")
        if not isinstance(self.horizon,Horizon) or not isinstance(self.action,Action) or not isinstance(self.model_stage,Stage): raise ValueError("invalid typed enum")
        if not self.model_id or not self.pro or not self.contra or not self.evidence: raise ValueError("model, both cases and provenance required")
        if not all(isinstance(x,tuple) for x in (self.pro,self.contra,self.evidence)): raise ValueError("immutable tuples required")
    @property
    def id(self): return digest(self)

@dataclass(frozen=True, slots=True)
class AgentReport:
    agent: Agent
    supports: bool
    reason: str
    evidence: tuple[Evidence,...]
    def __post_init__(self):
        if not isinstance(self.agent,Agent) or not self.reason.strip() or not isinstance(self.evidence,tuple): raise ValueError("invalid report")

@dataclass(frozen=True, slots=True)
class Assessment:
    idea_id: str
    disposition: Decision
    quantity: int
    reasons: tuple[str,...]
    risk_per_share: Decimal | None = None
    modeled_risk: Decimal | None = None
    # quantity only for sandbox hypothetical research; not an executable instruction.
