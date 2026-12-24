"""Offline Kite-shaped fixtures, typed timestamps and subscription management.
No HTTP requests, real credentials, tokens or websocket connection.
"""
from dataclasses import dataclass
from copy import deepcopy
from decimal import Decimal as D
from datetime import datetime
from urllib.parse import urlencode
from .contracts import Evidence, Quote, aware, dec, digest
from .access import ReadOnlyPolicy,Rights,Use
from .universe import IST,Universe,EligibleRow,known

MAX_SOCKET=3000
MAX_SOCKETS=3

@dataclass(frozen=True,slots=True)
class SubscriptionPlan:
    shards:tuple[tuple[tuple[str,int],...],...]
    excluded:tuple[tuple[str,int],...]
    @property
    def complete(self):return not self.excluded

def plan_subscriptions(rows:tuple[EligibleRow,...],per_socket=MAX_SOCKET,sockets=MAX_SOCKETS):
    if not 1<=per_socket<=MAX_SOCKET or not 1<=sockets<=MAX_SOCKETS:raise ValueError("Kite capacity exceeded")
    if any(r.issues or r.instrument.restrictions or not r.instrument.eligibility_verified or not r.instrument.liquid for r in rows):raise ValueError("cannot subscribe excluded record")
    if len({r.instrument.isin for r in rows})!=len(rows):raise ValueError("duplicate ISIN")
    tokens=tuple((r.instrument.exchange,r.token) for r in sorted(rows,key=lambda r:(r.instrument.exchange,r.token)))
    if len({t for _,t in tokens})!=len(tokens):raise ValueError("Kite token collision")
    cap=per_socket*sockets
    return SubscriptionPlan(tuple(tokens[i:i+per_socket] for i in range(0,min(len(tokens),cap),per_socket)),tokens[cap:])

def parse_kite_time(value):
    if not isinstance(value,str):raise ValueError("Kite timestamp missing")
    t=datetime.fromisoformat(value)
    return t.replace(tzinfo=IST) if t.tzinfo is None else t

def number(x):
    if isinstance(x,bool) or x is None:raise ValueError("invalid decimal")
    v=D(str(x));dec(v,positive=True);return v

@dataclass(frozen=True,slots=True)
class Candle:
    isin:str
    exchange:str
    at:datetime
    open:D
    high:D
    low:D
    close:D
    volume:int
    evidence:Evidence
    def __post_init__(self):
        aware(self.at)
        for x in (self.open,self.high,self.low,self.close):dec(x,positive=True)
        if self.low>min(self.open,self.close) or self.high<max(self.open,self.close) or self.low>self.high:raise ValueError("invalid OHLC")
        if type(self.volume) is not int or self.volume<0:raise ValueError("invalid volume")

class FixtureTransport:
    """Exact URL fixture transport. Unsafe URLs denied before looking at payload."""
    def __init__(self,rights:Rights,fixtures:dict[str,dict]):
        if rights.provider!="synthetic":raise PermissionError("Module 2 only supports synthetic transport")
        self.rights=rights;self.fixtures=deepcopy(fixtures);self.calls=[]
    def get(self,url):
        ReadOnlyPolicy.authorize("GET",url,self.rights,Use.RESEARCH)
        self.calls.append(url)
        if url not in self.fixtures:raise LookupError("fixture missing; no fallback")
        return deepcopy(self.fixtures[url])

def quote_url(exchange,symbol):
    return "https://api.kite.trade/quote?"+urlencode({"i":f"{exchange}:{symbol}"})

def parse_quote(raw,universe:Universe,exchange,symbol,at,received_at,rights_id):
    aware(at);aware(received_at)
    if raw.get("status")!="success":raise ValueError("provider quote failed")
    auth=universe.rights.get(rights_id)
    if auth is None or auth.id!=rights_id or auth.provider!="synthetic" or not auth.allows(Use.RESEARCH):raise PermissionError("unverified fixture rights")
    row=raw["data"][exchange+":"+symbol]
    observed=parse_kite_time(row["timestamp"])
    traded=parse_kite_time(row["last_trade_time"])
    if observed>at or traded>observed or traded>at or received_at<observed or received_at>at:raise ValueError("future/inconsistent quote")
    # Resolve as of the quote observation, not current symbol assignment.
    r=universe.lookup_token(exchange,row["instrument_token"],observed)
    if r.symbol!=symbol:raise ValueError("token/symbol mismatch")
    session=universe.calendar.resolve(exchange,observed.astimezone(IST).date(),at)
    if not session or not known(session.evidence,at,universe.rights) or not session.during(observed) or not session.during(traded):raise ValueError("out-of-session quote")
    bid=number(row["depth"]["buy"][0]["price"]);ask=number(row["depth"]["sell"][0]["price"])
    if type(row["depth"]["buy"][0]["quantity"]) is not int or type(row["depth"]["sell"][0]["quantity"]) is not int or row["depth"]["buy"][0]["quantity"]<=0 or row["depth"]["sell"][0]["quantity"]<=0:raise ValueError("empty depth")
    # last trade freshness must be preserved (a quote refresh is not a trade).
    e=Evidence("Synthetic Kite quote","fixture:kite/quote",traded,traded,received_at,digest(raw),rights_id,True)
    return Quote(r.isin,r.exchange,number(row["last_price"]),bid,ask,traded,e)

def parse_candles(raw,universe:Universe,exchange,isin,token,cutoff,received_at,rights_id,interval_minutes=None):
    aware(cutoff);aware(received_at)
    if raw.get("status")!="success":raise ValueError("provider historical failed")
    auth=universe.rights.get(rights_id)
    if auth is None or auth.id!=rights_id or auth.provider!="synthetic" or not auth.allows(Use.RESEARCH):raise PermissionError("unverified fixture rights")
    out=[]
    from datetime import timedelta
    for item in raw["data"]["candles"]:
        if len(item) not in (6,7):raise ValueError("bad candle shape")
        t=parse_kite_time(item[0])
        r=universe.lookup_token(exchange,token,t)
        if r.isin!=isin:raise ValueError("historical token identity changed")
        session=universe.calendar.resolve(exchange,t.astimezone(IST).date(),cutoff)
        if not session or not session.is_open_day or not known(session.evidence,cutoff,universe.rights):raise ValueError("unknown/closed or unverified candle date")
        if interval_minutes is None:
            available=session.closes
        else:
            if (type(interval_minutes) is not int or interval_minutes not in (1,5,15,60)
                or not session.during(t)):raise ValueError("intraday timestamp invalid")
            step=timedelta(minutes=interval_minutes)
            if (t-session.opens)%step:raise ValueError("intraday candle not aligned to session open")
            # The 375-minute session has a genuine final 15-minute hourly
            # bucket. Its availability is the actual session close, never a
            # synthetic full hour or an in-flight partial bucket.
            available=min(t+step,session.closes)
        if available>cutoff or available>received_at:raise ValueError("unfinished/future candle")
        e=Evidence("Synthetic Kite historical","fixture:kite/historical",t,available,received_at,digest(item),rights_id,True)
        out.append(Candle(isin,exchange,t,*(number(x) for x in item[1:5]),item[5],e))
    if any(a.at>=b.at for a,b in zip(out,out[1:])):raise ValueError("duplicate or unordered candles")
    return tuple(out)

@dataclass(frozen=True,slots=True)
class KiteInstrumentRow:
    token:int
    exchange:str
    tradingsymbol:str
    lot_size:int
    tick_size:D
    segment:str
    instrument_type:str

def parse_instrument_csv(text:str):
    """Parse provider-shaped dump; ISIN identity must come from approved master, never guessed."""
    import csv,io
    reader=csv.DictReader(io.StringIO(text))
    required={"instrument_token","exchange","tradingsymbol","lot_size","tick_size","segment","instrument_type"}
    if not reader.fieldnames or not required<=set(reader.fieldnames):raise ValueError("instrument dump schema incomplete")
    out=[]
    for row in reader:
        if row["exchange"] not in {"NSE","BSE"} or row["instrument_type"]!="EQ":continue
        if row["segment"]!=row["exchange"]:raise ValueError("exchange/segment mismatch")
        token=int(row["instrument_token"]);lot=int(row["lot_size"])
        if token<=0 or lot<=0 or not row["tradingsymbol"]:raise ValueError("bad dump row")
        out.append(KiteInstrumentRow(token,row["exchange"],row["tradingsymbol"],lot,number(row["tick_size"]),row["segment"],row["instrument_type"]))
    if len({r.token for r in out})!=len(out) or len({(r.exchange,r.tradingsymbol) for r in out})!=len(out):raise ValueError("duplicate dump identity")
    return tuple(out)

def reconcile_dump(dump:tuple[KiteInstrumentRow,...], rows:tuple[EligibleRow,...]):
    """Exact token/venue/symbol and lot match for eligible shares. No inferred mapping."""
    m={(r.exchange,r.tradingsymbol):r for r in dump}
    matched=[];excluded=[]
    for r in rows:
        k=(r.instrument.exchange,r.instrument.symbol)
        d=m.get(k)
        if d is None or d.token!=r.token or d.lot_size!=1:excluded.append((r.instrument.isin,"missing/mismatched token or non-unit lot"))
        else:matched.append((r,d))
    return tuple(matched),tuple(excluded)
