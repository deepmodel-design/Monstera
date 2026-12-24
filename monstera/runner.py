"""Operational prospective fixture league. One fictional session per real invocation.
No real market clock, provider connection, actual trades or outbound alerts.
"""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from datetime import datetime,timedelta,timezone,date,time as dt_time
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
from collections import defaultdict
from contextlib import contextmanager
from statistics import mean,stdev
import json,time,os,math,signal
from .contracts import Horizon,Stage,canonical,digest,aware
from .profiles import LeagueConfig,presets
from .journal import Journal
from .ledger import rows,append
from .state import ProfileState,Snapshot,Holding
from .agents import run_profile
from .alerts import from_run
from .models import SPECS
from .scenario import ORIGIN,ISINS,SECTORS,SYMBOLS,frame
from .feed import Candle
from .universe import IST
from .validation_demo import schedules
from .replay import _schedule

CAPITAL=D(1000000)  # archived v2.7 fixture compatibility
DEFAULT_LEAGUE_CAPITAL=D(50000000)  # new fictional experiments only
PROFILES=tuple(p.id for p in presets())
ACTIVE=PROFILES[:-1]
DELAY=timedelta(seconds=30)
MAX_FIXTURE_SESSIONS=120
def wall():return datetime.now(timezone.utc)
def canon(x):return json.loads(canonical(x))
def dt(x):return datetime.fromisoformat(x) if isinstance(x,str) else x
def dec(x):return D(str(x))
def checked_capital(value):
    if isinstance(value,bool):raise ValueError("virtual capital must be positive INR")
    try: amount=D(str(value))
    except Exception:raise ValueError("invalid virtual capital") from None
    if not amount.is_finite() or not D(1)<=amount<=D("1000000000000") or amount!=amount.to_integral_value():
        raise ValueError("virtual capital must be whole INR in [1, 10^12]")
    return amount.quantize(D(1))
def config(capital=CAPITAL):
    return LeagueConfig(presets(),checked_capital(capital),ORIGIN,time_allocations=tuple((h,D(".25")) for h in Horizon),
        enabled_paper_horizons=frozenset(Horizon),limits_confirmed=True,kill_switch=False)

@contextmanager
def lease(path):
    """Portable process-exclusive lock; OS releases it on crash. No lock stealing."""
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    f=open(p,"a+b")
    try:
        if f.tell()==0:f.write(b"0");f.flush()
        f.seek(0)
        if os.name=="nt":
            import msvcrt
            try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            except OSError:raise RuntimeError("another paper runner owns this workspace") from None
        else:
            import fcntl
            try:fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            except OSError:raise RuntimeError("another paper runner owns this workspace") from None
        yield
    finally:f.close()

def require_fixture_bar(b):
    if type(b) is not Candle or b.evidence.synthetic is not True or not b.evidence.url.startswith("fixture:"):
        raise PermissionError("paper execution requires fictional candle provenance only")


@dataclass
class Book:
    profile:str
    cash:D=CAPITAL
    positions:dict=field(default_factory=dict)
    pending:dict=field(default_factory=dict)
    marks:dict=field(default_factory=dict)
    peak:D=CAPITAL
    day_base:D=CAPITAL
    week_base:D=CAPITAL
    day:str=""
    week:tuple=()
    drawdown_locked:bool=False
    day_locked:bool=False
    week_locked:bool=False
    max_drawdown:D=D(0)
    fees:D=D(0)
    taxes:D=D(0)
    trades:int=0
    wins:int=0
    win_sum:D=D(0)
    loss_sum:D=D(0)
    losses:int=0
    seen:int=0
    events:list=field(default_factory=list)
    scans:list=field(default_factory=list)
    def __post_init__(self):
        if self.profile not in ACTIVE:raise ValueError("active profile only")
        self._capital=CAPITAL
    @property
    def limits(self):return config().profile(self.profile).limits
    @property
    def nav(self):return self.cash+sum(dec(p["qty"])*dec(self.marks[i]) for i,p in self.positions.items())
    @property
    def drawdown(self):return 1-self.nav/self.peak
    @property
    def locked(self):return self.drawdown_locked or self.day_locked or self.week_locked
    def to_json(self):
        return canon({k:v for k,v in self.__dict__.items() if k not in ("events","scans","_capital")})
    @classmethod
    def load(cls,p,raw=None,capital=CAPITAL):
        capital=checked_capital(capital)
        obj=cls(p,cash=capital,peak=capital,day_base=capital,week_base=capital)
        obj._capital=capital
        if raw is None:return obj
        if raw["profile"]!=p:raise ValueError("foreign book")
        for k,v in raw.items():
            if k not in obj.__dict__ or k in ("events","scans","_capital"):raise ValueError("invalid saved book")
            if isinstance(getattr(obj,k),D):v=dec(v)
            elif k=="week":v=tuple(v)
            setattr(obj,k,v)
        if obj.cash<0 or obj.nav<0:raise ValueError("invalid cash accounting")
        return obj
    def event(self,kind,at,**payload):self.events.append(canon({"kind":kind,"at":at,**payload}))
    def mark(self,at,prices=()):
        # Calendar rolls from previous verified mark, never resets peak or drawdown lock.
        d=at.astimezone(IST).date();w=tuple(d.isocalendar()[:2])
        if d.isoformat()!=self.day:
            self.day=d.isoformat();self.day_base=self.nav;self.day_locked=False
        if w!=self.week:
            self.week=w;self.week_base=self.nav;self.week_locked=False
        for i,p in prices:self.marks[i]=str(p)
        eq=self.nav;self.peak=max(self.peak,eq);dd=1-eq/self.peak
        self.max_drawdown=max(self.max_drawdown,dd)
        self.drawdown_locked|=dd>=self.limits.drawdown
        self.day_locked|=eq<=self.day_base*(1-self.limits.daily_loss)
        self.week_locked|=eq<=self.week_base*(1-self.limits.weekly_loss)
    def risk_used(self):
        return sum(max(D(0),dec(self.marks[i])-dec(p["stop"])*D(".98"))*p["qty"] for i,p in self.positions.items())
    def snapshot(self,at):
        hs=tuple(Holding(i,p["sector"],Horizon(p["horizon"]),p["qty"],dec(self.marks[i]),max(D(0),dec(self.marks[i])-dec(p["stop"])*D(".98"))*p["qty"]) for i,p in sorted(self.positions.items()))
        return Snapshot(self.profile,at,self.cash,hs,True)
    def expire(self,at):
        for i,a in list(self.pending.items()):
            if at>=dt(a["expires_at"]):
                del self.pending[i];self.event("idea_expired",at,idea_id=a["idea_id"],isin=i)
    def close(self,i,at,ref,why):
        p=self.positions.pop(i);h=Horizon(p["horizon"]);s=_schedule(schedules(),at)
        exit_price=ref*(1-s.slippage-s.half_spread);gross=exit_price*p["qty"]
        fee=s.fee(gross,False,h==Horizon.INTRADAY)
        gain=gross-fee-dec(p["basis"])-dec(p["entry_fee"])
        tax=s.tax(gain,(at.astimezone(IST).date()-dt(p["entered"]).astimezone(IST).date()).days,h==Horizon.INTRADAY)
        self.cash+=gross-fee-tax;self.fees+=fee;self.taxes+=tax;net=gain-tax;self.trades+=1
        if net>0:self.wins+=1;self.win_sum+=net
        elif net<0:self.losses+=1;self.loss_sum+=net
        self.event("paper_exit",at,isin=i,horizon=h,qty=p["qty"],price=exit_price,reason=why,fee=fee,tax=tax,pnl=net,idea_id=p["idea_id"],entry=p["entered"],source="synthetic raw bar")
    def open_bar(self,h,b):
        require_fixture_bar(b)
        i=b.isin;at=b.at;self.expire(at);self.mark(at,((i,b.open),))
        p=self.positions.get(i)
        if p:
            if b.open<=dec(p["stop"]):self.close(i,at,b.open,"gap_stop")
            elif b.open>=dec(p["target"]):self.close(i,at,dec(p["target"]),"target_gap_conservative")
        self.mark(at)
        a=self.pending.get(i)
        if not a or at<=dt(a["generated_at"])+DELAY:return
        del self.pending[i]
        if i in self.positions or self.locked or len(self.positions)>=self.limits.max_positions:
            self.event("paper_entry_veto",at,isin=i,idea_id=a["idea_id"],reason="risk lock / position count / already held");return
        s=_schedule(schedules(),at);intraday=h==Horizon.INTRADAY
        if intraday and dt(a["generated_at"]).astimezone(IST).date()!=at.astimezone(IST).date():
            self.event("paper_entry_veto",at,isin=i,idea_id=a["idea_id"],reason="intraday next-session carry prohibited");return
        price=b.open*(1+s.slippage+s.half_spread);stop,target=dec(a["stop"]),dec(a["target"])
        if not stop<price<=dec(a["entry_high"]) or price<dec(a["entry_low"]):
            self.event("paper_entry_veto",at,isin=i,idea_id=a["idea_id"],reason="entry band/gap");return
        eq=self.nav;l=self.limits;sector=SECTORS[h]
        sector_used=sum(dec(self.marks[k])*p["qty"] for k,p in self.positions.items() if p["sector"]==sector)
        sleeve=sum(dec(self.marks[k])*p["qty"] for k,p in self.positions.items() if p["horizon"]==h.value)
        unit=price+s.fee(price,True,intraday)
        stressed=price-stop*D(".98")*(1-s.slippage-s.half_spread)+s.fee(price,True,intraday)+s.fee(price,False,True)
        risk=min(eq*l.risk_trade,eq*l.open_risk-self.risk_used())-(D(0) if intraday else s.demat)
        q=min(a["quantity"],math.floor(self.cash/unit),math.floor(eq*l.stock_cap/price),
            math.floor((eq*l.sector_cap-sector_used)/price),math.floor((eq*dict(config(self._capital).time_allocations)[h]-sleeve)/price),
            math.floor(risk/stressed),math.floor(D(80000000)*D(".01")/price))
        if price*q>=D(80000000)*D(".01"):q-=1
        if q<=0:self.event("paper_entry_veto",at,isin=i,idea_id=a["idea_id"],reason="zero size under limits");return
        cost=price*q;fee=s.fee(cost,True,intraday)
        if cost+fee>self.cash:raise ValueError("cash invariant")
        self.cash-=cost+fee;self.fees+=fee
        self.positions[i]={"qty":q,"horizon":h.value,"sector":sector,"entered":canonical(at)[1:-1],"entry":str(price),"basis":str(cost),"entry_fee":str(fee),
                           "stop":str(stop),"target":str(target),"bars":0,"idea_id":a["idea_id"]}
        self.event("paper_entry",at,isin=i,horizon=h,qty=q,price=price,fee=fee,idea_id=a["idea_id"],source="synthetic raw open")
        self.mark(at)
    def close_bar(self,h,b):
        require_fixture_bar(b)
        i=b.isin;at=b.evidence.available_at;p=self.positions.get(i)
        if p:
            p["bars"]+=1
            if b.low<=dec(p["stop"]):self.close(i,at,dec(p["stop"]),"stop_first")
            elif b.high>=dec(p["target"]):self.close(i,at,dec(p["target"]),"target")
            elif p["bars"]>=SPECS[h].bars or h==Horizon.INTRADAY and at.astimezone(IST).time()>=dt_time(15,30):self.close(i,at,b.close,"duration")
        self.mark(at,((i,b.close),));self.expire(at)
    def scan(self,inp,enabled,observer=None):
        h=inp.horizon;i=inp.instrument.isin;at=inp.cutoff
        if h.value not in enabled:
            self.event("scan_disabled",at,isin=i,horizon=h)
            if observer is not None:observer(h,"disabled",None)
            return
        if observer is not None:observer(h,"start",None)
        # Independent per-profile agent state, derived from the persistent paper book.
        with TemporaryDirectory() as directory:
            st=ProfileState(directory,config(self._capital),self.profile)
            try:
                st.record(self.snapshot(at))
                if self.locked:st.halt("persistent paper book loss lock")
                run=run_profile(st,inp,event_sink=(lambda e:observer(h,"event",canon(e))) if observer is not None else None)
            finally:st.close()
        self.scans.append(canon({"profile":self.profile,"horizon":h,"run_id":run.run_id,"cutoff":at,
            "symbol":inp.instrument.symbol,"model":run.model,"forecast":run.forecast_return,"idea":run.idea,"result":run.result,"events":run.events}))
        a=from_run(run)
        if a and i not in self.positions and i not in self.pending and not self.locked:
            self.pending[i]=canon(a);self.event("research_idea",at,isin=i,horizon=h,idea_id=a.idea_id,source="fixture agents",stage="NOT_READY")
        if observer is not None:observer(h,"finished",None)
    def cycle(self,f,scan_inputs,enabled,observer=None):
        # Validate all current-session inputs before any cash/mark or log mutation.
        for h in Horizon:
            for b in f.bars(h):require_fixture_bar(b)
        self.events=[];self.scans=[]
        for i,a in list(self.pending.items()):
            if a["horizon"] not in enabled:
                del self.pending[i];self.event("idea_disabled",f.open,isin=i,idea_id=a["idea_id"])
        daily={h:f.bars(h)[0] for h in Horizon if h!=Horizon.INTRADAY}
        # Only open prices are visible at this phase; daily high/low/close ignored until close.
        self.mark(f.open,tuple((b.isin,b.open) for b in daily.values()))
        for h,b in daily.items():self.open_bar(h,b)
        for b in f.bars(Horizon.INTRADAY):
            self.open_bar(Horizon.INTRADAY,b);self.close_bar(Horizon.INTRADAY,b)
            if b.evidence.available_at.astimezone(IST).time()==dt_time(10,30):self.scan(scan_inputs[Horizon.INTRADAY],enabled,observer)
        # All daily closes at the same fixture instant; no cross-horizon look-ahead.
        for h,b in daily.items():self.close_bar(h,b)
        for h in daily:self.scan(scan_inputs[h],enabled,observer)
        if ISINS[Horizon.INTRADAY] in self.positions:raise ValueError("intraday carry invariant")
        self.expire(f.close);self.seen+=1
        return {"state":self.to_json(),"events":self.events,"scans":self.scans,
                "nav":str(self.nav),"drawdown":str(self.drawdown),"fixture_end":f.close}

def competition_ranks(scores,completed):
    """Net marked profit ranks active profiles, not benchmark or breached drawdown histories.
    Ties share rank; no ranked winner before any complete equal-date cycle.
    """
    limits={p.id:p.limits for p in presets() if not p.passive}
    eligible=[]
    for row in scores:
        p=row["profile"]
        profit=dec(row["value"])-dec(row["initial"])
        row["net_profit"]=str(profit)
        row["profit_rank"]=None
        row["competition_eligible"]=bool(completed and p in limits and dec(row["max_drawdown"])<limits[p].drawdown)
        row["competition_status"]="benchmark" if p=="vidura" else "not_started" if not completed else "eligible" if row["competition_eligible"] else "drawdown_limit_reached"
        if row["competition_eligible"]:eligible.append((p,profit))
    for row in scores:
        if row["competition_eligible"]:
            row["profit_rank"]=1+sum(v>dec(row["net_profit"]) for _,v in eligible)
    return scores

class League:
    """A raw-cycle coordinator and five independent append-only profile journals.
    Partial commits are resumable: a committed profile-cycle is never rerun.
    Only completed equal-date cycles appear on the league scoreboard.
    """
    def __init__(self,root,capital=None):
        self.root=Path(root).resolve();self.root.mkdir(parents=True,exist_ok=True)
        self.coord=self.root/"cycles.sqlite3";self.control_path=self.root/"controls.sqlite3";self.health_path=self.root/"health.json"
        # Recover sealed virtual capital from the original journal; never rewrite history.
        history=self._log(self.coord) if self.coord.is_file() else []
        existing=None
        if history:
            if history[0][1]!="initialized":raise ValueError("missing league initialization")
            existing=checked_capital(history[0][2]["capital"])
        requested=checked_capital(capital) if capital is not None else None
        if existing is not None and requested is not None and requested!=existing:
            raise ValueError("runner capital mismatch; preserve old league and use a new workspace")
        self.capital=existing if existing is not None else (requested if requested is not None else DEFAULT_LEAGUE_CAPITAL)
        self.fingerprint=digest((config(self.capital), "fixture-session-v1", DELAY.total_seconds(),schedules()))
    def _log(self,path):
        j=Journal(path)
        try:return rows(j)
        finally:j.close()
    def control(self):
        c={"paused":False,"horizons":[h.value for h in Horizon],"real_kill_switch":True,"live_alerts":False}
        for _,k,p,_ in self._log(self.control_path):
            if k=="pause":c["paused"]=p["paused"]
            elif k=="horizon":
                h=p["horizon"]
                if p["enabled"] and h not in c["horizons"]:c["horizons"].append(h)
                elif not p["enabled"] and h in c["horizons"]:c["horizons"].remove(h)
            else:raise ValueError("unknown runner control")
        return c
    def set_control(self,body):
        if set(body)=={"paused"} and type(body["paused"]) is bool:k="pause"
        elif set(body)=={"horizon","enabled"} and body["horizon"] in [h.value for h in Horizon] and type(body["enabled"]) is bool:k="horizon"
        else:raise ValueError("only fixture controls accepted")
        j=Journal(self.control_path)
        try:append(j,k,body,rows(j))
        finally:j.close()
        return self.control()
    def _profile_path(self,p):
        if p not in PROFILES:raise ValueError("invalid profile")
        d=self.root/"profiles"/p;d.mkdir(parents=True,exist_ok=True);return d/"league.sqlite3"
    def _coord_state(self):
        old=self._log(self.coord)
        if not old:return 0,None
        if old[0][1]!="initialized" or old[0][2]["fingerprint"]!=self.fingerprint or checked_capital(old[0][2]["capital"])!=self.capital:raise ValueError("runner configuration mismatch; preserve old league and use a new workspace")
        completed=0;pending=None
        for _,k,p,_ in old[1:]:
            if k=="cycle_started":
                if pending or p["cycle"]!=completed+1:raise ValueError("cycle order violation")
                pending=p
            elif k=="cycle_committed":
                if pending is None or p["cycle"]!=pending["cycle"] or p["raw_hash"]!=pending["raw_hash"]:raise ValueError("cycle commit mismatch")
                completed=p["cycle"];pending=None
            else:raise ValueError("unknown coordinator event")
        return completed,pending
    def _profile_records(self,p):
        data=self._log(self._profile_path(p));last=0;records=[];reviewed=False
        for _,k,v,_ in data:
            if v["profile"]!=p:raise ValueError("foreign profile history")
            if k=="cycle":
                if v["cycle"]!=last+1 or v["fingerprint"]!=self.fingerprint:raise ValueError("profile cycle order/configuration")
                last=v["cycle"];records.append(v);reviewed=False
            elif k=="drawdown_review":
                if p=="vidura" or not records or v["cycle"]!=last:raise ValueError("invalid drawdown review")
                reviewed=True
            else:raise ValueError("invalid profile record")
        return records,reviewed
    def _save(self,path,kind,body):
        j=Journal(path)
        try:append(j,kind,body,rows(j))
        finally:j.close()
    def _health(self,status,**kw):
        from .dashboard import write_json
        write_json(self.health_path,{"status":status,"heartbeat":wall(),"real_data":False,"live_alerts":False,**kw})
    def _verify_committed(self,completed):
        old=self._log(self.coord)
        bycycle={v["cycle"]:v["raw_hash"] for _,k,v,_ in old if k=="cycle_committed"}
        for p in PROFILES:
            rec,_=self._profile_records(p)
            if len(rec)<completed or any(r["raw_hash"]!=bycycle[r["cycle"]] for r in rec[:completed]):raise ValueError("committed profile evidence missing or mismatched")
    def tick(self,fail_after=None):
        """One fictional session. fail_after is a deterministic QA fault injection only."""
        with lease(self.root/"runner.lock"):
            return self._tick(fail_after)
    def _tick(self,fail_after=None):
        c=self.control();done,pending=self._coord_state()
        if done>=MAX_FIXTURE_SESSIONS:
            self._health("fixture_exhausted",completed=done);return {"status":"fixture_exhausted","completed":done}
        if c["paused"]:
            self._health("paused",completed=done);return {"status":"paused","completed":done}
        self._verify_committed(done)
        if not self._log(self.coord):self._save(self.coord,"initialized",{"fingerprint":self.fingerprint,"start":ORIGIN,"capital":self.capital,"created_at":wall()})
        n=done+1;self._health("processing",cycle=n,completed=done)
        tracker=None
        try:
            f=frame(n)
            # Freeze enabled horizons for a partial cycle; if user pauses, stop before next profile.
            if pending:
                if pending["raw_hash"]!=f.raw_hash:raise ValueError("raw data changed during recovery")
                enabled=pending["horizons"]
            else:
                enabled=tuple(sorted(c["horizons"]))
                self._save(self.coord,"cycle_started",{"cycle":n,"raw_hash":f.raw_hash,"fixture_day":f.day,"horizons":enabled,"started_at":wall()})
            scans={h:f.at(h,f.open+timedelta(minutes=75) if h==Horizon.INTRADAY else f.close) for h in Horizon}
            from .reporting import LiveFunnel,fixture_manifest
            tracker=LiveFunnel(self.root/"workflow_live.json",fixture_manifest(f,enabled),n,f.raw_hash)
            new_count=0
            for p in PROFILES:
                if self.control()["paused"]:
                    tracker.finish("paused");self._health("paused",cycle=n,completed=done);return {"status":"paused","completed":done,"partial_cycle":n}
                rec,reviewed=self._profile_records(p)
                if len(rec)==n:
                    if rec[-1]["raw_hash"]!=f.raw_hash:raise ValueError("partial profile frame mismatch")
                    tracker.archive(rec[-1]);continue
                if len(rec)!=done:raise ValueError("profile cycle missing or unexpected advance")
                if p=="vidura":
                    b=dict(f.market)[Horizon.LONG][-1];require_fixture_bar(b);first=rec[0]["result"]["initial_proxy_open"] if rec else str(b.open)
                    prev=rec[-1]["result"] if rec else None
                    factor=dec(prev["expense_factor"]) if prev else D(1)
                    if prev:elapsed=(f.day-date.fromisoformat(prev["fixture_day"])).days
                    else:elapsed=1
                    factor*=1-D(".002")*D(elapsed)/D(365)
                    nav=self.capital*dec(b.close)/dec(first)*factor
                    peak=max(self.capital,nav,dec(prev["peak"]) if prev else self.capital)
                    dd=1-nav/peak;result={"state":None,"events":[],"scans":[],"nav":str(nav),"drawdown":str(dd),"peak":str(peak),
                        "max_drawdown":str(max(dd,dec(prev["max_drawdown"]) if prev else D(0))),"initial_proxy_open":first,"expense_factor":str(factor),"fixture_day":f.day.isoformat(),"fixture_end":f.close,
                        "notice":"Synthetic buy-and-hold total-return proxy, expense-adjusted marked value; no liquidation/tax assumption"}
                else:
                    bk=Book.load(p,rec[-1]["result"]["state"] if rec else None,self.capital)
                    if reviewed:bk.drawdown_locked=False
                    result=bk.cycle(f,scans,enabled,lambda h,k,v:tracker.observe(p,h,k,v))
                record={"profile":p,"cycle":n,"fingerprint":self.fingerprint,"raw_hash":f.raw_hash,"recorded_at":wall(),"result":result}
                self._save(self._profile_path(p),"cycle",record);tracker.archive(record)
                new_count+=1;self._health("processing",cycle=n,completed=done,profile=p)
                if fail_after is not None and new_count>=fail_after:raise RuntimeError("QA interruption after durable profile commit")
            self._save(self.coord,"cycle_committed",{"cycle":n,"raw_hash":f.raw_hash,"fixture_day":f.day,"recorded_at":wall()})
            tracker.finish("committed");self._health("idle",completed=n);return {"status":"complete","completed":n,"fixture_day":f.day,"raw_hash":f.raw_hash}
        except Exception as e:
            if tracker is not None:
                try:tracker.finish("interrupted")
                except OSError:pass
            self._health("error",completed=done,cycle=n,error=type(e).__name__+": "+str(e)[:200]);raise
    def review(self,p,reference):
        if p not in ACTIVE or not isinstance(reference,str) or not reference.strip() or len(reference)>200:raise ValueError("explicit synthetic review reference required")
        with lease(self.root/"runner.lock"):
            done,pending=self._coord_state()
            if pending:raise ValueError("finish or recover current cycle before review")
            rec,reviewed=self._profile_records(p)
            if not rec or len(rec)!=done or reviewed:raise ValueError("review not applicable")
            bk=Book.load(p,rec[-1]["result"]["state"],self.capital)
            if not bk.drawdown_locked or bk.drawdown>=bk.limits.drawdown:raise ValueError("drawdown still at limit or no lock")
            self._save(self._profile_path(p),"drawdown_review",{"profile":p,"cycle":done,"reference":reference,"recorded_at":wall(),"drawdown":str(bk.drawdown)})
    def status(self):
        done,pending=self._coord_state();self._verify_committed(done)
        from .dashboard import read_json
        health=read_json(self.health_path) if self.health_path.is_file() else {"status":"not_started"}
        if health.get("heartbeat"):
            age=(wall()-dt(health["heartbeat"])).total_seconds()
            health["heartbeat_age_seconds"]=round(age,1);health["stale"]=age>90 if health.get("status") in ("processing","waiting") else False
        coord=self._log(self.coord)
        receipts=[v["recorded_at"] for _,k,v,_ in coord if k=="cycle_committed"]
        span=(dt(receipts[-1])-dt(receipts[0])).total_seconds()/86400 if len(receipts)>1 else 0
        scores=[]
        for p in PROFILES:
            hist,reviewed=self._profile_records(p);rec=hist[:done]
            if not done:
                scores.append({"profile":p,"initial":str(self.capital),"value":str(self.capital),"stage":"NOT_READY" if p!="vidura" else "BENCHMARK_PROXY","open_positions":[],"pending":0,"net_return":"0","max_drawdown":"0","trades":0 if p!="vidura" else None,"win_rate":None,"average_win":None,"average_loss":None,"sharpe":None,"horizon_exposure":{h.value:"0" for h in Horizon},"curve":[]})
                continue
            r=rec[-1]["result"];nav=dec(r["nav"]);series=[self.capital]+[dec(x["result"]["nav"]) for x in rec]
            returns=[b/a-1 for a,b in zip(series,series[1:]) if a>0];vol=stdev(returns) if len(returns)>=20 else D(0)
            sharpe=mean(returns)/vol*D(252).sqrt() if vol>0 else None
            if p=="vidura":
                detail={"open_positions":[],"pending":0,"trades":None,"win_rate":None,"average_win":None,"average_loss":None,"max_drawdown":r["max_drawdown"],"horizon_exposure":{h.value:"0" for h in Horizon}}
            else:
                b=Book.load(p,r["state"],self.capital);positions=[]
                for i,v in b.positions.items():
                    positions.append({"isin":i,"symbol":SYMBOLS[Horizon(v["horizon"])],"horizon":v["horizon"],"qty":v["qty"],"mark":b.marks[i],"value":str(dec(b.marks[i])*v["qty"]),"stop":v["stop"],"target":v["target"],"entry":v["entry"]})
                detail={"open_positions":positions,"pending":len(b.pending),"trades":b.trades,"win_rate":D(b.wins)/D(b.trades) if b.trades else None,
                    "average_win":b.win_sum/D(b.wins) if b.wins else None,"average_loss":b.loss_sum/D(b.losses) if b.losses else None,
                    "max_drawdown":b.max_drawdown,"cash":b.cash,"fees":b.fees,"taxes":b.taxes,"locks":{"drawdown":b.drawdown_locked and not (reviewed and len(hist)==done),"daily":b.day_locked,"weekly":b.week_locked},
                    "horizon_exposure":{h.value:sum((dec(b.marks[i])*v["qty"] for i,v in b.positions.items() if v["horizon"]==h.value),D(0)) for h in Horizon}}
            scores.append(canon({"profile":p,"initial":self.capital,"value":nav,"net_return":nav/self.capital-1,"stage":"BENCHMARK_PROXY" if p=="vidura" else "NOT_READY",
                "sharpe":sharpe,"curve":[(ORIGIN,str(self.capital))]+[(x["result"]["fixture_end"],x["result"]["nav"]) for x in rec],**detail}))
        rank=sorted((x for x in scores if x["sharpe"] is not None),key=lambda x:(-dec(x["sharpe"]),x["profile"]))
        for x in scores:x["risk_adjusted_rank"]=next((i+1 for i,v in enumerate(rank) if v["profile"]==x["profile"]),None)
        competition_ranks(scores,done)
        return {"notice":"FICTIONAL prospective operational sessions, never real market returns or readiness. Open positions marked, no liquidation tax on unrealized gains.",
            "status":health,"control":self.control(),"virtual_capital":str(self.capital),"completed":done,"partial_cycle":pending["cycle"] if pending else None,
            "wall_observed_days":span,"first_receipt":receipts[0] if receipts else None,"last_receipt":receipts[-1] if receipts else None,
            "paper_requirement_met":False,"profiles":scores,"actual_data":False,"readiness":"NOT_READY"}
    def history(self,p,cycle):
        done,_=self._coord_state();rec,_=self._profile_records(p)
        if type(cycle)!=int or not 1<=cycle<=done:raise LookupError("completed cycle required")
        return rec[cycle-1]
    def loop(self,interval=1800,max_cycles=None):
        if type(interval)!=int or interval<1 or max_cycles is not None and (type(max_cycles)!=int or max_cycles<1):raise ValueError("invalid runner cadence")
        finished=0
        with lease(self.root/"runner.lock"):
            last_status="stopped"
            try:
                while max_cycles is None or finished<max_cycles:
                    info=self._tick()
                    print(canonical(info),flush=True)
                    if info["status"]=="complete":finished+=1
                    if info["status"]=="fixture_exhausted":last_status="fixture_exhausted";break
                    if max_cycles is not None and finished>=max_cycles:break
                    # Fixed-delay, one fictional session per actual invocation. No backdated catch-up.
                    deadline=time.monotonic()+interval
                    while time.monotonic()<deadline:
                        self._health("paused" if self.control()["paused"] else "waiting",completed=self._coord_state()[0])
                        time.sleep(min(5,max(0,deadline-time.monotonic())))
            except KeyboardInterrupt:self._health("stopped",completed=self._coord_state()[0])
            except Exception:
                # Preserve the detailed error status written by the failing tick.
                raise
            else:self._health(last_status,completed=self._coord_state()[0])
