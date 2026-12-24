"""Deterministic fictional session stream for operational paper-runner QA.
Never represents actual market dates, securities, events or provider connection.
"""
from dataclasses import dataclass,replace
from datetime import datetime,date,time,timedelta
from decimal import Decimal as D
from functools import lru_cache
from .contracts import Horizon,Instrument,Quote,digest
from .agents_demo import NOW,history,inputs,ev
from .models import PriceHistory,SPECS
from .feed import Candle
from .decision import Liquidity
from .evidence import EvidenceStore,Financial,Document,record_id
from .universe import IST

ORIGIN=NOW.replace(hour=9,minute=14)
ISINS={h:"INE000F0100"+str(i+1) for i,h in enumerate(Horizon)}
SYMBOLS={h:"FIXTURE_"+h.value.upper() for h in Horizon}
SECTORS={h:"Fictional "+h.value for h in Horizon}

def session_day(index):
    if type(index)!=int or index<1:raise ValueError("positive fixture session index")
    d=ORIGIN.date();n=1
    while n<index:
        d+=timedelta(days=1)
        if d.weekday()<5:n+=1
    return d

@lru_cache(maxsize=8)
def _base(h,market):
    a=history(h,market);rows=tuple(x for x in a.candles if x.at<ORIGIN)
    if not market:rows=tuple(replace(x,isin=ISINS[h],evidence=ev(x.at,x.evidence.available_at,"base_"+h.value)) for x in rows)
    return rows

@lru_cache(maxsize=4)
def _store(h):
    source=inputs(h).store;out=[];ids={}
    for x in source.records:
        s=x.stamp
        if s.supersedes:s=replace(s,supersedes=ids[s.supersedes])
        if isinstance(x,Financial):y=replace(x,stamp=s,isin=ISINS[h])
        elif isinstance(x,Document):y=replace(x,stamp=s,entity_ids=tuple(ISINS[h] if i=="INE000A01001" else i for i in x.entity_ids))
        else:y=replace(x,stamp=s)
        ids[record_id(x)]=record_id(y);out.append(y)
    return EvidenceStore(tuple(source.sources.values()),tuple(source.rights.values()),tuple(out))

def _path(h,index,market=False):
    rows=list(_base(h,market));spec=SPECS[h]
    for i in range(1,index+1):
        d=session_day(i);n=75 if spec.minutes else 1
        for j in range(n):
            at=datetime.combine(d,time(9,15),IST)+timedelta(minutes=5*j)
            o=rows[-1].close
            # Stable independent returns, deliberate reversals, no optimized parameter.
            step=(D(".00065") if spec.minutes else D(".0020"))*(1 if (i//7)%3!=2 else -1)
            if market:step*=D(".55")
            noise=D(".00012")*D((i*5+j*3)%11-5)
            close=o*(1+step+noise)
            band=D(".0014") if spec.minutes else D(".004")
            end=at+timedelta(minutes=5) if spec.minutes else at.replace(hour=15,minute=30)
            rows.append(Candle("INE000B01001" if market else ISINS[h],"NSE",at,o,max(o,close)*(1+band),min(o,close)*(1-band),close,1000000,ev(at,end,"runner_market" if market else "runner_"+h.value)))
    return tuple(rows)

@dataclass(frozen=True,slots=True)
class Frame:
    cycle:int
    day:date
    stock:tuple
    market:tuple
    raw_hash:str
    @property
    def open(self):return datetime.combine(self.day,time(9,15),IST)
    @property
    def close(self):return datetime.combine(self.day,time(15,30),IST)
    def bars(self,h):
        return tuple(x for x in dict(self.stock)[h] if x.at.astimezone(IST).date()==self.day)
    def at(self,h,cutoff):
        """Engine receives only bars that were completed at the fixture cutoff."""
        def completed(rows):
            a=tuple(x for x in rows if x.evidence.available_at<=cutoff)
            return PriceHistory(a,tuple(x.at for x in a),SPECS[h].minutes,True)
        a=completed(dict(self.stock)[h]);b=completed(dict(self.market)[h]);st=_store(h)
        last=a.candles[-1].close
        q=Quote(ISINS[h],"NSE",last,last*D(".9995"),last*D("1.0005"),cutoff,ev(cutoff,cutoff,"runner_quote_"+h.value))
        inst=Instrument(ISINS[h],SYMBOLS[h],"NSE",SECTORS[h],"EQ",cutoff,True,True,True,frozenset(),True)
        base=inputs(h)
        return replace(base,instrument=inst,quote=q,stock=a,market=b,store=st,cutoff=cutoff,
             coverage=ev(cutoff,cutoff,"runner_coverage_"+h.value),liquidity=Liquidity(inst.isin,cutoff,D(70000000),D(80000000),6,True),rights=dict(st.rights))

def frame(index):
    a=tuple((h,_path(h,index)) for h in Horizon);b=tuple((h,_path(h,index,True)) for h in Horizon)
    # Each profile operates on immutable identical raw histories, not another profile's work.
    key=digest((index,a,b,tuple((h,tuple(record_id(x) for x in _store(h).records)) for h in Horizon)))
    return Frame(index,session_day(index),a,b,key)
