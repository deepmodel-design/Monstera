"""Bounded fictional research pipeline, independent of legacy paper books.

A mathematical screening -> independent fitted model -> disjoint residual
calibration -> held-out validation -> frozen prospective prediction demo.
Synthetic observations and calendar clocks only. No live source, AI API,
execution ledger, actual trading strategy approval or real-market validation.
"""
from dataclasses import dataclass
from datetime import datetime,timedelta,timezone
from decimal import Decimal as D, localcontext
from statistics import mean
from pathlib import Path
import random,re
from .contracts import Horizon,Evidence,aware,dec,digest,canonical
from .forecast import Forecast,Scenario,ForecastJournal,fixture_rights
from .forecast_worker import comparison,PROFILES
from .runner import lease
from .dashboard import write_json

ACTIVE=PROFILES[:-1]
INTERVALS={Horizon.INTRADAY:("1m","5m","15m","60m"),
    Horizon.SWING:("15m","60m","day","week"),Horizon.SHORT:("60m","day","week"),
    Horizon.LONG:("day","week","month")}
DURATIONS={Horizon.INTRADAY:timedelta(minutes=30),Horizon.SWING:timedelta(days=10),
    Horizon.SHORT:timedelta(days=42),Horizon.LONG:timedelta(days=365)}
TRAIN,CAL,VALID=18,12,12
MIN_ROWS=TRAIN+CAL+VALID
WEIGHTS={"bheema":(D(".5"),D(".3"),D(".2"),D(".05")),
    "arjuna":(D(".3"),D(".4"),D(".3"),D(".15")),
    "bhisma":(D(".25"),D(".3"),D(".45"),D(".4")),
    "yudhishtir":(D(".15"),D(".25"),D(".60"),D(".8"))}
NOTICE="Fictional model behaviour only; no real trading, performance proof, or strategy promotion."
PASSIVE=(Scenario(D(".25"),D("-.04")),Scenario(D(".5"),D(0)),Scenario(D(".25"),D(".04")))

@dataclass(frozen=True,slots=True)
class Window:
    interval:str
    cutoff:datetime
    closes:tuple[D,...]
    evidence:Evidence
    def __post_init__(self):
        aware(self.cutoff)
        if not isinstance(self.closes,tuple) or len(self.closes)!=21:
            raise ValueError("21 completed fictional closes required")
        for x in self.closes:dec(x,positive=True)
        if (not isinstance(self.evidence,Evidence) or self.evidence.synthetic is not True
            or not self.evidence.url.startswith("fixture:") or self.evidence.rights_id!=fixture_rights().id
            or self.evidence.retrieved_at>self.cutoff):
            raise PermissionError("missing fictional point-in-time window")
        if self.evidence.content_sha256!=digest((self.interval,self.cutoff,self.closes)):
            raise ValueError("window digest mismatch")
    def feature(self):
        xs=self.closes
        changes=[b/a-1 for a,b in zip(xs,xs[1:])]
        avg=mean(changes)
        volatility=(sum((r-avg)**2 for r in changes)/len(changes)).sqrt()
        return (xs[-1]/xs[-6]-1,xs[-1]/xs[0]-1,volatility)

@dataclass(frozen=True,slots=True)
class Snapshot:
    target:str
    horizon:Horizon
    issued:datetime
    maturity:datetime
    windows:tuple[Window,...]
    fundamental:D
    macro:D
    news:D
    context:Evidence
    def __post_init__(self):
        aware(self.issued);aware(self.maturity)
        if not re.fullmatch(r"FIXTURE_[A-Z0-9]{1,20}",self.target) or not isinstance(self.horizon,Horizon):
            raise PermissionError("fictional equity only")
        if self.maturity-self.issued!=DURATIONS[self.horizon]:
            raise ValueError("fixed fixture horizon maturity required")
        if not isinstance(self.windows,tuple) or tuple(w.interval for w in self.windows)!=INTERVALS[self.horizon]:
            raise ValueError("all required candle interval windows mandatory")
        if any(w.cutoff!=self.issued for w in self.windows):raise ValueError("misaligned interval cutoff")
        for x in (self.fundamental,self.macro,self.news):dec(x)
        if (not isinstance(self.context,Evidence) or self.context.synthetic is not True
            or not self.context.url.startswith("fixture:") or self.context.rights_id!=fixture_rights().id
            or self.context.retrieved_at>self.issued
            or self.context.content_sha256!=digest((self.target,self.issued,self.fundamental,self.macro,self.news))):
            raise PermissionError("missing verified fictional context")

@dataclass(frozen=True,slots=True)
class Label:
    snapshot:Snapshot
    observed:datetime
    realized:D
    evidence:Evidence
    def __post_init__(self):
        aware(self.observed);dec(self.realized)
        if self.observed!=self.snapshot.maturity or self.realized< -1:raise ValueError("wrong label maturity")
        if (self.evidence.synthetic is not True or self.evidence.rights_id!=fixture_rights().id
            or self.evidence.observed_at!=self.observed or self.evidence.content_sha256!=digest((self.snapshot.target,self.snapshot.horizon,self.observed,self.realized))
            or not self.evidence.url.startswith("fixture:")):
            raise PermissionError("unverified fictional label")


def score(profile,s):
    if profile not in ACTIVE:raise ValueError("independent active profile required")
    vals=[w.feature() for w in s.windows]
    mom5=mean(v[0] for v in vals);mom20=mean(v[1] for v in vals);vol=mean(v[2] for v in vals)
    short,long,context,penalty=WEIGHTS[profile]
    return short*mom5+long*mom20+context*(s.fundamental+s.macro+s.news)/3-penalty*vol

def _chronology(history,current):
    if not isinstance(history,tuple) or len(history)!=MIN_ROWS:raise ValueError("fixed non-overlapping train/calibration/holdout required")
    if any(x.snapshot.target!=current.target or x.snapshot.horizon!=current.horizon for x in history):
        raise ValueError("foreign training series")
    if any(a.evidence.retrieved_at>=b.snapshot.issued or a.observed>=b.snapshot.issued for a,b in zip(history,history[1:])):
        raise ValueError("overlap or late label between folds")
    if history[-1].observed>=current.issued or history[-1].evidence.retrieved_at>=current.issued:
        raise ValueError("unmatured/future label")

def _ridge(profile,rows):
    xs=tuple(score(profile,x.snapshot) for x in rows);ys=tuple(x.realized for x in rows)
    xbar=mean(xs);ybar=mean(ys)
    slope=sum((x-xbar)*(y-ybar) for x,y in zip(xs,ys))/(sum((x-xbar)**2 for x in xs)+D(".001"))
    return ybar-slope*xbar,slope

def _distribution(point,residuals):
    # Fixed equal-sized empirical residual groups learned only on calibration.
    ordered=sorted(residuals);k=len(ordered)//3
    if len(ordered)!=CAL:raise ValueError("calibration sample count mismatch")
    returns=[max(D(-1),point+mean(ordered[i*k:(i+1)*k])) for i in range(3)]
    if not returns[0]<returns[1]<returns[2]:raise ValueError("degenerate empirical scenarios")
    probabilities=(D(".333333"),D(".333334"),D(".333333"))
    return tuple(Scenario(p,r) for p,r in zip(probabilities,returns))

def _loss(scenarios,y):
    expected=sum(s.expected_return*s.probability for s in scenarios)
    p=sum(s.probability for s in scenarios if s.expected_return>0)
    return abs(y-expected),(p-D(y>0))**2

def _metrics(profile,holdout,intercept,slope,residuals):
    losses=[_loss(_distribution(intercept+slope*score(profile,r.snapshot),residuals),r.realized) for r in holdout]
    baseline=[_loss(PASSIVE,r.realized) for r in holdout]
    return mean(x[0] for x in losses),mean(x[1] for x in losses),mean(x[0] for x in baseline),mean(x[1] for x in baseline)

def fit_and_forecast(profile,history,current):
    _chronology(history,current)
    train=history[:TRAIN];calibration=history[TRAIN:TRAIN+CAL];holdout=history[TRAIN+CAL:]
    with localcontext() as ctx:
        ctx.prec=28
        intercept,slope=_ridge(profile,train)
        residuals=tuple(x.realized-intercept-slope*score(profile,x.snapshot) for x in calibration)
        scenarios=_distribution(intercept+slope*score(profile,current),residuals)
        mae,brier,base_mae,base_brier=_metrics(profile,holdout,intercept,slope,residuals)
        expected=sum(s.expected_return*s.probability for s in scenarios)
    # This predeclared screen compares against a fixed fictional comparator.
    # A holdout winner is not market validation. No real promotion is possible.
    qualifies=mae<base_mae and brier<=base_brier and expected>0
    modelid="ridge-"+digest((profile,current.horizon,current.target,train,calibration))[:32]
    prediction=Forecast(profile,current.target,current.horizon,current.issued,current.maturity,modelid,scenarios)
    return prediction,{"profile":profile,"target":current.target,"horizon":current.horizon,
        "training":len(train),"calibration":len(calibration),"holdout":len(holdout),
        "model_version":prediction.model_version,"input_digest":digest(current),
        "holdout_mae":mae,"holdout_brier":brier,"passive_mae":base_mae,"passive_brier":base_brier,
        "expected_return":expected,"shortlisted":qualifies,"promotion_allowed":False,
        "training_end":train[-1].observed,"calibration_end":calibration[-1].observed,"holdout_end":holdout[-1].observed}

def ev(at,tag,hashval):
    return Evidence("Fictional research fixture","fixture:forecast-research/"+tag,at,at,at,hashval,fixture_rights().id,True)

def _example(target,h,issued,seed):
    rng=random.Random(seed)
    raw=D(rng.randrange(-400,401))/D(100000)
    windows=[]
    # Independent fictional feature windows (not exchange-session data). Each
    # sample is an isolated toy environment, not actual overlapping bar history.
    for i,interval in enumerate(INTERVALS[h]):
        c=[D(100)]
        for _ in range(20):
            step=raw*D(i+1)/D(3)+D(rng.randrange(-300,301))/D(100000)
            c.append(c[-1]*(1+step))
        closes=tuple(c)
        windows.append(Window(interval,issued,closes,ev(issued,"window",digest((interval,issued,closes)))))
    fundamentals=D(rng.randrange(-200,201))/D(10000)
    macro=D(rng.randrange(-100,101))/D(10000);news=D(rng.randrange(-100,101))/D(10000)
    context=ev(issued,"context",digest((target,issued,fundamentals,macro,news)))
    return Snapshot(target,h,issued,issued+DURATIONS[h],tuple(windows),fundamentals,macro,news,context)

def _label(s,seed):
    # Outcome generator separate from feature generator and invoked for the final
    # case only AFTER all predictions are frozen. Neither model nor screen sees it.
    rng=random.Random(seed)
    y=mean(w.feature()[1] for w in s.windows)*D(".45")+D(rng.randrange(-500,501))/D(10000)
    return Label(s,s.maturity,y,ev(s.maturity,"outcome",digest((s.target,s.horizon,s.maturity,y))))

def dataset(target,h,issued=None):
    now=datetime(2026,1,5,9,tzinfo=timezone.utc) if issued is None else issued
    aware(now)
    stride=DURATIONS[h]+timedelta(days=1)
    seed=int(digest((target,h))[:12],16)
    history=[]
    for i in range(MIN_ROWS):
        s=_example(target,h,now-(MIN_ROWS-i)*stride,seed+i*11)
        history.append(_label(s,seed+i*11+1))
    current=_example(target,h,now,seed+MIN_ROWS*11)
    return tuple(history),current,seed+MIN_ROWS*11+1

def run_fixture(root,target_count=3):
    if type(target_count) is not int or not 1<=target_count<=20:raise ValueError("bounded synthetic universe 1–20")
    root=Path(root)
    root.mkdir(parents=True,exist_ok=True)
    with lease(root/"forecast-research.lock"):
        if any(p.name!="forecast-research.lock" for p in root.iterdir()):
            raise ValueError("new empty forecast research experiment required")
        cases=[];report=[]
        for h in Horizon:
            for i in range(target_count):
                target=f"FIXTURE_R{i:03d}"
                hist,current,outcome_seed=dataset(target,h)
                predictions=[]
                for p in ACTIVE:
                    f,metrics=fit_and_forecast(p,hist,current);predictions.append(f);report.append(metrics)
                predictions.append(Forecast("vidura",target,h,current.issued,current.maturity,"fictional-passive-v1",PASSIVE))
                cases.append((current,outcome_seed,tuple(predictions)))
        # Stage 1: freeze every screened case, even rejected forecasts. No
        # selective outcome reporting or future outcomes in the training inputs.
        report_lookup={(r["profile"],r["target"],r["horizon"]):r for r in report}
        for s,_,predictions in cases:
            for f in predictions:
                r=report_lookup.get((f.profile,f.target,f.horizon))
                # Seal the screened decision and its source fingerprint before
                # any prospective outcome is generated.
                e=ev(s.issued,"frozen-input",digest(r) if r is not None else digest(s))
                ForecastJournal(root,f.profile,fixture_rights()).freeze(f,e,s.issued)
        # Stage 2: advance the fictional maturity clock in horizon order.
        for s,seed,predictions in sorted(cases,key=lambda c:c[0].maturity):
            label=_label(s,seed)
            for f in predictions:
                ForecastJournal(root,f.profile,fixture_rights()).observe(f.key,f.target,f.horizon,label.observed,label.realized,label.evidence,label.observed)
        result={"generated_at":datetime.now(timezone.utc),"notice":NOTICE,"mode":"FICTIONAL_MODEL_RESEARCH","actual_data":False,"promotion_allowed":False,
            "universe":target_count,"screened":len(report),"shortlisted":sum(r["shortlisted"] for r in report),
            "model_reports":report,"cohort_comparison":comparison(root),
            "limitations":["small isolated synthetic price windows, no verified exchange calendars or live OHLCV",
                "toy fixed nonoverlapping historical chronology, not licensed ten-year data",
                "fixed fictional context, not actual filings/news/economics",
                "no full 4000-symbol real research SLA or external AI validation"]}
        write_json(root/"research-summary.json",result)
        return result
