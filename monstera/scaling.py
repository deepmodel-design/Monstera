"""Version-bound fictional tranche lifecycle; no real quantity or filled position."""
from dataclasses import dataclass, replace
from decimal import Decimal as D
from .contracts import Horizon,digest
from .trader_risk import ident,amount,hash_ok
from .central_risk import FIXTURE_VERSIONS,Intent,observation_issues,Observation,tick,demo_inputs,CrisisState,evaluate
from .allocation import floor,risk_for
from .trader_risk import ProfileRegistry

MODE="FICTIONAL_SCALING"
# Immutable illustrative rule templates. No averaging-down template exists.
TEMPLATES={
    "single":(("entry",D(1)),),
    "fixed":(("entry",D(".50")),("fixed_add",D(".50"))),
    "conditional":(("entry",D(".40")),("conditional_add",D(".30")),("average_up",D(".30"))),
    "staged_exit":(("reduce",D(".40")),("reduce",D(".60"))),
    "profit_booking":(("profit",D(".50")),("reduce",D(".50"))),
    "trailing_exit":(("trailing",D(1)),),
}


@dataclass(frozen=True,slots=True)
class Plan:
    ref:str
    strategy:str
    version:int
    horizon:Horizon
    strategy_sha256:str
    profile_sha256:str
    symbol:str
    template:str
    total:D
    lot_id:str|None=None
    def __post_init__(self):
        for x in (self.ref,self.strategy,self.symbol):ident(x)
        if (type(self.version) is not int or not isinstance(self.horizon,Horizon)
            or FIXTURE_VERSIONS.get((self.strategy,self.version,self.horizon))!=self.strategy_sha256
            or not hash_ok(self.strategy_sha256) or not hash_ok(self.profile_sha256)
            or self.template not in TEMPLATES):
            raise ValueError("registered fixture plan only")
        amount(self.total,positive=True)
        if self.total!=floor(self.total) or self.total<D(".03"):raise ValueError("bounded cent-sized fixture target")
        if self.template in ("staged_exit","profit_booking","trailing_exit"):ident(self.lot_id)
        elif self.lot_id is not None:raise ValueError("entry plans do not specify an existing lot")
        if min(self.caps())<=0:raise ValueError("each fictional tranche must be positive")

    @property
    def sha256(self):return digest({"mode":MODE,"plan":self,"tranches":TEMPLATES[self.template]})

    def caps(self):
        result=[floor(self.total*f) for _,f in TEMPLATES[self.template]]
        result[-1]+=self.total-sum(result,D(0))
        return tuple(result)


@dataclass(frozen=True,slots=True)
class State:
    plan_sha256:str
    stage:int=0
    consumed:D=D(0)
    last_at:int=0
    receipts:tuple=()
    def __post_init__(self):
        if not hash_ok(self.plan_sha256) or type(self.stage) is not int or not 0<=self.stage<=3:
            raise ValueError("invalid fixture scale state")
        amount(self.consumed);tick(self.last_at)
        if self.consumed!=floor(self.consumed) or not isinstance(self.receipts,tuple) or len(set(self.receipts))!=len(self.receipts):raise ValueError("invalid receipt history")
        for r in self.receipts:ident(r)


@dataclass(frozen=True,slots=True)
class Conditions:
    observation_sha256:str
    thesis_valid:bool
    market_ok:bool
    trigger_met:bool
    price_relation:str
    profit_positive:bool
    loss_recovery:bool=False
    def __post_init__(self):
        if not hash_ok(self.observation_sha256) or self.price_relation not in ("up","flat","down","not_applicable"):
            raise ValueError("fixture evidence only")
        if any(type(x) is not bool for x in (self.thesis_valid,self.market_ok,self.trigger_met,self.profit_positive,self.loss_recovery)):
            raise ValueError("exact condition flags required")


def preview(plan,state,intent,pool,obs,now,conditions):
    if any(type(x) is not t for x,t in ((plan,Plan),(state,State),(intent,Intent),(obs,Observation),(conditions,Conditions))):
        raise ValueError("typed scaling inputs required")
    if state.plan_sha256!=plan.sha256:raise ValueError("plan version/state mismatch")
    caps=plan.caps()
    if state.stage>len(caps) or (state.stage==len(caps) and state.consumed!=0) or (state.stage<len(caps) and state.consumed>=caps[state.stage]):
        raise ValueError("invalid consumed tranche")
    issues=observation_issues(obs,pool,now)
    if obs.at<=state.last_at:issues.append("replayed_observation")
    if not obs.at<=now<=intent.expires<=obs.at+60:issues.append("expired_intent")
    if intent.observation_sha256!=digest(obs) or conditions.observation_sha256!=digest(obs):issues.append("evidence_mismatch")
    if (intent.strategy,intent.version,intent.horizon,intent.strategy_sha256,intent.profile_sha256,intent.symbol,intent.lot_id)!=(
        plan.strategy,plan.version,plan.horizon,plan.strategy_sha256,plan.profile_sha256,plan.symbol,plan.lot_id):
        issues.append("intent_plan_mismatch")
    if state.stage==len(caps):issues.append("plan_exhausted")
    kind=TEMPLATES[plan.template][state.stage][0] if state.stage<len(caps) else None
    if kind in ("entry","fixed_add","conditional_add","average_up"):
        if intent.direction!="increase":issues.append("wrong_direction")
        if not conditions.thesis_valid or not conditions.market_ok or not conditions.trigger_met:issues.append("entry_conditions_failed")
        if conditions.loss_recovery:issues.append("loss_recovery_forbidden")
        if obs.stress:issues.append("market_stress")
        if kind!="entry" and conditions.price_relation not in ("up","flat"):issues.append("averaging_down_unvalidated")
        if kind=="average_up" and conditions.price_relation!="up":issues.append("average_up_requires_rising_price")
        # Additional capacity requires a designated, exactly attributed holding.
        held=any(l.designated and (l.symbol,l.strategy,l.strategy_version,l.horizon)==(
            plan.symbol,plan.strategy,plan.version,plan.horizon) for l in pool.lots)
        if (kind!="entry" or state.consumed>0) and not held:issues.append("no_prior_attributed_holding")
        if kind=="entry" and state.consumed==0 and held:issues.append("entry_already_held")
    elif kind is not None:
        if intent.direction!="reduce":issues.append("wrong_direction")
        if not conditions.trigger_met:issues.append("exit_trigger_missing")
        if kind=="profit" and not conditions.profit_positive:issues.append("profit_not_established")
        if kind=="trailing" and not intent.protective:issues.append("trailing_exit_requires_protection")
    v=D(0)
    if not issues:
        v=floor(min(intent.value,caps[state.stage]-state.consumed))
        if kind in ("reduce","profit","trailing"):
            l=next((l for l in pool.lots if l.lot_id==intent.lot_id and l.designated and
                    (l.symbol,l.strategy,l.strategy_version,l.horizon)==(plan.symbol,plan.strategy,plan.version,plan.horizon)),None)
            v=min(v,floor(l.marked_value)) if l else D(0)
        if not v:issues.append("no_remaining_capacity")
    sized=replace(intent,value=v,risk=risk_for(intent,v) if intent.direction=="increase" else D(0)) if v else None
    result={"mode":MODE,"actual_data":False,"live_approved":False,"orders":[],"fills":[],
        "plan_sha256":plan.sha256,"state_sha256":digest(state),"observation_sha256":digest(obs),
        "observation_at":obs.at,"stage":state.stage,"kind":kind,"conditions_sha256":digest(conditions),
        "cap":caps[state.stage] if state.stage<len(caps) else D(0),"proposed":sized,
        "reasons":sorted(set(issues))}
    result["preview_sha256"]=digest(result)
    return result


def confirm_fixture(plan,state,prepared,central,receipt,value):
    """Consume only an explicitly confirmed fictional amount of a central-approved
    *unmatched* preview. No actual fill and no inferred confirmation from a report.
    Replay/persistence remain the caller's responsibility across process restarts.
    """
    ident(receipt);amount(value,positive=True)
    if value!=floor(value) or receipt in state.receipts:raise ValueError("invalid or replayed confirmation")
    if (prepared.get("mode")!=MODE or prepared.get("live_approved") is not False or
        prepared.get("preview_sha256")!=digest({k:v for k,v in prepared.items() if k!="preview_sha256"})
        or prepared.get("plan_sha256")!=plan.sha256 or prepared.get("state_sha256")!=digest(state)
        or prepared.get("stage")!=state.stage or state.plan_sha256!=plan.sha256):
        raise ValueError("preview/state mismatch")
    i=prepared.get("proposed")
    if type(i) is not Intent or prepared["reasons"] or value>i.value or prepared["observation_at"]<=state.last_at:
        raise ValueError("no eligible fresh preview")
    if (central.get("mode")!="FICTIONAL_CENTRAL_RISK" or central.get("live_approved") is not False
        or central.get("actual_data") is not False or central.get("observation_sha256")!=i.observation_sha256
        or central.get("profile_sha256")!=i.profile_sha256 or central.get("orders")!=[]):
        raise ValueError("exact fictional central report required")
    rows=[r for r in central["accepted_fixture_intents"] if r["ref"]==i.ref and
          (r["strategy"],r["version"],r["horizon"],r["symbol"],r["direction"],r["lot_id"],r["strategy_sha256"],r["protective"])==(
            i.strategy,i.version,i.horizon,i.symbol,i.direction,i.lot_id,i.strategy_sha256,i.protective)]
    if len(rows)!=1 or not value<=rows[0]["unmatched"]<=rows[0]["gross"]<=i.value:
        raise ValueError("confirmation exceeds eligible unmatched fixture amount")
    cap=plan.caps()[state.stage];consumed=state.consumed+value
    if consumed>cap:raise ValueError("tranche overconsumption")
    return State(plan.sha256,state.stage+(consumed==cap),D(0) if consumed==cap else consumed,
                 prepared["observation_at"],state.receipts+(receipt,))

def run_fixture(root):
    registry=ProfileRegistry(root)
    pool,obs,(b,s)=demo_inputs(registry)
    plan=Plan("FIXTURE_B_PLAN",b.strategy,b.version,b.horizon,b.strategy_sha256,b.profile_sha256,
              b.symbol,"conditional",D(60))
    state=State(plan.sha256)
    conditions=Conditions(digest(obs),True,True,True,"flat",False)
    prepared=preview(plan,state,b,pool,obs,101,conditions)
    central=evaluate(registry,pool,obs,101,CrisisState(),(prepared["proposed"],))
    confirmed=confirm_fixture(plan,state,prepared,central,"FIXTURE_RECEIPT_1",D(12))
    return {"preview":prepared,"central":central,"explicit_partial_fixture_state":confirmed,
            "unconfirmed_state":state,"orders":[],"fills":[]}
