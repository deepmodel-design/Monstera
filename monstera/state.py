"""Isolated state and append-only valuation/lock history. No real-money ledger."""
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from decimal import Decimal as D
from pathlib import Path
import json,re
from .contracts import Horizon, aware, dec, digest, canonical
from .profiles import LeagueConfig,Profile
from .journal import Journal

IST=timezone(timedelta(hours=5,minutes=30))

@dataclass(frozen=True,slots=True)
class Holding:
    isin: str
    sector: str
    horizon: Horizon
    quantity: int
    mark: D
    open_risk: D
    def __post_init__(self):
        if not re.fullmatch("IN[A-Z0-9]{10}",self.isin) or not self.sector or not isinstance(self.horizon,Horizon): raise ValueError("invalid identity")
        if type(self.quantity)!=int or self.quantity<=0: raise ValueError("positive quantity required")
        dec(self.mark,positive=True);dec(self.open_risk,nonnegative=True)
    @property
    def value(self): return self.quantity*self.mark

@dataclass(frozen=True,slots=True)
class Snapshot:
    profile_id: str
    at: datetime
    cash: D
    holdings: tuple[Holding,...]=()
    verified: bool=False
    def __post_init__(self):
        aware(self.at); dec(self.cash,nonnegative=True)
        if not isinstance(self.holdings,tuple) or not all(isinstance(h,Holding) for h in self.holdings): raise ValueError("immutable holdings")
        if len({h.isin for h in self.holdings})!=len(self.holdings): raise ValueError("duplicate ISIN / horizon migration not allowed")
        if type(self.verified)!=bool: raise ValueError("verification flag")
    @property
    def nav(self): return self.cash+sum(h.value for h in self.holdings)
    @property
    def total_risk(self): return sum((h.open_risk for h in self.holdings),D(0))

def _decode_snapshot(x):
    return Snapshot(x["profile_id"],datetime.fromisoformat(x["at"]),D(x["cash"]),tuple(
        Holding(h["isin"],h["sector"],Horizon(h["horizon"]),h["quantity"],D(h["mark"]),D(h["open_risk"])) for h in x["holdings"]),x["verified"])

class ProfileState:
    """Bound to one profile and configuration, with replay of all marks.

    Portfolio marks are synthetic/authorized input contracts, not simulated fills.
    A valuation model and actual separate trade ledger arrive in subsequent modules.
    """
    def __init__(self,root,config:LeagueConfig,profile_id:str):
        if config.virtual_capital is None or config.start is None: raise ValueError("virtual league not initialized")
        self.profile=config.profile(profile_id); self.config=config
        root=Path(root); root.mkdir(parents=True,exist_ok=True)
        self.journal=Journal(root/(profile_id+".sqlite3"))
        self.snapshot=None;self.peak=config.virtual_capital;self.day_base=self.week_base=config.virtual_capital
        self.drawdown_locked=False;self.day_locked=False;self.week_locked=False
        self.disposed=set(); self.review_count=0; self.halted=config.kill_switch; self.workflow_seq={}
        try: self._restore()
        except Exception:
            self.journal.close(); raise
    def _restore(self):
        if not self.journal.verify(): raise ValueError("invalid history")
        rows=list(self.journal.db.execute("SELECT kind,payload,hash FROM journal ORDER BY seq"))
        self.head=rows[-1][2] if rows else "0"*64
        header={"profile":self.profile.id,"configuration":self.config.fingerprint,"start":self.config.start,"capital":self.config.virtual_capital}
        if not rows:
            self._append("profile_initialized",header)
            self.record(Snapshot(self.profile.id,self.config.start,self.config.virtual_capital,(),True))
            return
        if rows[0][0]!="profile_initialized" or digest(json.loads(rows[0][1]))!=digest(json.loads(canonical(header))): raise ValueError("profile or configuration mismatch; never overwrite a prior history")
        for kind,body,_ in rows[1:]:
            x=json.loads(body)
            if kind=="mark": self._apply(_decode_snapshot(x))
            elif kind=="review":
                self.review_count+=1
                if not self.profile.passive and self.drawdown<self.profile.limits.drawdown: self.drawdown_locked=False
            elif kind=="halt": self.halted=True
            elif kind=="workflow":
                if x.get("profile")!=self.profile.id or x["seq"]!=self.workflow_seq.get(x["run_id"],0)+1: raise ValueError("foreign or unordered workflow event")
                self.workflow_seq[x["run_id"]]=x["seq"]
            elif kind=="assessment":
                if x.get("profile")!=self.profile.id: raise ValueError("foreign assessment")
                self.disposed.add(x["idea_id"])
            else: raise ValueError("unknown profile journal event")
        if self.snapshot is None: raise ValueError("incomplete initial state")
    def _append(self,kind,payload):
        self.head=self.journal.append(kind,payload,expected_prev=self.head)
    @property
    def drawdown(self): return (self.peak-self.snapshot.nav)/self.peak if self.snapshot else D(0)
    @property
    def daily_loss(self): return max(D(0),(self.day_base-self.snapshot.nav)/self.day_base) if self.snapshot and self.day_base>0 else D(1)
    @property
    def weekly_loss(self): return max(D(0),(self.week_base-self.snapshot.nav)/self.week_base) if self.snapshot and self.week_base>0 else D(1)
    def _check(self,s):
        if s.profile_id!=self.profile.id or not s.verified: raise ValueError("foreign or unverified snapshot")
        if self.snapshot and s.at<=self.snapshot.at: raise ValueError("out-of-order mark")
        if self.snapshot is None and (s.at!=self.config.start or s.cash!=self.config.virtual_capital or s.holdings): raise ValueError("initial capital/start mismatch")
        if self.profile.passive and s.holdings: raise ValueError("passive benchmark uses dedicated fund NAV adapter later")
        old={h.isin:h.horizon for h in self.snapshot.holdings} if self.snapshot else {}
        for h in s.holdings:
            if h.isin in old and h.horizon!=old[h.isin]: raise ValueError("cannot migrate an open position to another horizon")
    def _apply(self,s):
        self._check(s)
        if self.snapshot:
            a=self.snapshot.at.astimezone(IST).date(); b=s.at.astimezone(IST).date()
            if a!=b: self.day_base=self.snapshot.nav;self.day_locked=False
            if a.isocalendar()[:2]!=b.isocalendar()[:2]: self.week_base=self.snapshot.nav;self.week_locked=False
        self.snapshot=s;self.peak=max(self.peak,s.nav)
        if not self.profile.passive:
            l=self.profile.limits
            self.drawdown_locked|=self.drawdown>=l.drawdown
            self.day_locked|=self.daily_loss>=l.daily_loss
            self.week_locked|=self.weekly_loss>=l.weekly_loss
    def record(self,snapshot:Snapshot):
        self._check(snapshot)
        self._append("mark",snapshot)
        self._apply(snapshot)
    def halt(self,reason:str):
        if not reason.strip(): raise ValueError("halt reason required")
        self._append("halt",{"reason":reason})
        self.halted=True
    def current(self):
        row=self.journal.db.execute("SELECT hash FROM journal ORDER BY seq DESC LIMIT 1").fetchone()
        return row is not None and row[0]==self.head and self.journal.verify()
    def review_drawdown(self,review_ref:str, *, at:datetime):
        # Caller cannot silently reset high-water or change parameters.
        # Module 1 only has an offline operator-review contract, no live authentication.
        aware(at)
        if not review_ref.strip() or at<self.snapshot.at: raise ValueError("dated review reference required")
        self._append("review",{"ref":review_ref,"at":at,"drawdown":self.drawdown})
        self.review_count+=1
        if not self.profile.passive and self.drawdown<self.profile.limits.drawdown: self.drawdown_locked=False
    def record_workflow(self,event):
        if event.profile!=self.profile.id or event.seq!=self.workflow_seq.get(event.run_id,0)+1: raise ValueError("foreign or unordered workflow event")
        self._append("workflow",event)
        self.workflow_seq[event.run_id]=event.seq
    def record_assessment(self,idea_id,result):
        if idea_id in self.disposed: raise ValueError("duplicate assessment")
        if result.profile!=self.profile.id or result.idea_id!=idea_id: raise ValueError("foreign result")
        self._append("assessment",{"profile":self.profile.id,"idea_id":idea_id,"result":result})
        self.disposed.add(idea_id)
    def close(self): self.journal.close()
