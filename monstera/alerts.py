"""Private local research outbox, no Telegram network delivery in this module."""
from dataclasses import dataclass
from datetime import datetime,timezone
from decimal import Decimal as D
from pathlib import Path
from .contracts import Horizon,aware,dec,digest,Stage,Decision,Action,Evidence
from .journal import Journal
from .ledger import rows,append
from .agents import EventState
import re

@dataclass(frozen=True,slots=True)
class ResearchAlert:
    profile:str
    symbol:str
    isin:str
    horizon:Horizon
    generated_at:datetime
    expires_at:datetime
    duration_sessions:int
    entry_low:D
    entry_high:D
    stop:D
    target:D
    probability:None
    quantity:int
    pro:tuple[str,...]
    contra:tuple[str,...]
    sources:tuple[Evidence,...]
    idea_id:str
    run_id:str
    stage:Stage=Stage.NOT_READY
    def __post_init__(self):
        aware(self.generated_at);aware(self.expires_at)
        for v in (self.entry_low,self.entry_high,self.stop,self.target):dec(v,positive=True)
        if self.stage!=Stage.NOT_READY or self.probability is not None or self.expires_at<=self.generated_at or not self.stop<self.entry_low<=self.entry_high<self.target:
            raise ValueError("offline research only")
        if type(self.quantity)!=int or self.quantity<1 or type(self.duration_sessions)!=int or self.duration_sessions<1 or not self.pro or not self.contra or not self.sources:raise ValueError("complete research fields required")
        if any(not e.synthetic or not e.usable_at(self.generated_at) for e in self.sources):raise ValueError("only dated fixture evidence")
    @property
    def id(self):return digest(self)

def from_run(run):
    if run.idea is None or run.result is None or run.result.disposition!=Decision.RESEARCH or run.result.quantity<=0:return None
    idea=run.idea.idea
    if run.result.idea_id!=run.idea.id or run.profile!=run.idea.profile or run.result.profile!=run.profile or idea.action!=Action.ENTRY or idea.model_stage!=Stage.NOT_READY:raise ValueError("invalid decision binding")
    if not any(str(e.agent)=="risk" and e.status==EventState.COMPLETE for e in run.events) or not any(str(e.agent)=="committee" and e.status==EventState.COMPLETE for e in run.events):raise ValueError("risk/committee not complete")
    return ResearchAlert(run.profile,idea.instrument.symbol,idea.instrument.isin,idea.horizon,idea.generated_at,idea.expires_at,idea.duration_sessions,idea.entry_low,idea.entry_high,idea.stop,idea.target,
        None,run.result.quantity,idea.pro,idea.contra,idea.evidence,run.idea.id,run.run_id)

class Outbox:
    def __init__(self,root,profile):
        if not re.fullmatch(r"[a-z][a-z0-9_]{1,39}",profile) or profile in ("actual","vidura"):raise ValueError("active profile")
        self.profile=profile;self.path=Path(root)/profile/"outbox.sqlite3";self.path.parent.mkdir(parents=True,exist_ok=True)
    def _all(self,j):
        old=rows(j);alerts={}
        for seq,k,p,h in old:
            if p.get("profile")!=self.profile:raise ValueError("foreign outbox record")
            if k=="research_alert":
                if p["id"] in alerts:raise ValueError("duplicate alert")
                alerts[p["id"]]={**p,"status":"BLOCKED_NOT_READY","followups":[]}
            elif k=="followup":
                a=alerts[p["id"]];a["followups"].append(p)
                if p["kind"]=="expiry":a["status"]="EXPIRED"
            else:raise ValueError("invalid outbox event")
        return old,alerts
    def enqueue(self,alert):
        if alert.profile!=self.profile:raise ValueError("foreign alert")
        j=Journal(self.path)
        try:
            old,alerts=self._all(j)
            if alert.id not in alerts:append(j,"research_alert",{"id":alert.id,"profile":self.profile,"alert":alert},old)
        finally:j.close()
        return alert.id
    def expire(self,asof):
        aware(asof);j=Journal(self.path)
        try:
            old,alerts=self._all(j)
            for id,a in alerts.items():
                if a["status"]!="EXPIRED" and datetime.fromisoformat(a["alert"]["expires_at"])<=asof:
                    append(j,"followup",{"id":id,"profile":self.profile,"kind":"expiry","at":asof,"reason":"Research idea expired; no action."},old)
                    old=rows(j)
        finally:j.close()
    def followup(self,id,at,kind,note,evidence):
        aware(at)
        if kind not in {"stop_touched","target_touched","data_invalidated","review"} or not note.strip() or len(note)>500 or not evidence or any(not e.synthetic or not e.usable_at(at) for e in evidence):raise ValueError("dated fixture follow-up required")
        j=Journal(self.path)
        try:
            old,alerts=self._all(j)
            if id not in alerts or alerts[id]["status"]=="EXPIRED" or at<datetime.fromisoformat(alerts[id]["alert"]["generated_at"]) or at>=datetime.fromisoformat(alerts[id]["alert"]["expires_at"]):raise ValueError("inactive idea")
            if any(x["kind"]==kind for x in alerts[id]["followups"]):return
            append(j,"followup",{"id":id,"profile":self.profile,"kind":kind,"at":at,"reason":note,"sources":evidence},old)
        finally:j.close()
    def list(self):
        j=Journal(self.path)
        try:return tuple(self._all(j)[1].values())
        finally:j.close()
    def deliver(self,*args,**kwargs):
        raise PermissionError("Outbound Telegram disabled until readiness, data rights, owner recipient and integration approvals.")

    def observe_quote(self,id,quote,asof,rights):
        """Generate local follow-up from dated verified synthetic quote, not opinion."""
        aware(asof)
        if not quote.evidence.synthetic or not quote.evidence.usable_at(asof) or not 0<=(asof-quote.at).total_seconds()<=120:
            raise ValueError("stale, future or real quote")
        from .access import Use
        r=rights.get(quote.evidence.rights_id)
        if not r or r.id!=quote.evidence.rights_id or r.provider!="synthetic" or not r.allows(Use.PAPER):raise PermissionError("unverified quote rights")
        self.expire(asof)
        a=next((x for x in self.list() if x["id"]==id),None)
        if a is None:raise LookupError("missing research idea")
        if a["status"]=="EXPIRED":return "EXPIRED"
        v=a["alert"]
        if quote.isin!=v["isin"]:raise ValueError("foreign quote")
        if quote.last<=D(v["stop"]):kind="stop_touched"
        elif quote.last>=D(v["target"]):kind="target_touched"
        else:return "NO_TOUCH"
        self.followup(id,asof,kind,"Fictional quoted level touched; not a confirmed execution.",(quote.evidence,))
        return kind

def telegram_preview(record):
    """Plain-text local preview; never sends. No raw licensed data or account secrets."""
    a=record["alert"]
    if a["stage"]!="NOT_READY" or a["probability"] is not None:raise ValueError("unverified preview")
    text=[f"MONSTERA | {a['profile']} | SYNTHETIC / NOT READY",f"{a['symbol']} | {a['horizon']}",
        f"Entry {a['entry_low']}–{a['entry_high']} | stop {a['stop']} | target {a['target']}",
        f"Virtual qty {a['quantity']} | duration {a['duration_sessions']} sessions | probability unavailable",
        f"Generated {a['generated_at']} | expiry {a['expires_at']}",f"Status {record['status']} | Telegram delivery blocked",
        "FOR: "+"; ".join(a['pro']),"AGAINST: "+"; ".join(a['contra']),
        "SOURCE: "+"; ".join(e['source']+" "+e['url']+" "+e['available_at'] for e in a['sources'])]
    return "\n".join(text)
