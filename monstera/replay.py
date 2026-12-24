"""Offline chronological counterfactual accounting. No broker or connectivity.
Synthetic only until transport, completeness and rights are independently verified.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, date
from decimal import Decimal as D
from enum import StrEnum
from math import floor
from .contracts import Horizon, Evidence, aware, dec, digest
from .profiles import Profile
from .feed import Candle
from .universe import IST
from .models import SPECS

class Exit(StrEnum):
    STOP="stop"; TARGET="target"; TIME="timeout"; END="end"; DELIST="delist"

@dataclass(frozen=True,slots=True)
class Charges:
    start:date
    end:date
    brokerage:D
    statutory_buy:D
    statutory_sell:D
    exchange:D
    gst:D
    stamp:D
    demat:D
    slippage:D
    half_spread:D
    intraday_tax:D
    short_tax:D
    long_tax:D
    long_days:int
    dividend_tax:D
    synthetic:bool=True
    def __post_init__(self):
        if self.start>self.end or type(self.long_days)!=int or self.long_days<1 or self.synthetic is not True:
            raise ValueError("dated synthetic schedule required")
        for name in ("brokerage","statutory_buy","statutory_sell","exchange","gst","stamp","demat","slippage","half_spread","intraday_tax","short_tax","long_tax","dividend_tax"):
            v=getattr(self,name);dec(v,nonnegative=True)
            if name not in ("demat",) and v>=1:raise ValueError("rate must be <1")
        if self.slippage+self.half_spread>=1:raise ValueError("invalid friction")
    def fee(self,notional,buy,intraday):
        # Brokerage & exchange service charge inclusive of GST; separate statutory taxes.
        return (notional*(self.brokerage+self.exchange)*(1+self.gst)
            +notional*(self.statutory_buy+self.stamp if buy else self.statutory_sell)
            +(self.demat if not buy and not intraday else D(0)))
    def tax(self,gain,days,intraday):
        # Conservative illustrative gross positive realized-gain tax; no loss setoff/exemption.
        return max(D(0),gain)*(self.intraday_tax if intraday else self.long_tax if days>=self.long_days else self.short_tax)

@dataclass(frozen=True,slots=True)
class Eligibility:
    isin:str
    at:datetime
    eligible:bool
    median_value:D
    adv:D
    sector:str
    evidence:Evidence
    def __post_init__(self):
        aware(self.at);dec(self.median_value,nonnegative=True);dec(self.adv,nonnegative=True)
        if type(self.eligible)!=bool or not self.isin or not self.sector or self.evidence.available_at>self.at:raise ValueError("invalid eligibility snapshot")
@dataclass(frozen=True,slots=True)
class Signal:
    profile:str
    isin:str
    horizon:Horizon
    at:datetime
    expires:datetime
    entry_max:D
    stop:D
    target:D
    score:D
    model_id:str
    evidence:tuple[Evidence,...]
    eligibility:Eligibility
    entry_min:D|None=None
    quantity_cap:int|None=None
    def __post_init__(self):
        aware(self.at);aware(self.expires)
        for v in (self.entry_max,self.stop,self.target):dec(v,positive=True)
        dec(self.score)
        if self.expires<=self.at or not self.stop<self.entry_max<self.target or not self.model_id.startswith(self.profile+":"):raise ValueError("invalid signal")
        if self.entry_min is not None:
            dec(self.entry_min,positive=True)
            if not self.stop<self.entry_min<=self.entry_max:raise ValueError("entry minimum")
        if self.quantity_cap is not None and (type(self.quantity_cap)!=int or self.quantity_cap<=0):raise ValueError("invalid quantity cap")
        if not self.evidence or not isinstance(self.evidence,tuple) or any(not e.synthetic or not e.usable_at(self.at) for e in self.evidence):raise ValueError("future/unverified signal evidence")
        if self.eligibility.isin!=self.isin or self.eligibility.at!=self.at or not self.eligibility.evidence.synthetic:raise ValueError("point-in-time eligibility required")

@dataclass(frozen=True,slots=True)
class CorporateAction:
    isin:str
    at:datetime
    kind:str
    value:D
    evidence:Evidence
    def __post_init__(self):
        aware(self.at);dec(self.value,nonnegative=True)
        if self.kind not in ("split","bonus","dividend","delist") or self.kind in ("split","bonus") and self.value<=0:raise ValueError("unsupported action")
        if not self.evidence.synthetic or not self.evidence.usable_at(self.at):raise ValueError("action not known at effective time")

@dataclass(frozen=True,slots=True)
class Tape:
    bars:tuple[Candle,...]
    expected:tuple[datetime,...]
    actions:tuple[CorporateAction,...]=()
    coverage_verified:bool=False
    def __post_init__(self):
        if not self.coverage_verified or not self.bars or tuple(b.at for b in self.bars)!=self.expected:raise ValueError("incomplete schedule")
        if any(a>=b for a,b in zip(self.expected,self.expected[1:])):raise ValueError("unordered tape")
        if len({(b.isin,b.exchange) for b in self.bars})!=1:raise ValueError("mixed identity")
        if any(not b.evidence.synthetic or b.evidence.observed_at!=b.at or b.evidence.available_at<=b.at for b in self.bars):raise ValueError("invalid bar evidence")
        if any(a.evidence.available_at>b.at for a,b in zip(self.bars,self.bars[1:])):raise ValueError("bar overlaps next open")
        if any(a.isin!=self.bars[0].isin or a.at not in self.expected for a in self.actions):raise ValueError("action identity/time mismatch")
        if len({(a.at,a.kind) for a in self.actions})!=len(self.actions):raise ValueError("duplicate corporate action")
        if any(b.volume<=0 and not any(a.kind=="delist" and a.at==b.at for a in self.actions) for b in self.bars):raise ValueError("zero-volume execution data requires dedicated halt adapter")
        if any(a.kind=="delist" and a.at!=self.expected[-1] for a in self.actions):raise ValueError("delisting must terminate tape")
    @property
    def isin(self):return self.bars[0].isin

@dataclass(frozen=True,slots=True)
class Fill:
    isin:str
    profile:str
    horizon:Horizon
    signal_at:datetime
    entered:datetime
    exited:datetime
    entry:D
    exit:D
    original_qty:int
    exit_qty:int
    reason:Exit
    costs:D
    taxes:D
    dividends:D
    pnl:D
    score:D
@dataclass(frozen=True,slots=True)
class Mark:
    at:datetime
    equity:D
    cash:D
    drawdown:D
@dataclass(frozen=True,slots=True)
class ReplayResult:
    profile:str
    horizon:Horizon
    start:datetime
    end:datetime
    initial:D
    terminal:D
    fills:tuple[Fill,...]
    marks:tuple[Mark,...]
    rejections:tuple[tuple[datetime,str],...]
    cost:D
    tax:D
    max_drawdown:D
    data_hash:str
    @property
    def net_return(self):return self.terminal/self.initial-1

@dataclass
class _Position:
    signal:Signal
    at:datetime
    entry:D
    qty:int
    orig_qty:int
    basis:D
    fee:D
    stop:D
    target:D
    bars:int=0
    div:D=D(0)
    dividend_tax:D=D(0)

def _schedule(schedules,t):
    rs=[s for s in schedules if s.start<=t.astimezone(IST).date()<=s.end]
    if len(rs)!=1:raise ValueError("missing/overlapping cost schedule at "+str(t))
    return rs[0]

def replay(profile:Profile,horizon:Horizon,tapes:tuple[Tape,...],signals:tuple[Signal,...],capital:D,start:datetime,end:datetime,schedules:tuple[Charges,...],delay:timedelta,median_floor=D("50000000"),adv_cap=D(".01")):
    """One standalone profile/horizon sleeve. Uses strictly next open after signal + delay.
    Multi-security long-only, no partial fills; a cash ledger and marked exposure.
    Delist recovery must be supplied as synthetic action. Unknown terminal coverage rejects.
    """
    aware(start);aware(end);dec(capital,positive=True);dec(median_floor,positive=True);dec(adv_cap,positive=True)
    if profile.passive or end<=start or delay<timedelta(0) or adv_cap>D(".01"):raise ValueError("invalid replay policy")
    if not tapes or len({t.isin for t in tapes})!=len(tapes):raise ValueError("unique tapes required")
    opens={};actions={};byid={t.isin:t for t in tapes}
    for t in tapes:
        rows=[b for b in t.bars if start<=b.at<=end]
        if not rows:raise ValueError("empty tape coverage")
        if rows[0].at!=start:raise ValueError("universe start mismatch")
        if rows[-1].at!=end and not any(a.kind=="delist" and a.at==rows[-1].at for a in t.actions):
            raise ValueError("unresolved missing terminal data")
        for b in rows:opens.setdefault(b.at,{})[b.isin]=b
        for a in t.actions:
            if start<=a.at<=end:actions.setdefault((a.at,a.isin),[]).append(a)
    calendar=tuple(sorted(opens))
    for t in tapes:
        times=tuple(b.at for b in t.bars if start<=b.at<=end)
        if times!=calendar[:len(times)]:raise ValueError("calendar gap or unaligned bar")
    if any(s.profile!=profile.id or s.horizon!=horizon or s.isin not in byid or not start<=s.at<end for s in signals):raise ValueError("foreign signal")
    if len({(s.isin,s.at) for s in signals})!=len(signals):raise ValueError("duplicate signals")
    pending=sorted(signals,key=lambda s:(s.at,-s.score,s.isin));queue=[];cash=capital;pos={};prices={};fills=[];marks=[];reject=[]
    peak=capital;worst_dd=D(0);daybase=weekbase=capital;day=week=None;ddlock=daylock=weeklock=False;total_cost=total_tax=D(0)
    intraday=horizon==Horizon.INTRADAY;lim=profile.limits;last_equity=capital
    def close(i,at,ref,reason):
        nonlocal cash,total_cost,total_tax
        p=pos.pop(i);sched=_schedule(schedules,at);price=ref*(1-sched.slippage-sched.half_spread) if reason!=Exit.DELIST else ref
        gross=price*p.qty;fee=sched.fee(gross,False,intraday);gain=gross-fee-p.basis-p.fee
        tax=sched.tax(gain,(at.astimezone(IST).date()-p.at.astimezone(IST).date()).days,intraday)
        cash+=gross-fee-tax;total_cost+=fee;total_tax+=tax
        fills.append(Fill(i,profile.id,horizon,p.signal.at,p.at,at,p.entry,price,p.orig_qty,p.qty,reason,p.fee+fee,tax+p.dividend_tax,p.div,gain-tax+p.div-p.dividend_tax,p.signal.score))
    for at,rows in sorted(opens.items()):
        d=at.astimezone(IST).date(); w=d.isocalendar()[:2]
        if d!=day:day=d;daybase=last_equity;daylock=False
        if w!=week:week=w;weekbase=last_equity;weeklock=False
        # Use open, not unseen close/high/low, for pre-entry marks and liquidity sizing.
        for i,b in rows.items():prices[i]=b.open
        for i in sorted(rows):
            for a in sorted(actions.get((at,i),()),key=lambda a:{"split":0,"bonus":0,"dividend":1,"delist":2}[a.kind]):
                if i not in pos:continue
                p=pos[i]
                if a.kind in ("split","bonus"):
                    q=D(p.qty)*a.value
                    if q!=q.to_integral_value():raise ValueError("fractional entitlement requires verified cash-in-lieu")
                    p.qty=int(q);p.stop/=a.value;p.target/=a.value
                elif a.kind=="dividend":
                    gross=a.value*p.qty;tax=gross*_schedule(schedules,at).dividend_tax
                    cash+=gross-tax;total_tax+=tax;p.div+=gross;p.dividend_tax+=tax
                else:close(i,at,a.value,Exit.DELIST)
        # Close overnight positions on open gaps before considering new hypothetical entries.
        for i in sorted(set(pos)&set(rows)):
            p=pos[i];b=rows[i]
            if intraday and p.at.astimezone(IST).date()!=d:raise ValueError("intraday carry forbidden")
            if b.open<=p.stop:close(i,at,b.open,Exit.STOP)
            elif b.open>=p.target:close(i,at,p.target,Exit.TARGET)
        equity=cash+sum(prices[i]*p.qty for i,p in pos.items())
        peak=max(peak,equity);worst_dd=max(worst_dd,1-equity/peak)
        ddlock|=equity<=peak*(1-lim.drawdown);daylock|=equity<=daybase*(1-lim.daily_loss);weeklock|=equity<=weekbase*(1-lim.weekly_loss)
        while pending and pending[0].at<at:queue.append(pending.pop(0))
        for s in sorted(queue[:],key=lambda s:(-s.score,s.isin,s.at)):
            if at<=s.at+delay:continue
            if at>=s.expires or (intraday and s.at.astimezone(IST).date()!=d):
                queue.remove(s);reject.append((at,"expired"));continue
            if s.isin not in rows:continue
            queue.remove(s);i=s.isin;b=rows[i];e=s.eligibility
            if (intraday and at.astimezone(IST).time()>=datetime.strptime("15:25","%H:%M").time()) or at==end or ddlock or daylock or weeklock or i in pos or len(pos)>=lim.max_positions or any(a.kind in ("delist","split","bonus") for a in actions.get((at,i),())):
                reject.append((at,"risk/position/delisting veto"));continue
            if (any(a.kind in ("split","bonus","delist") and s.at<a.at<=at for a in byid[i].actions) or not e.eligible) or e.median_value<median_floor or e.adv<=0 :
                reject.append((at,"eligibility veto"));continue
            sched=_schedule(schedules,at);p=b.open*(1+sched.slippage+sched.half_spread)
            if not s.stop<p<=s.entry_max or s.entry_min is not None and p<s.entry_min:
                reject.append((at,"entry range/gap veto"));continue
            equity=cash+sum(prices[k]*x.qty for k,x in pos.items())
            sector_used=sum(max(prices[k],x.basis/x.qty)*x.qty for k,x in pos.items() if x.signal.eligibility.sector==e.sector)
            openrisk=sum(max(D(0),prices[k]-x.stop*D(".98"))*x.qty for k,x in pos.items())
            stress=p-s.stop*D(".98")*(1-sched.slippage-sched.half_spread)+sched.fee(p,True,intraday)+sched.fee(p,False,True)
            max_risk=min(equity*lim.risk_trade,max(D(0),equity*lim.open_risk-openrisk))
            q=max(0,min(floor((cash-sched.demat)/(p+sched.fee(p,True,intraday))),floor(equity*lim.stock_cap/p),
                floor((equity*lim.sector_cap-sector_used)/p),floor((max_risk-(D(0) if intraday else sched.demat))/stress),floor(e.adv*adv_cap/p)))
            if s.quantity_cap is not None:q=min(q,s.quantity_cap)
            # Strictly less than threshold; no same-bar volume used for size.
            if q*p>=e.adv*adv_cap:q-=1
            if q<=0:reject.append((at,"zero risk/cash/liquidity size"));continue
            cost=p*q;fee=sched.fee(cost,True,intraday)
            if cost+fee>cash:raise ArithmeticError("negative cash")
            cash-=cost+fee;total_cost+=fee;pos[i]=_Position(s,at,p,q,q,cost,fee,s.stop,s.target)
        for i in sorted(set(pos)&set(rows)):
            p=pos[i];b=rows[i];p.bars+=1
            # A bar touching both stop and target uses the adverse stop-first convention.
            if b.low<=p.stop:close(i,b.evidence.available_at,p.stop,Exit.STOP)
            elif b.high>=p.target:close(i,b.evidence.available_at,p.target,Exit.TARGET)
            elif p.bars>=SPECS[horizon].bars or (intraday and b.at.astimezone(IST).time()>=datetime.strptime("15:25","%H:%M").time()):
                close(i,b.evidence.available_at,b.close,Exit.TIME)
            elif at==end:close(i,b.evidence.available_at,b.close,Exit.END)
        for i,b in rows.items():prices[i]=b.close
        equity=cash+sum(prices[i]*p.qty for i,p in pos.items());peak=max(peak,equity)
        dd=1-equity/peak;worst_dd=max(worst_dd,dd)
        ddlock|=dd>=lim.drawdown;daylock|=equity<=daybase*(1-lim.daily_loss);weeklock|=equity<=weekbase*(1-lim.weekly_loss)
        marks.append(Mark(max(b.evidence.available_at for b in rows.values()),equity,cash,dd));last_equity=equity
    if pos:raise ValueError("unresolved positions")
    return ReplayResult(profile.id,horizon,start,end,capital,cash,tuple(fills),tuple(marks),tuple(reject),total_cost,total_tax,worst_dd,digest((tapes,signals,schedules,start,end,delay.total_seconds())))
