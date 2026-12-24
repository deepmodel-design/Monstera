"""Pure replay component for durable fictional scaling plans in reconciliation journal."""
from dataclasses import replace
from decimal import Decimal as D
from .contracts import digest,Horizon,canonical
from .scaling import Plan,State,Conditions,preview
from .trader_risk import ident
from .central_risk import Intent
from .allocation import risk_for

EXIT_TEMPLATES={"staged_exit","profit_booking","trailing_exit"}

def plan_key(p):
    return (p.strategy,p.version,p.horizon,p.symbol,
            "reduce" if p.template in EXIT_TEMPLATES else "increase",p.lot_id)

def action_key(a):
    i=a.intent
    return (i.strategy,i.version,i.horizon,i.symbol,i.direction,i.lot_id)

class ScaleBook:
    def __init__(self):
        self.plans={};self.states={};self.links={};self.consumed_fills={}
        self.review_required=set();self.retired=set();self.review_refs=set()

    def register(self,p):
        if type(p) is not Plan:raise ValueError("typed fixture plan required")
        if p.sha256 in self.plans or any(x.ref==p.ref or plan_key(x)==plan_key(p) for x in self.plans.values()):
            raise ValueError("duplicate or overlapping fixture plan")
        self.plans[p.sha256]=p;self.states[p.sha256]=State(p.sha256)

    def active_link(self,key):
        return any(v["plan_sha256"]==key and not v["closed"] for v in self.links.values())

    def prepare(self,key,intent,pool,obs,now,conditions):
        if key not in self.plans or key in self.review_required or key in self.retired:
            raise PermissionError("fixture plan unavailable or requires review")
        if self.active_link(key):raise PermissionError("previous linked action must be reconciled or closed")
        p=preview(self.plans[key],self.states[key],intent,pool,obs,now,conditions)
        if p["proposed"] is None:raise PermissionError("fixture scale preview veto: "+",".join(p["reasons"]))
        return p

    def ensure_linked(self,actions,links=None):
        links=links or {}
        keys={plan_key(p):k for k,p in self.plans.items()}
        for a in actions:
            k=keys.get(action_key(a))
            if k is not None and k!=links.get(a.ref):raise PermissionError("registered fixture sleeve requires linked scale action")

    def link(self,key,prepared,action,source):
        if self.active_link(key) or action.ref in self.links:raise ValueError("duplicate active scale link")
        s=self.states[key];p=self.plans[key]
        i=prepared["proposed"]
        if (prepared["plan_sha256"]!=key or prepared["state_sha256"]!=digest(s)
            or prepared["stage"]!=s.stage or not 0<action.intent.value<=i.value
            or any(getattr(action.intent,k)!=getattr(i,k) for k in Intent.__dataclass_fields__ if k not in ("value","risk"))
            or action.intent.risk!=(risk_for(i,action.intent.value) if i.direction=="increase" else D(0))
            or action.quantity*action.quote>action.intent.value
            or action.source_sha256!=digest(source) or plan_key(p)!=action_key(action)):
            raise ValueError("scale link does not match exact preview/action/source")
        self.links[action.ref]={"plan_sha256":key,"stage":s.stage,"preview_sha256":prepared["preview_sha256"],
            "source_sha256":action.source_sha256,"observation_at":prepared["observation_at"],
            "reserved":action.quantity*action.quote,"consumed":D(0),"closed":False}
        # Even an unfilled linked action consumes the observation, not capacity.
        self.states[key]=replace(s,last_at=prepared["observation_at"])

    def issue(self,f,ref):
        if ref not in self.links:return None
        link=self.links[ref];key=link["plan_sha256"];s=self.states[key];p=self.plans[key]
        if f.ref in self.consumed_fills:return "scale_fill_already_consumed"
        if link["closed"]:return "scale_link_closed_requires_review"
        if key in self.review_required or key in self.retired:return "scale_plan_requires_review"
        if s.stage!=link["stage"]:return "scale_stage_changed"
        value=f.quantity*f.price
        if link["consumed"]+value>link["reserved"] or s.consumed+value>p.caps()[s.stage]:
            return "scale_capacity_exceeded"
        return None

    def consume(self,f,ref,action):
        if ref not in self.links:
            # A late pre-plan action can alter the exact sleeve after registration.
            # Preserve that explicit fixture fill, but stop the plan for review.
            for key,p in self.plans.items():
                if key not in self.retired and plan_key(p)==action_key(action):self.review_required.add(key)
            return
        if self.issue(f,ref):raise ValueError("invalid fixture scale consumption")
        link=self.links[ref];key=link["plan_sha256"];s=self.states[key];p=self.plans[key]
        value=f.quantity*f.price;total=s.consumed+value
        done=total==p.caps()[s.stage]
        self.states[key]=State(key,s.stage+int(done),D(0) if done else total,s.last_at,s.receipts+(f.ref,))
        self.consumed_fills[f.ref]={"plan_sha256":key,"action_ref":ref,"stage":link["stage"],"value":value}
        link["consumed"]+=value
        if link["consumed"]==link["reserved"]:link["closed"]=True

    def close(self,ref,review_ref,action_status):
        ident(review_ref)
        link=self.links.get(ref)
        if link is None or link["closed"] or review_ref in self.review_refs:
            raise ValueError("invalid scale closure")
        if action_status in ("pending","accepted","partial"):
            raise PermissionError("open action cannot release scale capacity")
        link["closed"]=True;self.review_refs.add(review_ref)

    def void(self,fill_ref):
        r=self.consumed_fills.get(fill_ref)
        if r is not None:self.review_required.add(r["plan_sha256"])

    def retire(self,key,review_ref):
        ident(review_ref)
        if key not in self.review_required or key in self.retired or review_ref in self.review_refs:
            raise ValueError("invalid plan retirement")
        if self.active_link(key):raise PermissionError("close remaining links before retirement")
        self.retired.add(key);self.review_required.remove(key);self.review_refs.add(review_ref)

    def report(self):
        return {"plans":[{"plan":p,"state":self.states[k],"review_required":k in self.review_required,
                  "retired":k in self.retired} for k,p in sorted(self.plans.items())],
                "links":dict(sorted(self.links.items())),"consumed_fills":dict(sorted(self.consumed_fills.items())),
                "review_required":sorted(self.review_required)}
