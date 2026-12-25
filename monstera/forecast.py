"""Offline forecast-only journal. No raw prices, positions, simulated cash or P&L.

Only explicitly fictional evidence/rights are supported. A forecast is a
probability distribution of returns for a fixed target and maturity; the outcome
is a dimensionless return observation, not a simulated trade. No live source
adapter, external model or permission to retain actual derived market data.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal as D
from pathlib import Path
import re

from .access import Rights, Use
from .contracts import Horizon, Evidence, aware, dec, digest
from .journal import Journal
from .ledger import rows, append

PROFILES = frozenset({"bheema", "arjuna", "bhisma", "yudhishtir", "vidura"})
NOTICE = "FICTIONAL FORECAST EVALUATION ONLY; no real-data or portfolio execution validation"


def _id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_.:-]{1,80}", value):
        raise ValueError("bounded identifier required")


def _fixture_evidence(e, rights, purpose, now):
    if (not isinstance(e, Evidence) or e.synthetic is not True
        or not e.url.startswith("fixture:") or not isinstance(rights, Rights)
        or rights.provider != "synthetic" or rights.id != e.rights_id
        or not rights.allows(purpose) or e.retrieved_at > now):
        raise PermissionError("only verified fictional evidence is eligible")


@dataclass(frozen=True, slots=True)
class Scenario:
    probability: D
    expected_return: D

    def __post_init__(self):
        dec(self.probability, nonnegative=True)
        dec(self.expected_return)
        if self.probability > 1 or self.expected_return < -1:
            raise ValueError("invalid probability or return")


@dataclass(frozen=True, slots=True)
class Forecast:
    profile: str
    target: str
    horizon: Horizon
    issued: datetime
    maturity: datetime
    model_version: str
    scenarios: tuple[Scenario, ...]

    def __post_init__(self):
        if self.profile not in PROFILES or not isinstance(self.horizon, Horizon):
            raise ValueError("invalid independent profile or horizon")
        _id(self.target)
        if not self.target.startswith("FIXTURE_"):
            raise PermissionError("fictional targets only")
        _id(self.model_version)
        aware(self.issued)
        aware(self.maturity)
        if self.issued >= self.maturity:
            raise ValueError("maturity must follow issuance")
        if (not isinstance(self.scenarios, tuple) or len(self.scenarios) != 3
            or any(not isinstance(s, Scenario) for s in self.scenarios)
            or sum(s.probability for s in self.scenarios) != 1
            or any(a.expected_return >= b.expected_return for a,b in zip(self.scenarios,self.scenarios[1:]))):
            raise ValueError("three unique ordered scenarios; probabilities must sum to one")

    @property
    def key(self):
        # One frozen prediction per model/profile/target/time window.
        return digest((self.profile,self.target,self.horizon,self.issued,self.maturity,self.model_version))


class ForecastJournal:
    def __init__(self, root, profile, rights):
        if profile not in PROFILES:
            raise ValueError("invalid profile")
        if not isinstance(rights,Rights) or rights.provider != "synthetic" or not all(rights.allows(u) for u in (Use.FORECAST,Use.OUTCOME,Use.STORAGE)):
            raise PermissionError("fictional forecast and outcome retention only")
        self.profile, self.rights = profile, rights
        self.path = Path(root)/profile/"forecast.sqlite3"
        self.path.parent.mkdir(parents=True,exist_ok=True)

    def _load(self, j):
        old = rows(j)
        forecasts, outcomes = {}, {}
        for _,kind,p,_ in old:
            if kind not in ("forecast","outcome") or p.get("profile") != self.profile:
                raise ValueError("foreign journal or profile")
            key=p["key"]
            if not isinstance(key,str) or not re.fullmatch(r"[a-f0-9]{64}",key):
                raise ValueError("invalid forecast identifier")
            if not re.fullmatch(r"[a-f0-9]{64}",p.get("evidence_hash","")):
                raise ValueError("invalid evidence digest")
            if kind == "forecast":
                if set(p)!={"key","profile","target","horizon","issued","maturity","model_version","scenarios","evidence_hash"}:
                    raise ValueError("unknown forecast fields")
                f=Forecast(p["profile"],p["target"],Horizon(p["horizon"]),datetime.fromisoformat(p["issued"]),
                    datetime.fromisoformat(p["maturity"]),p["model_version"],tuple(Scenario(D(x["probability"]),D(x["expected_return"])) for x in p["scenarios"]))
                if key!=f.key or key in forecasts:
                    raise ValueError("mismatched or duplicate forecast")
                if any(set(x)!={"probability","expected_return"} for x in p["scenarios"]):
                    raise ValueError("unknown scenario fields")
                forecasts[key]=p
            else:
                if set(p)!={"key","profile","observed_at","realized_return","evidence_hash"}:
                    raise ValueError("unknown outcome fields")
                if key not in forecasts or key in outcomes:
                    raise ValueError("orphan or duplicate outcome")
                actual=D(p["realized_return"]);dec(actual)
                if actual < -1 or datetime.fromisoformat(p["observed_at"])!=datetime.fromisoformat(forecasts[key]["maturity"]):
                    raise ValueError("invalid outcome return or maturity")
                outcomes[key]=p
        return old,forecasts,outcomes

    def freeze(self, f, evidence, now):
        aware(now)
        if type(f) is not Forecast or f.profile != self.profile:
            raise ValueError("foreign profile")
        if f.issued != now:
            raise ValueError("issue time must equal fixture clock")
        _fixture_evidence(evidence,self.rights,Use.FORECAST,now)
        j=Journal(self.path)
        try:
            old,forecasts,_=self._load(j)
            if f.key in forecasts:
                raise ValueError("forecast already frozen")
            # Store only bounded derived prediction values and hash of evidence.
            append(j,"forecast",{"key":f.key,"profile":f.profile,"target":f.target,
                "horizon":f.horizon,"issued":f.issued,"maturity":f.maturity,
                "model_version":f.model_version,"scenarios":f.scenarios,
                "evidence_hash":evidence.content_sha256},old)
            return f.key
        finally:j.close()

    def observe(self, key, target, horizon, observed_at, realized_return, evidence, now):
        aware(now);aware(observed_at);dec(realized_return)
        if realized_return < -1 or not isinstance(horizon,Horizon):
            raise ValueError("invalid outcome")
        _fixture_evidence(evidence,self.rights,Use.OUTCOME,now)
        j=Journal(self.path)
        try:
            old,forecasts,outcomes=self._load(j)
            f=forecasts.get(key)
            if f is None or key in outcomes:
                raise ValueError("unknown or previously scored forecast")
            maturity=datetime.fromisoformat(f["maturity"])
            if (target != f["target"] or horizon != f["horizon"] or observed_at != maturity
                or evidence.observed_at != maturity or evidence.available_at > now or now < maturity):
                raise ValueError("outcome must match fixed target, horizon and matured timestamp")
            append(j,"outcome",{"key":key,"profile":self.profile,"observed_at":observed_at,
                "realized_return":realized_return,"evidence_hash":evidence.content_sha256},old)
        finally:j.close()

    def summary(self):
        j=Journal(self.path)
        try:
            _,forecasts,outcomes=self._load(j)
            scores=[]
            for key,o in outcomes.items():
                f=forecasts[key]; actual=D(o["realized_return"])
                expected=sum(D(s["probability"])*D(s["expected_return"]) for s in f["scenarios"])
                up=sum(D(s["probability"]) for s in f["scenarios"] if D(s["expected_return"])>0)
                scores.append({"key":key,"horizon":f["horizon"],"absolute_error":abs(expected-actual),
                    "zero_return_baseline_error":abs(actual),"directional_brier":(up-D(actual>0))**2})
            return {"profile":self.profile,"notice":NOTICE,"frozen":len(forecasts),
                "matured":len(scores),"pending":len(forecasts)-len(scores),"scores":scores,
                "real_data":False,"promotion_allowed":False}
        finally:j.close()


def fixture_rights():
    return Rights("forecast-fixture","synthetic",frozenset({Use.FORECAST,Use.OUTCOME,Use.STORAGE}),True)


def fixture_demo(root):
    """New empty experiment only; fixed fictional evidence, not a market feed."""
    from datetime import timedelta
    root=Path(root)
    if any((root/p/"forecast.sqlite3").exists() for p in PROFILES):
        raise ValueError("existing forecast experiment; use forecast-status or a new directory")
    start=datetime(2026,1,5,9,0,tzinfo=timezone.utc)
    end=start+timedelta(minutes=30)
    rights=fixture_rights()
    def evidence(at,tag):
        return Evidence("Fictional fixture","fixture:forecast/"+tag,at,at,at,digest(tag),rights.id,True)
    output=[]
    for p in sorted(PROFILES):
        j=ForecastJournal(root,p,rights)
        f=Forecast(p,"FIXTURE_A",Horizon.INTRADAY,start,end,"demo-v1",(
            Scenario(D(".2"),D("-.01")),Scenario(D(".5"),D("0")),Scenario(D(".3"),D(".02"))))
        key=j.freeze(f,evidence(start,"inputs"),start)
        j.observe(key,f.target,f.horizon,end,D(".01"),evidence(end,"outcome"),end)
        output.append(j.summary())
    return {"notice":NOTICE,"profiles":output,"benchmark_note":"zero-return baseline; Vidura is a fictional profile, not a real index benchmark"}
