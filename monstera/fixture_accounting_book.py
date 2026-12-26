"""Incremental chronological fictional accounting with cold fallback for corrections.

This cache is never durable source evidence. All inputs are existing typed Fill and
Action objects authorized by the existing fictional Ledger. The canonical event
journal remains authoritative and all existing caps remain in force.
"""
from decimal import Decimal as D, ROUND_DOWN, ROUND_UP
from .trader_risk import Lot, Pool
CENTS=D(".01")
UNIT=D(".00000001")

def fill_key(f):
    return (f.executed_at,f.direction=="reduce",f.ref)

class AccountingBook:
    def __init__(self,opening):
        self.opening=opening;self.cash=opening;self.peak=opening
        self.fees=D(0);self.realized=D(0);self.mark=D(0)
        self.lots={};self.per_strategy={};self.tail=None;self.count=0

    @classmethod
    def rebuild(cls,opening,confirmed,actions):
        return cls.rebuild_ordered(opening,sorted(confirmed,key=lambda x:fill_key(x[0])),actions)

    @classmethod
    def rebuild_ordered(cls,opening,ordered,actions):
        book=cls(opening)
        for f,ref in ordered:
            book.add(f,actions[ref])
        return book

    def add(self,f,a):
        """Chronological append; validate before mutating any book fields."""
        key=fill_key(f)
        if self.tail is not None and key<=self.tail:raise ValueError("nonchronological accounting append")
        i=a.intent;gross=f.quantity*f.price
        attribution=f"{f.strategy}:v{f.version}:{f.horizon.value}"
        gain=D(0)
        if f.direction=="increase":
            new_cash=self.cash-gross-f.fees
            if new_cash<0:raise ValueError("fixture cash deficit")
            risk=min(gross,(i.risk/i.value*gross).quantize(UNIT,rounding=ROUND_UP))
            if f.ref in self.lots:raise ValueError("duplicate fixture opening lot")
            lot_id=f.ref;new_lot={"quantity":f.quantity,"price":f.price,"basis":gross+f.fees,"risk":risk,"intent":i}
            new_mark=self.mark+gross
        else:
            lot_id=i.lot_id;lot=self.lots.get(lot_id)
            if lot is None or f.quantity>lot["quantity"]:raise ValueError("fixture reduction exceeds designated holding")
            original=lot["intent"]
            if (original.symbol,original.strategy,original.version,original.horizon)!=(f.symbol,f.strategy,f.version,f.horizon):raise ValueError("fixture reduction attribution mismatch")
            n=lot["quantity"]
            basis=lot["basis"] if f.quantity==n else (lot["basis"]*D(f.quantity)/n).quantize(CENTS,rounding=ROUND_DOWN)
            new_cash=self.cash+gross-f.fees;gain=gross-f.fees-basis
            remain=n-f.quantity
            new_lot={**lot,"quantity":remain,"basis":lot["basis"]-basis,"risk":(lot["risk"]*D(remain)/n).quantize(UNIT,rounding=ROUND_UP)} if remain else None
            new_mark=self.mark-lot["price"]*f.quantity
        # All fallible calculations are complete; committing these values cannot
        # mutate an earlier book receipt or source event.
        x=self.per_strategy.setdefault(attribution,{"fees":D(0),"realized":D(0)})
        x["fees"]+=f.fees;x["realized"]+=gain
        self.cash=new_cash;self.mark=new_mark;self.fees+=f.fees;self.realized+=gain
        if new_lot is None:del self.lots[lot_id]
        else:self.lots[lot_id]=new_lot
        self.peak=max(self.peak,self.cash+self.mark);self.tail=key;self.count+=1

    def snapshot(self):
        holdings=[];risk_lots=[];per_strategy={k:dict(v) for k,v in self.per_strategy.items()}
        for key,v in sorted(self.lots.items()):
            i=v["intent"];mark=v["quantity"]*v["price"];unrealized=mark-v["basis"]
            holdings.append({"lot_id":key,"symbol":i.symbol,"strategy":i.strategy,"version":i.version,"horizon":i.horizon,
                             "quantity":v["quantity"],"mark":mark,"basis":v["basis"],"unrealized":unrealized})
            x=per_strategy[f"{i.strategy}:v{i.version}:{i.horizon.value}"];x["unrealized"]=x.get("unrealized",D(0))+unrealized
            risk_lots.append(Lot(key,i.symbol,i.sector,i.group,i.strategy,i.version,i.horizon,mark,min(mark,v["risk"]),i.adv))
        pool=Pool(self.cash,self.peak,tuple(risk_lots))
        unrealized=sum((h["unrealized"] for h in holdings),D(0))
        if sum((h["mark"] for h in holdings),D(0))!=self.mark or pool.nav!=self.opening+self.realized+unrealized:
            raise ValueError("fixture NAV reconciliation failure")
        return {"cash":self.cash,"nav":pool.nav,"realized":self.realized,"unrealized":unrealized,"fees":self.fees,
                "holdings":holdings,"attribution":dict(sorted(per_strategy.items())),"pool":pool}
