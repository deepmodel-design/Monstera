"""Append-only fictional local alert reconciliation, not a live transport.

Delivery evidence is explicitly separate from enqueue, transport acceptance,
recipient acknowledgment, execution and fresh research. No external address,
real data, actual trades, actionable signal or automatic retry is permitted.
"""
from dataclasses import dataclass
from datetime import datetime,timedelta
from collections import Counter
from pathlib import Path
from .contracts import Horizon,digest,aware
from .forecast_research import ACTIVE
from .review_protocol import plain,sha,time_value
from .journal import Journal
from .ledger import rows,append
from .runner import lease

SCHEMA="fictional-restart-reconciliation-v1"
AT=datetime.fromisoformat("2026-12-24T04:00:00+00:00")
MIN=timedelta(minutes=1)
MAX_REVIEW_AGE=MIN
EVENT_KINDS=("issue","attempt","accepted","delivered","acknowledged","offline","restart")
VARIANTS=("complete","missing-acceptance","late-receipt","foreign-receipt","stale-review","duplicate-replay")
POLICY={"mode":"fixture_forecast_only","actual_transport_enabled":False,
        "dedupe":"profile, frozen forecast digest, event kind, route, opaque recipient",
        "attempt":"persist attempt before any hypothetical transport; uncertain attempts never retried",
        "restart":"old issues never sent again; summary only. New issue requires post-restart fresh review and new identity",
        "receipt":"transport acceptance is not delivery; delivery is not acknowledgment; none proves trading",
        "review_fresh_seconds":60,"actionable":False,"promotion_allowed":False}

@dataclass(frozen=True,slots=True)
class Notice:
    profile:str
    horizon:Horizon
    forecast_digest:str
    kind:str
    route:str
    recipient:str
    issued:datetime
    expiry:datetime
    review_at:datetime
    review_digest:str
    def __post_init__(self):
        if self.profile not in ACTIVE or type(self.horizon) is not Horizon or self.kind not in ("forecast_preview","material_update"):
            raise ValueError("typed fictional forecast notice")
        if self.route not in ("fixture_private","fixture_local") or self.recipient!="FICT_OWNER":
            raise PermissionError("no real route or recipient")
        sha(self.forecast_digest);sha(self.review_digest)
        for t in (self.issued,self.expiry,self.review_at):aware(t)
        if not self.review_at<=self.issued<self.expiry:raise ValueError("invalid notice chronology")
        max_age=timedelta(minutes=10 if self.horizon==Horizon.INTRADAY else 120)
        if self.expiry-self.issued>max_age:raise ValueError("expiry exceeds horizon deadline")
        if self.review_digest!=digest((self.profile,self.horizon,self.forecast_digest,self.review_at)):
            raise ValueError("unbound review")
    @property
    def id(self):return digest((self.profile,self.horizon,self.forecast_digest,self.kind,self.route,self.recipient))
    @classmethod
    def parse(cls,r):
        return cls(r["profile"],Horizon(r["horizon"]),r["forecast_digest"],r["kind"],r["route"],r["recipient"],
                   time_value(r["issued"]),time_value(r["expiry"]),time_value(r["review_at"]),r["review_digest"])

def ev(kind,at,notice=None,**p):
    aware(at)
    if kind not in EVENT_KINDS:raise ValueError("unknown event kind")
    data=plain({"kind":kind,"at":at,"notice_id":notice.id if notice else None,**p})
    return {**data,"event_digest":digest(data)}

class Reconciliation:
    def __init__(self,notices):
        if type(notices) is not tuple or any(type(n) is not Notice for n in notices):raise ValueError("typed immutable roster")
        self.roster={n.id:n for n in notices}
        if len(self.roster)!=len(notices):raise ValueError("duplicate logical notices")
        self.states={};self.events={};self.receipts={};self.online=True
        self.last=None;self.restart_at=None;self.outages=[];self.open_outage=None
        self.rejections=[]
    def apply(self,event):
        r=dict(event);identity=r.pop("event_digest",None)
        if identity!=digest(r):raise ValueError("changed event evidence")
        if identity in self.events:
            return "idempotent"
        kind=r["kind"];now=time_value(r["at"]);nid=r["notice_id"]
        if kind not in EVENT_KINDS or (self.last and now<self.last):raise ValueError("foreign or reordered event")
        def seal():
            self.events[identity]=event;self.last=now
        if kind=="offline":
            if set(r)!={"kind","at","notice_id"} or nid is not None or not self.online:raise ValueError("invalid offline boundary")
            self.online=False;self.open_outage=now;seal();return "recorded"
        if kind=="restart":
            if set(r)!={"kind","at","notice_id"} or nid is not None or self.online or self.open_outage is None or now<=self.open_outage:
                raise ValueError("invalid restart boundary")
            self.outages.append((self.open_outage,now));self.open_outage=None;self.online=True;self.restart_at=now;seal();return "recorded"
        if nid not in self.roster:raise ValueError("foreign notice reference")
        n=self.roster[nid]
        allowed={"kind","at","notice_id"}
        if kind=="issue":
            if set(r)!=allowed|{"notice_digest"} or r["notice_digest"]!=digest(n) or now!=n.issued or nid in self.states:
                raise ValueError("changed or duplicate issue")
            issue_reasons=[]
            if not self.online:issue_reasons.append("offline_at_issue")
            if n.issued-n.review_at>MAX_REVIEW_AGE:issue_reasons.append("stale_review")
            if self.restart_at and n.review_at<self.restart_at:issue_reasons.append("review_precedes_restart")
            # Never issue a different event kind/route for a pre-restart forecast as a fresh candidate.
            if self.restart_at and any(s["notice"].profile==n.profile and s["notice"].forecast_digest==n.forecast_digest and
                                       s["notice"].issued<self.restart_at for s in self.states.values()):
                issue_reasons.append("forecast_predates_restart")
            self.states[nid]={"notice":n,"eligible_at_issue":not issue_reasons,"issue_reasons":issue_reasons,"attempt":None,"accepted":None,
                              "delivered":None,"acknowledged":None}
            seal();return "recorded"
        if nid not in self.states:raise ValueError("notice not issued")
        s=self.states[nid]
        if kind=="attempt":
            if set(r)!=allowed:raise ValueError("unexpected attempt fields")
            if s["attempt"] is not None:raise ValueError("repeat transport attempt forbidden")
            if not self.online or not s["eligible_at_issue"] or not n.issued<=now<n.expiry or (self.restart_at and n.issued<self.restart_at):
                raise PermissionError("stale/offline/unreviewed attempt suppressed")
            s["attempt"]=now;seal();return "recorded"
        # Receipt processing may occur after a disconnect or expiration. Never resend.
        if kind in ("accepted","delivered","acknowledged"):
            if set(r)!=allowed|{"transport_id","observed_at"}:raise ValueError("unexpected receipt fields")
            tr=r["transport_id"];sha(tr);observed=time_value(r["observed_at"])
            if observed>now or s["attempt"] is None or observed<s["attempt"]:raise ValueError("premature receipt")
            if kind=="accepted":
                if s["accepted"] is not None or (tr in self.receipts and self.receipts[tr]!=nid):raise ValueError("duplicate or foreign transport receipt")
                self.receipts[tr]=nid;s["accepted"]={"transport_id":tr,"observed_at":observed,"received_at":now}
            else:
                pred="accepted" if kind=="delivered" else "delivered"
                if s[pred] is None or s[pred]["transport_id"]!=tr or self.receipts.get(tr)!=nid or observed<s[pred]["observed_at"] or s[kind] is not None:
                    raise ValueError("foreign, premature or duplicate receipt")
                s[kind]={"transport_id":tr,"observed_at":observed,"received_at":now}
            seal();return "recorded"
        raise ValueError("unknown transition")
    def summary(self,asof):
        aware(asof)
        if self.last and asof<self.last:raise ValueError("summary before sealed history")
        report=[]
        for nid,n in self.roster.items():
            if n.issued>asof:continue
            s=self.states.get(nid);expired=asof>=n.expiry;old=bool(self.restart_at and n.issued<self.restart_at)
            if s is None:status="missing_issue_evidence"
            elif s["acknowledged"]:status="acknowledged_historical"
            elif s["delivered"]:status="delivered_unacknowledged"
            elif s["accepted"]:status="accepted_delivery_unknown"
            elif s["attempt"]:status="attempt_outcome_unknown"
            elif old or expired or not s["eligible_at_issue"]:status="missed_or_suppressed"
            else:status="fresh_local_preview_only"
            if s and s["delivered"]:
                late=s["delivered"]["received_at"]>=n.expiry or s["delivered"]["observed_at"]>=n.expiry
            else:late=False
            reasons=list(s["issue_reasons"]) if s else ["missing_issue_evidence"]
            if old:reasons.append("pre_restart_issue")
            if expired:reasons.append("expired")
            if status=="attempt_outcome_unknown":reasons.append("no_acceptance_receipt")
            if status=="accepted_delivery_unknown":reasons.append("no_delivery_receipt")
            report.append({"notice_id":nid,"profile":n.profile,"horizon":n.horizon,"issued":n.issued,"expiry":n.expiry,
                           "status":status,"reasons":reasons,"expired":expired,"pre_restart_issue":old,"late_delivery_receipt":late,
                           "delivery_established":bool(s and s["delivered"]),
                           "acknowledgment_established":bool(s and s["acknowledged"]),
                           "old_or_uncertain_retry_allowed":False,"actual_execution_confirmed":False,
                           "actionable":False,"promotion_allowed":False})
        return plain({"asof":asof,"online_fixture":self.online,"outages":self.outages,"open_outage":self.open_outage,
                      "last_restart":self.restart_at,"notices":report,"counts":Counter(x["status"] for x in report),
                      "rejected_fixture_events":self.rejections,"actual_transport":False,"actual_data":False,"readiness":"NOT_READY",
                      "external_delivery_allowed":False,"actual_trades_inferred":False,"promotion_allowed":False})

def fixture(variant):
    if variant not in VARIANTS:raise ValueError("unknown fixture variant")
    notices=[];events=[];probes=[]
    def notice(p,name,issued,expiry,review=None,forecast=None,kind="forecast_preview",route="fixture_private"):
        r=issued if review is None else review;f=forecast or digest((p,name))
        n=Notice(p,Horizon.INTRADAY,f,kind,route,"FICT_OWNER",AT+issued*MIN,AT+expiry*MIN,AT+r*MIN,
                 digest((p,Horizon.INTRADAY,f,AT+r*MIN)))
        notices.append(n)
        return n
    def add(k,t,n=None,**p):
        events.append(ev(k,AT+t*MIN,n,**p))
    def issue(n):add("issue",int((n.issued-AT)/MIN),n,notice_digest=digest(n))
    def receipt(kind,t,n,obs,tr=None):add(kind,t,n,transport_id=tr or digest(("transport",n.id)),observed_at=AT+obs*MIN)
    # All profiles have independent notices; no portfolio or execution is represented.
    for p in ACTIVE:
        ack=notice(p,"ack",0,6);unack=notice(p,"delivery",0,6);accepted=notice(p,"accepted",0,6)
        unknown=notice(p,"unknown",0,6);queued=notice(p,"queued",3,9);offline=notice(p,"offline",5,10)
        fresh=notice(p,"fresh",8,15,review=5 if variant=="stale-review" else 8)
        dup=notice(p,"same-forecast-new-event",8,15,forecast=queued.forecast_digest,kind="material_update")
        fresh_preview=notice(p,"fresh-preview",8,15,route="fixture_local")
        missing=notice(p,"missing-issue",3,9)
        for n in (ack,unack,accepted,unknown,queued,offline,fresh,dup,fresh_preview):issue(n)
        for n in (ack,unack,accepted,unknown):add("attempt",1,n)
        for n in (ack,unack,accepted):
            if variant=="missing-acceptance" and n==accepted:continue
            receipt("accepted",2,n,2)
        receipt("delivered",3,ack,3);receipt("acknowledged",4,ack,4)
        if variant!="late-receipt":receipt("delivered",3,unack,3)
        else:receipt("delivered",9,unack,7)
        if variant=="foreign-receipt":
            # A wrong receipt is challenged rather than trusted.
            probes.append(ev("delivered",AT+9*MIN,accepted,transport_id=digest(("transport",ack.id)),observed_at=AT+7*MIN))
        if variant=="duplicate-replay":
            probes.append(ev("attempt",AT+9*MIN,unknown))
        # After restart, retries of every old issue, and old forecast dressed up
        # as a new event, must be rejected.
        for n in (ack,unack,accepted,unknown,queued,offline,dup,missing):
            probes.append(ev("attempt",AT+9*MIN,n))
        if variant=="stale-review":probes.append(ev("attempt",AT+9*MIN,fresh))
        else:add("attempt",9,fresh)
    add("offline",4);add("restart",7)
    # Stable event ordering at equal timestamps follows listed source ordering;
    # offline boundary placed after contemporaneous events at minute 4.
    events.sort(key=lambda e:time_value(e["at"]))
    return plain({"schema":SCHEMA,"variant":variant,"policy":POLICY,"notice_roster":notices,
                  "events":events,"reject_probes":probes,"summary_at":AT+9*MIN,"actual_data":False,"promotion_allowed":False})

def run(root,phase="audit",variant="complete"):
    root=Path(root)
    if phase not in ("audit","status") or root.is_symlink():raise ValueError("invalid alert state")
    root.mkdir(parents=True,exist_ok=True);path=root/"missed-alerts.sqlite3"
    with lease(root/"missed-alerts.lock"):
        if any(x.name not in {"missed-alerts.sqlite3","missed-alerts.lock"} or x.is_symlink() for x in root.iterdir()):
            raise ValueError("foreign alert state")
        if phase=="status" and not path.exists():raise ValueError("missing alert journal")
        j=Journal(path)
        try:
            old=rows(j);spec=fixture(variant);expected=[("plan",spec)]+[("event",e) for e in spec["events"]]
            if len(old)>len(expected)+1 or (phase=="status" and len(old)!=len(expected)+1):raise ValueError("incomplete alert journal")
            def seal(i,kind,val):
                nonlocal old
                if len(old)==i:append(j,kind,val,old);old=rows(j)
                elif old[i][1]!=kind or old[i][2]!=val:raise ValueError("changed sealed alert evidence")
            seal(0,"plan",spec);r=Reconciliation(tuple(Notice.parse(x) for x in spec["notice_roster"]))
            for i,e in enumerate(spec["events"],1):
                result=r.apply(e)
                if result!="recorded":raise ValueError("duplicate in predeclared event source")
                seal(i,"event",e)
                if r.apply(e)!="idempotent":raise ValueError("event replay not idempotent")
            for e in spec["reject_probes"]:
                try:r.apply(e)
                except (ValueError,PermissionError) as exc:r.rejections.append({"event_digest":e["event_digest"],"reason":str(exc)})
                else:raise ValueError("unsafe probe accepted")
            result=r.summary(time_value(spec["summary_at"]));seal(len(expected),"summary",result)
            return {"plan":spec,"summary":result,"actual_data":False,"promotion_allowed":False}
        finally:j.close()
