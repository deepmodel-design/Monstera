"""Append-only actual manual record and independent synthetic paper archives.
No brokerage connectivity. No fund transfer or order functions."""
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal as D
from pathlib import Path
from .contracts import Horizon,aware,dec,digest,canonical
from .journal import Journal,GENESIS
from .replay import ReplayResult,Fill
import json,re
from collections import defaultdict

def rows(j):
    if not j.verify():raise ValueError("journal integrity failure")
    return tuple((s,k,json.loads(p),h) for s,k,p,h in j.db.execute("SELECT seq,kind,payload,hash FROM journal ORDER BY seq"))

def append(j,kind,payload,old):
    return j.append(kind,payload,expected_prev=old[-1][3] if old else GENESIS)

@dataclass(frozen=True,slots=True)
class ManualFill:
    reference:str
    isin:str
    symbol:str
    exchange:str
    horizon:Horizon
    side:str
    at:datetime
    qty:int
    price:D
    fees:D
    def __post_init__(self):
        aware(self.at);dec(self.price,positive=True);dec(self.fees,nonnegative=True)
        if not re.fullmatch(r"[A-Za-z0-9_.:-]{1,80}",self.reference):raise ValueError("unique reference required")
        if not re.fullmatch(r"IN[A-Z0-9]{10}",self.isin) or not re.fullmatch(r"[A-Z0-9&_.-]{1,30}",self.symbol):raise ValueError("valid ISIN and exchange symbol required")
        if self.exchange not in ("NSE","BSE") or not isinstance(self.horizon,Horizon) or self.side not in ("BUY","SELL"):raise ValueError("invalid cash equity fill")
        if type(self.qty)!=int or not 0<self.qty<=10**9:raise ValueError("positive whole quantity required")
        if self.at>datetime.now(timezone.utc):raise ValueError("actual fill cannot be future-dated")
        if self.side=="SELL" and self.fees>=self.price*self.qty:raise ValueError("sell fees exceed proceeds")
    @classmethod
    def parse(cls,x):
        if not isinstance(x,dict) or set(x)!=set(cls.__dataclass_fields__):raise ValueError("exact fill schema required")
        if not all(isinstance(x[k],str) for k in ("price","fees","at","horizon")):raise ValueError("decimal and timestamp strings required")
        return cls(**{**x,"price":D(x["price"]),"fees":D(x["fees"]),"at":datetime.fromisoformat(x["at"]),"horizon":Horizon(x["horizon"])})

def actual_snapshot(records):
    """FIFO basis including costs; no assumed actual cash or mark.
    Same ISIN can't migrate horizons while a position remains open."""
    active={};lots=defaultdict(list);realized=D(0);fees=D(0);details=[]
    for rec in records:
        if isinstance(rec,ManualFill):f=rec
        else:f=ManualFill.parse(rec)
        if f.isin in active and active[f.isin]!=f.horizon:raise ValueError("open holding cannot change time frame")
        key=f.isin;ls=lots[key];fees+=f.fees
        if f.side=="BUY":
            ls.append([f.qty,f.price+f.fees/f.qty,f.symbol,f.exchange,f.horizon]);active[key]=f.horizon
        else:
            if sum(l[0] for l in ls)<f.qty:raise ValueError("sell exceeds recorded holdings; import original purchases first")
            remain=f.qty;cost=D(0)
            while remain:
                n=min(remain,ls[0][0]);cost+=ls[0][1]*n;ls[0][0]-=n;remain-=n
                if not ls[0][0]:ls.pop(0)
            gain=f.qty*f.price-f.fees-cost;realized+=gain;details.append({"reference":f.reference,"realized_before_tax":gain})
            if not ls:active.pop(key,None)
    holdings=[]
    for isin,ls in sorted(lots.items()):
        if ls:
            q=sum(l[0] for l in ls);basis=sum(l[0]*l[1] for l in ls)
            holdings.append({"isin":isin,"symbol":ls[-1][2],"exchange":ls[-1][3],"horizon":ls[-1][4],"quantity":q,"cost_basis":basis,"average_cost":basis/q,"mark":None,"market_value":None})
    return {"holdings":holdings,"horizon_cost_basis":{h.value:sum((x["cost_basis"] for x in holdings if x["horizon"]==h),D(0)) for h in Horizon},"realized_before_tax":realized,"recorded_fees":fees,"realized_details":details,
            "cash":None,"nav":None,"notice":"User-recorded actual completed fills only. No broker reconciliation, market marks, cash balance or tax estimate."}

class ActualLedger:
    def __init__(self,path):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)
    def _load(self,j):
        old=rows(j);events=[];refs=set();voids=set()
        for _,kind,p,_ in old:
            if kind=="manual_fill":
                f=ManualFill.parse(p)
                if f.reference in refs:raise ValueError("duplicate reference in journal")
                refs.add(f.reference);events.append(f)
            elif kind=="void_record":
                ref=p["reference"]
                if ref not in refs or ref in voids:raise ValueError("invalid void record")
                voids.add(ref)
            else:raise ValueError("foreign journal type")
        active=sorted((f for f in events if f.reference not in voids),key=lambda f:(f.at,events.index(f)))
        snap=actual_snapshot(active)
        return old,events,refs,voids,active,snap
    def record(self,fill):
        j=Journal(self.path)
        try:
            old,events,refs,voids,active,_=self._load(j)
            if fill.reference in refs:raise ValueError("duplicate reference")
            # Earlier imported history is allowed; re-evaluate FIFO chronology and all subsequent records.
            actual_snapshot(sorted((*active,fill),key=lambda f:f.at))
            append(j,"manual_fill",fill,old)
        finally:j.close()
    def void(self,reference,reason):
        if not isinstance(reason,str) or not reason.strip() or len(reason)>250:raise ValueError("correction reason required")
        j=Journal(self.path)
        try:
            old,events,refs,voids,active,_=self._load(j)
            if reference not in refs or reference in voids:raise ValueError("missing/already void record")
            actual_snapshot(tuple(f for f in active if f.reference!=reference))
            append(j,"void_record",{"reference":reference,"reason":reason},old)
        finally:j.close()
    def snapshot(self):
        j=Journal(self.path)
        try:
            old,events,refs,voids,active,snap=self._load(j)
            return {**snap,"history":[{"seq":s,"kind":k,"payload":p,"hash":h} for s,k,p,h in old],"active_references":[f.reference for f in active]}
        finally:j.close()

class PaperArchive:
    """Persist only synthetic replay accounting; profile-specific sealed sequence."""
    def __init__(self,root,profile):
        if not re.fullmatch(r"[a-z][a-z0-9_]{1,39}",profile) or profile=="actual":raise ValueError("invalid profile")
        self.profile=profile;self.path=Path(root)/profile/"paper.sqlite3";self.path.parent.mkdir(parents=True,exist_ok=True)
    def append_result(self,result:ReplayResult):
        if self.profile!=result.profile:raise ValueError("foreign profile")
        j=Journal(self.path)
        try:
            old=rows(j);key=digest(result)
            if any(k!="synthetic_replay" or p["profile"]!=self.profile for _,k,p,_ in old):raise ValueError("foreign paper archive")
            if any(p["id"]==key for _,_,p,_ in old):return key
            # Full journal history, not just summary; never mix with actual.
            append(j,"synthetic_replay",{"id":key,"profile":self.profile,"horizon":result.horizon,"result":result},old)
            return key
        finally:j.close()
    def history(self):
        j=Journal(self.path)
        try:
            data=rows(j)
            if any(k!="synthetic_replay" or p["profile"]!=self.profile for _,k,p,_ in data):raise ValueError("foreign paper archive")
            return tuple(p for _,_,p,_ in data)
        finally:j.close()
