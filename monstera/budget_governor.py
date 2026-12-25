"""Fixture-only resource reservation and mandatory coverage governor.

Reservations precede role-double construction. Integer resource dimensions
are hypothetical QA limits, not provider usage, INR prices or authorization.
Unknown usage retains the reservation; over-cap receipt quarantines the run.
"""
from dataclasses import dataclass
from datetime import datetime,timedelta
from pathlib import Path
import argparse
from . import fresh_risk_binding as fresh,bound_review as bound,review_protocol as rev
from .contracts import canonical,digest,aware
from .forecast_research import ACTIVE
from .journal import Journal
from .ledger import rows,append
from .runner import lease

SCHEMA="fictional-budget-governor-v1"
VARIANTS=("complete","profile-review-cap","shared-review-cap","unknown-usage","overrun","underreported","stale")
FIRST=ACTIVE[0]

@dataclass(frozen=True,slots=True)
class Units:
    input_tokens:int
    output_tokens:int
    compute_ms:int
    def __post_init__(self):
        if any(type(n) is not int or not 0<=n<=10**12 for n in self.values):raise ValueError("bounded integer units required")
    @property
    def values(self):return self.input_tokens,self.output_tokens,self.compute_ms
    def __add__(self,o):return Units(*(a+b for a,b in zip(self.values,o.values)))
    def fits(self,cap):return all(a<=b for a,b in zip(self.values,cap.values))
    @classmethod
    def parse(cls,r):
        if type(r) is not dict or set(r)!=set(cls.__dataclass_fields__):raise ValueError("exact units")
        return cls(**r)

ZERO=Units(0,0,0)
CEIL={"primary":Units(1000,500,200),"sol":Units(800,400,300)}
USED={"primary":Units(700,350,140),"sol":Units(560,280,210)}

@dataclass(frozen=True,slots=True)
class Work:
    profile:str
    case:str
    case_digest:str
    model_version:str
    stage:str
    prerequisite:str
    ceiling:Units
    issued:datetime
    deadline:datetime
    def __post_init__(self):
        if self.profile not in ACTIVE or self.stage not in rev.STAGES or type(self.ceiling) is not Units:raise ValueError("typed role work required")
        for h in (self.case,self.case_digest,self.prerequisite):rev.sha(h)
        if not self.model_version.startswith(("ridge-","fixture-")):raise ValueError("fictional model only")
        if self.ceiling!=CEIL[self.stage.split("-")[0]]:raise ValueError("unapproved work cap")
        aware(self.issued);aware(self.deadline)
        if self.issued>=self.deadline:raise ValueError("invalid work deadline")
    @property
    def id(self):return digest(self)

class Governor:
    def __init__(self,profile_caps,shared_cap,cases,emit=lambda *_:None):
        if set(profile_caps)!=set(ACTIVE) or any(type(v) is not Units for v in profile_caps.values()) or type(shared_cap) is not Units:
            raise ValueError("explicit four profile and shared caps")
        if type(cases) is not dict or not cases or any(type(c) is not rev.Case or k!=c.key for k,c in cases.items()):
            raise ValueError("sealed typed case roster required")
        self.cases=dict(cases)
        self.caps=dict(profile_caps);self.shared=shared_cap;self.emit=emit
        self.units={};self.last=None;self.halted=False
    def event(self,kind,w,at,**details):
        aware(at)
        if self.last and at<self.last:raise ValueError("reordered resource event")
        # Persist/verify reservation or attempt before fixture result creation.
        self.emit(kind,rev.plain({"id":w.id,"work":w,"at":at,**details}))
        self.last=at
    def totals(self,profile=None):
        spent=ZERO;held=ZERO
        for r in self.units.values():
            w=r["work"]
            if profile is not None and w.profile!=profile:continue
            if r["status"] in ("reserved","started","unknown","overrun_quarantine","meter_mismatch_quarantine"):held=held+w.ceiling
            if r["status"] in ("consumed","consumed_late"):spent=spent+r["used"]
        return spent,held
    def can_reserve(self,w):
        p,h=self.totals(w.profile);s,g=self.totals()
        return (p+h+w.ceiling).fits(self.caps[w.profile]),(s+g+w.ceiling).fits(self.shared)
    def reserve(self,w,at,prerequisite_ok=True):
        if type(w) is not Work or w.id in self.units or type(prerequisite_ok) is not bool:
            raise ValueError("duplicate or invalid reservation")
        c=self.cases.get(w.case)
        if c is None or (w.profile,w.case_digest,w.model_version,w.issued,w.deadline)!=(c.profile,c.fingerprint,c.model_version,c.issued,c.deadline):
            raise ValueError("foreign or changed case/model/deadline")
        # one logical work item per role stage; cannot mint a new digest with
        # altered model, evidence, cap, prior result, or deadline to retry.
        if any((q["work"].profile,q["work"].case,q["work"].stage)==(w.profile,w.case,w.stage) for q in self.units.values()):
            raise ValueError("logical work already considered")
        p,s=self.can_reserve(w)
        reason=("quarantined" if self.halted else "missing_prerequisite" if not prerequisite_ok else
             "outside_deadline" if not w.issued<=at<w.deadline else "profile_cap" if not p else "shared_cap" if not s else None)
        self.event("defer" if reason else "reserve",w,at,reason=reason)
        self.units[w.id]={"work":w,"status":"deferred" if reason else "reserved","reason":reason,"reserved_at":at,"used":None}
        return reason is None
    def state(self,w,status):
        if type(w) is not Work or w.id not in self.units or self.units[w.id]["work"]!=w or self.units[w.id]["status"]!=status:
            raise ValueError("invalid or foreign resource transition")
        return self.units[w.id]
    def start(self,w,at):
        r=self.state(w,"reserved")
        if self.halted or not r["reserved_at"]<=at<w.deadline:
            self.event("cancel_before_start",w,at,reason="halt_or_deadline")
            r.update(status="deferred",reason="halt_or_deadline")
            return False
        self.event("start",w,at);r.update(status="started",start=at);return True
    def unknown(self,w,at):
        r=self.state(w,"started")
        if at<r["start"]:raise ValueError("premature usage")
        self.event("unknown_usage",w,at);r.update(status="unknown",reason="usage_unknown")
    def finish(self,w,at,used,result_digest,receipt):
        r=self.state(w,"started")
        if type(used) is not Units or at<r["start"]:raise ValueError("invalid usage")
        rev.sha(result_digest);rev.sha(receipt)
        if receipt!=digest((w.id,at,used,result_digest)):raise ValueError("foreign usage receipt")
        if not used.fits(w.ceiling):
            # A claimed excess cannot be counted as safely within limits. Hold
            # the entire reservation and halt; actual consumption is unverified.
            self.event("overrun_quarantine",w,at,claimed=used,receipt=receipt,result_digest=result_digest)
            r.update(status="overrun_quarantine",reason="reported_over_cap",claimed=used);self.halted=True;return False
        if used!=USED[w.stage.split("-")[0]]:
            self.event("meter_mismatch_quarantine",w,at,claimed=used,receipt=receipt,result_digest=result_digest)
            r.update(status="meter_mismatch_quarantine",reason="fixture_meter_mismatch",claimed=used)
            self.halted=True;return False
        late=at>=w.deadline
        self.event("consume",w,at,used=used,receipt=receipt,result_digest=result_digest,late=late)
        r.update(status="consumed_late" if late else "consumed",used=used,result_digest=result_digest)
        return not late
    def summary(self):
        def scope(profile=None):
            u,h=self.totals(profile);cap=self.shared if profile is None else self.caps[profile]
            if not (u+h).fits(cap):raise ValueError("budget commitments exceeded")
            return {"consumed_fixture":u,"held_fixture":h,"cap_fixture":cap,
                    "remaining_fixture":Units(*(c-a-b for c,a,b in zip(cap.values,u.values,h.values)))}
        return rev.plain({"shared":scope(),"profiles":{p:scope(p) for p in ACTIVE},"quarantined":self.halted,
            "work":[{"work":q["work"],"id":i,"status":q["status"],"reason":q["reason"],"used":q["used"],"claimed":q.get("claimed"),
                     "result_digest":q.get("result_digest")} for i,q in sorted(self.units.items())],
            "uncertain_or_overcap_fixture_usage":any(q["status"] in ("unknown","overrun_quarantine","meter_mismatch_quarantine") for q in self.units.values()),
            "actual_model_calls":0,"actual_bill":None,"monetary_authorization":False})


def budget_caps(variant):
    if variant not in VARIANTS:raise ValueError("unknown budget variant")
    caps={p:Units(4000,2000,2000) for p in ACTIVE};shared=Units(16000,8000,8000)
    if variant=="profile-review-cap":caps[FIRST]=Units(1000,500,200)
    if variant=="shared-review-cap":shared=Units(4400,2200,1160)
    return caps,shared


def plan_for(upstream,variant,review_variant):
    caps,shared=budget_caps(variant);role_plan=bound.prepare(upstream,review_variant)
    return rev.plain({"schema":SCHEMA,"variant":variant,"role_plan":role_plan,
        "profile_caps":caps,"shared_cap":shared,"ceiling":CEIL,
        "meter_assumptions":"Constructed role-double integer input/output token and compute-millisecond envelopes; not measured AI usage, vendor rates or INR charges.",
        "actual_data":False,"actual_model_calls":0,"promotion_allowed":False})


def execute(plan,emit=lambda *_:None):
    if plan["schema"]!=SCHEMA or plan["variant"] not in VARIANTS or plan["ceiling"]!=rev.plain(CEIL):raise ValueError("foreign budget policy")
    caps,shared=budget_caps(plan["variant"])
    if plan["profile_caps"]!=rev.plain(caps) or plan["shared_cap"]!=rev.plain(shared):
        raise ValueError("changed resource ceilings")
    role_plan=plan["role_plan"];state=rev.State(role_plan["role_roster"])
    governor=Governor({p:Units.parse(x) for p,x in plan["profile_caps"].items()},Units.parse(plan["shared_cap"]),state.cases,emit)
    variant=plan["variant"];coverage=[]
    for stage_idx,stage in enumerate(rev.STAGES):
        attempt=int(stage[-1]);primary=stage.startswith("primary")
        if stage=="primary-1":expected=set(state.cases)
        elif stage=="primary-2":expected={k for k,r in state.r[1].items() if not r.agree}
        else:expected=set(state.required[attempt])
        # All expected role work is made explicit even if prior work missing.
        requests=[]
        for k in sorted(expected):
            c=state.cases[k];dep=None
            if stage=="primary-1":dep=c.evidence
            elif primary:
                prior=state.r[1].get(k);dep=prior.fingerprint if prior else None
            else:
                p=state.p[attempt].get(k);dep=p.fingerprint if p else None
            w=Work(c.profile,k,c.fingerprint,c.model_version,stage,
                   dep or digest(("missing-prerequisite",c.fingerprint,stage)),CEIL[stage.split("-")[0]],c.issued,c.deadline)
            base=rev.time_value(role_plan["links"][k]["evaluated"])+timedelta(seconds=30*(stage_idx+1))
            if variant=="stale":base=c.deadline+timedelta(seconds=30*(stage_idx+1))
            requests.append((w,base,dep is not None))
        # Fixed fixture has common issue clock for all four active profiles.
        if len({at for _,at,_ in requests})>1:raise ValueError("nonuniform fixture work clock")
        ready=[]
        for w,at,ok in requests:
            if governor.reserve(w,at-timedelta(seconds=2),ok):ready.append((w,at))
        started=[]
        for w,at in ready:
            if governor.start(w,at-timedelta(seconds=1)):started.append((w,at))
        # No model calls; the deterministic role double is constructed only
        # AFTER each accepted reservation and start was emitted/sealed.
        candidates={x["case"]:x for x in bound.stage_records(role_plan,state,stage,{w.case for w,_ in started})} if started else {}
        records=[]
        for w,at in started:
            r=candidates.get(w.case)
            if r is None or (variant=="unknown-usage" and w.profile==FIRST and stage=="primary-1"):
                governor.unknown(w,at);continue
            used=USED[stage.split("-")[0]]
            if variant=="overrun" and w.profile==FIRST and stage=="primary-1":used=Units(1001,350,140)
            if variant=="underreported" and w.profile==FIRST and stage=="primary-1":used=ZERO
            # Meter is constructed; a foreign/delayed fixture result still
            # cannot bypass role-protocol validation in State.advance.
            fp=digest(r);receipt=digest((w.id,at,used,fp))
            if governor.finish(w,at,used,fp,receipt):records.append(r)
        records.sort(key=lambda r:r["case"]);state.advance(stage,records)
        valid=state.p[attempt] if primary else state.r[attempt]
        row=rev.plain({"stage":stage,"required":sorted(expected),"submitted":sorted(r["case"] for r in records),
            "valid":sorted(valid),"missing_or_invalid":sorted(expected-set(valid)),
            "issues":state.issues[stage]})
        coverage.append(row);emit("role_stage",rev.plain({"coverage":row,"records":records}))
    r=bound.summarize(role_plan,state);summary=governor.summary()
    missing=sum(len(x["missing_or_invalid"]) for x in coverage)
    return rev.plain({"schema":SCHEMA,"plan_digest":digest(plan),"budget":summary,"coverage":coverage,
        "required_work_count":sum(len(x["required"]) for x in coverage),
        "valid_work_count":sum(len(x["valid"]) for x in coverage),"missing_required_work":missing,
        "coverage_complete":missing==0,"role_binding":r,"actual_data":False,"actual_model_calls":0,
        "readiness":"NOT_READY","preview_allowed":False,"promotion_allowed":False})


def run(root,phase="audit",variant="complete",review_variant="agree",upstream_variant="complete"):
    root=Path(root)
    if phase not in ("audit","status") or root.is_symlink() or variant not in VARIANTS:raise ValueError("invalid budget run")
    root.mkdir(parents=True,exist_ok=True);db=root/"budget-governor.sqlite3"
    with lease(root/"budget-governor.lock"):
        if any(x.name not in {db.name,"budget-governor.lock","upstream"} or x.is_symlink() for x in root.iterdir()):
            raise ValueError("foreign budget state")
        if phase=="status" and not db.exists():raise ValueError("no resource journal")
        upstream=fresh.run(root/"upstream",phase,upstream_variant);plan=plan_for(upstream,variant,review_variant)
        j=Journal(db)
        try:
            old=rows(j);i=0
            def seal(kind,payload):
                nonlocal i,old
                if i==len(old):
                    if phase=="status":raise ValueError("incomplete budget journal")
                    append(j,kind,payload,old);old=rows(j)
                elif old[i][1:3]!=(kind,payload):raise ValueError("changed sealed budget evidence")
                i+=1
            seal("plan",plan);report=execute(plan,seal);seal("summary",report)
            if len(old)!=i:raise ValueError("foreign trailing budget records")
            return {"plan":plan,"report":report}
        finally:j.close()


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--state-dir",required=True);ap.add_argument("--phase",choices=("audit","status"),default="audit")
    ap.add_argument("--variant",choices=VARIANTS,default="complete")
    ap.add_argument("--review-variant",choices=bound.REVIEW_VARIANTS,default="agree")
    ap.add_argument("--upstream-variant",choices=bound.UPSTREAM_VARIANTS,default="complete")
    a=ap.parse_args()
    print(canonical(run(a.state_dir,a.phase,a.variant,a.review_variant,a.upstream_variant)))
