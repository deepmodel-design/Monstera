"""Independent synthetic numerical baselines. No trained live model or calibrated odds."""
from dataclasses import dataclass
from enum import StrEnum
from decimal import Decimal as D
from datetime import datetime
from statistics import mean,pstdev
from .contracts import Horizon,aware,dec,digest,Evidence
from .feed import Candle
from .universe import IST
from .access import Rights,Use
from .profiles import Profile

class Regime(StrEnum):
    UP="uptrend"
    DOWN="downtrend"
    SIDE="sideways"
    VOLATILE="volatile"

@dataclass(frozen=True,slots=True)
class HorizonSpec:
    bars:int
    minutes:int|None
    duration_sessions:int
SPECS={
 Horizon.INTRADAY:HorizonSpec(6,5,1),
 Horizon.SWING:HorizonSpec(10,None,10),
 Horizon.SHORT:HorizonSpec(42,None,42),
 Horizon.LONG:HorizonSpec(252,None,252)
}
@dataclass(frozen=True,slots=True)
class PriceHistory:
    candles:tuple[Candle,...]
    expected_times:tuple[datetime,...]
    interval_minutes:int|None
    # Verified calendar/session schedule must come from the exchange adapter in integration.
    fixture_coverage_verified:bool=False
    def __post_init__(self):
        if not isinstance(self.candles,tuple) or not isinstance(self.expected_times,tuple) or not self.candles:raise ValueError("immutable history")
        if type(self.fixture_coverage_verified)!=bool:raise ValueError("coverage")
        if self.interval_minutes is not None and (type(self.interval_minutes)!=int or self.interval_minutes<=0):raise ValueError("interval")
        if tuple(c.at for c in self.candles)!=self.expected_times:raise ValueError("missing/duplicate expected bars")
        if any(a>=b for a,b in zip(self.expected_times,self.expected_times[1:])):raise ValueError("time order")
        if len({(c.isin,c.exchange) for c in self.candles})!=1:raise ValueError("mixed instruments")
        for c in self.candles:
            aware(c.at)
            if c.evidence.observed_at!=c.at:raise ValueError("bar evidence time mismatch")
            if c.evidence.available_at<=c.at:raise ValueError("bar not completed")
            if self.interval_minutes is not None and (c.evidence.available_at-c.at).total_seconds()<60*self.interval_minutes:raise ValueError("unfinished intraday bar")
    def asof(self,cutoff,rights):
        aware(cutoff)
        if not self.fixture_coverage_verified:raise ValueError("coverage unverified")
        out=[]
        for c in self.candles:
            if c.at>cutoff or c.evidence.available_at>cutoff:break
            if not c.evidence.synthetic:raise PermissionError("fixture only")
            r=rights.get(c.evidence.rights_id)
            if not r or r.id!=c.evidence.rights_id or r.provider!="synthetic" or not all(r.allows(u) for u in (Use.RESEARCH,Use.PAPER)):raise PermissionError("rights missing")
            out.append(c)
        return tuple(out)

@dataclass(frozen=True,slots=True)
class Features:
    momentum5:D
    momentum20:D
    relative20:D
    volatility:D
    atr:D
    volume_ratio:D
    regime:Regime
    at:datetime

def regime(bars,minutes=None):
    if len(bars)<21:raise ValueError("regime history <21")
    a=bars[-21:]; r=[b.close/c.close-1 for c,b in zip(a,a[1:])]
    vol=pstdev(r); mom=a[-1].close/a[0].close-1
    v=D(".003") if minutes else D(".025"); trend=D(".004") if minutes else D(".03")
    if vol>=v:return Regime.VOLATILE
    if mom>=trend:return Regime.UP
    if mom<=-trend:return Regime.DOWN
    return Regime.SIDE

def features(stock,market,minutes=None):
    if len(stock)<21 or len(market)<21:raise ValueError("minimum 21 bars")
    a=stock[-21:]; b=market[-21:]
    if tuple(x.at for x in a)!=tuple(x.at for x in b):raise ValueError("market calendar mismatch")
    r=[y.close/x.close-1 for x,y in zip(a,a[1:])]
    ranges=[max(y.high-y.low,abs(y.high-x.close),abs(y.low-x.close)) for x,y in zip(a,a[1:])]
    avg=mean(x.volume for x in a[:-1])
    if avg<=0:raise ValueError("zero volume baseline")
    m=a[-1].close/a[0].close-1
    return Features(a[-1].close/a[-6].close-1,m,m-(b[-1].close/b[0].close-1),pstdev(r),
                    mean(ranges),D(a[-1].volume)/D(str(avg)),regime(b,minutes),a[-1].at)

# Distinct score coefficients; intentionally heuristic, never calibrated probability.
def score(profile:str,f:Features):
    m=f.momentum20;s=f.momentum5;r=f.relative20;v=f.volatility
    if profile=="bheema":return D(".45")*m+D(".35")*s+D(".20")*r+D(".01")*(min(f.volume_ratio,D(3))-1)
    if profile=="arjuna":return D(".65")*m+D(".35")*r
    if profile=="bhisma":return D(".4")*m+D(".3")*r-D("2")*v
    if profile=="yudhishtir":return D(".25")*m+D(".15")*r-D("4")*v
    raise ValueError("no active baseline for profile")

@dataclass(frozen=True,slots=True)
class Baseline:
    profile:str
    horizon:Horizon
    model_id:str
    intercept:D
    slope:D
    samples:int
    trained_until:datetime
    label_ends:tuple[datetime,...]
    last_train_feature:datetime
    data_hash:str
    def predict(self,profile:Profile,horizon:Horizon,f:Features):
        if profile.id!=self.profile or horizon!=self.horizon or self.model_id!=profile.model_namespace("ridge_v1_"+horizon.value) or f.at<=self.trained_until:
            raise ValueError("wrong model or non-forward forecast")
        return self.intercept+self.slope*score(profile.id,f)

def fit(profile:Profile,horizon:Horizon,stock:PriceHistory,market:PriceHistory,cutoff,rights,min_samples=8):
    if profile.passive:raise ValueError("benchmark cannot train active models")
    if type(min_samples)!=int or min_samples<8:raise ValueError("minimum training observations is eight")
    spec=SPECS[horizon]
    if stock.interval_minutes!=spec.minutes or market.interval_minutes!=spec.minutes:raise ValueError("wrong horizon interval")
    a=stock.asof(cutoff,rights);b=market.asof(cutoff,rights)
    if tuple(x.at for x in a)!=tuple(x.at for x in b):raise ValueError("unaligned raw histories")
    n=len(a);xs=[];ys=[];ends=[];starts=[]
    # Fixed stride labels do not overlap; strict final label before latest forecast bar.
    for i in range(20,n-spec.bars-1,spec.bars):
        end=i+spec.bars
        if spec.minutes and a[i].at.astimezone(IST).date()!=a[end].at.astimezone(IST).date():continue
        if a[end].evidence.available_at>=a[-1].at:continue
        f=features(a[i-20:i+1],b[i-20:i+1],spec.minutes)
        xs.append(score(profile.id,f));ys.append(a[end].close/a[i].close-1);ends.append(a[end].evidence.available_at);starts.append(a[i].at)
    if len(xs)<min_samples:raise ValueError("insufficient nonoverlapping matured labels")
    xbar=mean(xs);ybar=mean(ys)
    # Ridge alpha fixed pre-test; no tuning on unseen outcomes.
    alpha=D(".001")
    coef=sum((x-xbar)*(y-ybar) for x,y in zip(xs,ys))/(sum((x-xbar)**2 for x in xs)+alpha)
    return Baseline(profile.id,horizon,profile.model_namespace("ridge_v1_"+horizon.value),ybar-coef*xbar,coef,len(xs),ends[-1],tuple(ends),starts[-1],
                    digest((profile.id,horizon,tuple(xs),tuple(ys),tuple(ends))))
