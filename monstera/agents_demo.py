"""Run different competitors over identical fictional raw inputs, not backtest results."""
from datetime import datetime,date,time,timedelta,timezone
from decimal import Decimal as D
from dataclasses import replace
from tempfile import TemporaryDirectory
from .contracts import *
from .access import Rights,Use
from .models import *
from .agents import Inputs,run_profile
from .profiles import LeagueConfig,presets
from .state import ProfileState
from .decision import Liquidity,Cost
from .feed import Candle
from .universe import IST
from .evidence_demo import fixture,s,I
from .evidence import Financial,Fact,Metric,Scope,Period,Unit
NOW=datetime(2026,11,23,10,30,tzinfo=IST)
def ev(at,available,tag):
    return Evidence("Synthetic "+tag,"fixture:"+tag,at,available,available,digest([tag,at,available]),"fixture",True)

def history(h: Horizon,market=False, pattern="up"):
    spec=SPECS[h]; n={Horizon.INTRADAY:850,Horizon.SWING:160,Horizon.SHORT:600,Horizon.LONG:2500}[h]
    times=[]
    if spec.minutes:
        d=NOW.date();end=NOW
        while len(times)<n:
            if d.weekday()<5:
                o=datetime.combine(d,time(9,15),IST)
                for j in reversed(range(75)):
                    start=o+timedelta(minutes=5*j)
                    if start+timedelta(minutes=5)<=end:times.append(start)
                    if len(times)==n:break
            d-=timedelta(days=1)
    else:
        d=NOW.date()-timedelta(days=1)
        while len(times)<n:
            if d.weekday()<5:times.append(datetime.combine(d,time(9,15),IST))
            d-=timedelta(days=1)
    times=tuple(reversed(times));rows=[]
    # Start at different prices to keep final prices near ₹100, with fixed
    # deterministic trend and oscillation. NOT optimized to resemble real markets.
    base=D("100")
    step=D(".0008") if market else D(".0015")
    if spec.minutes:step=D(".0004") if market else D(".0008")
    if pattern=="down":step=-step
    if pattern=="side":step=D(0)
    if pattern=="volatile":step=D(0)
    prices=[base]
    for j in range(1,n):
        noise=D("0.0006")*D((j%7)-3)+D("0.00008")*D((j//37)%9-4)
        if pattern=="volatile": noise=D(".04") if j%2 else D("-.04")
        prices.append(prices[-1]*(1+step+noise))
    scale=D(100)/prices[-1];prices=[x*scale for x in prices]
    for j,(at,close) in enumerate(zip(times,prices)):
        o=prices[max(j-1,0)];range_=D(".002") if spec.minutes else D(".005")
        hi=max(o,close)*(1+range_);lo=min(o,close)*(1-range_)
        available=at+timedelta(minutes=spec.minutes) if spec.minutes else at.replace(hour=15,minute=30)
        rows.append(Candle("INE000B01001" if market else I,"NSE",at,o,hi,lo,close,100000+j%10*1000,ev(at,available,"synthetic_market" if market else "synthetic_stock")))
    return PriceHistory(tuple(rows),times,spec.minutes,True)

def inputs(h:Horizon,pattern="up"):
    a=history(h,False,pattern);b=history(h,True,pattern)
    st=fixture()
    annual=Financial(s("financial_issuer","year_2026","2026-05-20T10:00:00"),I,Scope.CONSOLIDATED,Period.YEAR,date(2025,4,1),date(2026,3,31),(Fact(Metric.EPS,D("10"),Unit.PER_SHARE),))
    st=st.append(annual)
    inst=Instrument(I,"FICTIONAL","NSE","Synthetic non-financial","EQ",NOW,True,True,True,frozenset(),True)
    q=Quote(I,"NSE",D("100"),D("99.95"),D("100.05"),NOW,ev(NOW,NOW,"quote"))
    return Inputs(inst,q,a,b,st,NOW,h,date(2026,7,1),date(2026,9,30),date(2025,4,1),date(2026,3,31),
                  "nonfinancial",ev(NOW,NOW,"fixture_coverage"),Liquidity(I,NOW,D(70000000),D(70000000),6,True),Cost(D(".5"),D(".2"),D(10),True),dict(st.rights))

def conf():
    return LeagueConfig(presets(),D(1000000),NOW,time_allocations=tuple((h,D(".25")) for h in Horizon),
                        enabled_paper_horizons=frozenset(Horizon),limits_confirmed=True,kill_switch=False)

def run():
    c=conf();runs=[]
    with TemporaryDirectory() as d:
        for h in Horizon:
            inp=inputs(h)
            for p in c.profiles:
                if p.passive:continue
                # Separate state per profile, all equal synthetic capital.
                state=ProfileState(d,c,p.id)
                try:runs.append(run_profile(state,inp))
                finally:state.close()
    return {"notice":"SYNTHETIC workflow, no forecast validation, no trading, no actual market coverage. Vidura benchmark calculations in Module 5.",
            "readiness":"NOT_READY","runs":runs}
