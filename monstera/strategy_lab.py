"""Independent offline strategy discovery; synthetic data only.

The lab is a shadow researcher, not an operating model or an order tool.
Frozen trial batches consume chronological holdout windows once per
profile/horizon. Failed cards/results are never removed. No synthetic
score can promote a model into the portfolio runner or mark it READY.
"""
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
from statistics import mean
import json,re
from .contracts import Horizon, Stage, canonical, digest, dec, aware
from .models import Features, Regime, SPECS, features
from .profiles import presets
from .validation import (Fold, check_folds, benchmark, metrics, observations,
                         calibrate, calibration_report)
from .replay import Tape, Eligibility, Signal, replay, Exit
from .journal import Journal
from .ledger import rows, append
from .runner import lease, checked_capital, DEFAULT_LEAGUE_CAPITAL
from .validation_demo import histories, make_folds, schedules
from .access import Rights, Use

ACTIVE={p.id:p for p in presets() if not p.passive}
LAB_ENGINE="shadow_replay_v1"
FEATURES=("momentum5","momentum20","relative20","volatility","volume_surprise")
BASE={
 "bheema":(".35",".45",".20","0",".01"),
 "arjuna":("0",".65",".35","0","0"),
 "bhisma":("0",".40",".30","-2","0"),
 "yudhishtir":("0",".25",".15","-4","0"),
}
# Each profile's independent candidate formula; no cross-profile learned state.
VARIANTS={
 "bheema":((".55",".25",".20","-.20",".015"),(".10",".55",".35","-.40",".01")),
 "arjuna":((".15",".65",".35","-.25","0"),(".25",".35",".40","-.40",".005")),
 "bhisma":((".10",".35",".35","-2.5","0"),("-.20",".40",".30","-2","0")),
 "yudhishtir":((".05",".20",".20","-4.5","0"),("-.10",".25",".20","-4","0")),
}

def asjson(value):return json.loads(canonical(value))
def ds(xs):return tuple(D(x) for x in xs)
def timestamp():return datetime.now(timezone.utc)

@dataclass(frozen=True,slots=True)
class StrategyCard:
    profile:str
    horizon:Horizon
    family:str
    revision:int
    title:str
    hypothesis:str
    base_weights:tuple[D,...]
    regime_weights:tuple[tuple[Regime,tuple[D,...]],...]
    allowed_regimes:frozenset[Regime]
    threshold:D
    stop_atr:D
    reward_risk:D
    parent_id:str|None=None
    def __post_init__(self):
        if self.profile not in ACTIVE or not isinstance(self.horizon,Horizon):raise ValueError("active profile and typed horizon required")
        if not re.fullmatch("[a-z][a-z0-9_]{1,39}",self.family) or type(self.revision)!=int or self.revision<1:raise ValueError("card identity")
        if not self.title.strip() or not self.hypothesis.strip():raise ValueError("readable definition required")
        if not isinstance(self.regime_weights,tuple):raise ValueError("immutable regime overrides")
        rs=[r for r,_ in self.regime_weights]
        if len(rs)!=len(set(rs)) or any(not isinstance(r,Regime) for r in rs):raise ValueError("duplicate or invalid regimes")
        for w in (self.base_weights,*(v for _,v in self.regime_weights)):
            if not isinstance(w,tuple) or len(w)!=len(FEATURES):raise ValueError("five immutable weights")
            for v in w:
                dec(v)
                if abs(v)>6:raise ValueError("bounded parameter")
            if not any(w):raise ValueError("empty score")
        if not isinstance(self.allowed_regimes,frozenset) or not self.allowed_regimes or any(not isinstance(r,Regime) for r in self.allowed_regimes):raise ValueError("valid regimes required")
        for x in (self.threshold,self.stop_atr,self.reward_risk):dec(x,nonnegative=True)
        if self.threshold>D(".05") or not D(1)<=self.stop_atr<=D(4) or not D("1.5")<=self.reward_risk<=D(4):raise ValueError("unsafe parameters")
        if self.parent_id is not None and not re.fullmatch("[a-f0-9]{64}",self.parent_id):raise ValueError("invalid parent")
    @property
    def rule_hash(self):
        # Numerically equivalent decimal spellings and override order are the same rule.
        w=lambda xs:tuple(v.normalize() for v in xs)
        overrides=tuple(sorted((r.value,w(v)) for r,v in self.regime_weights))
        return digest((self.profile,self.horizon,w(self.base_weights),overrides,self.allowed_regimes,self.threshold.normalize(),self.stop_atr.normalize(),self.reward_risk.normalize()))
    @property
    def id(self):return digest(self)
    @property
    def model_id(self):return self.profile+":lab_"+self.rule_hash[:20]
    def score(self,f:Features):
        w=dict(self.regime_weights).get(f.regime,self.base_weights)
        vals=(f.momentum5,f.momentum20,f.relative20,f.volatility,min(f.volume_ratio,D(3))-1)
        return sum(a*b for a,b in zip(w,vals))
    def readable(self):
        lim=ACTIVE[self.profile].limits
        return {"card_id":self.id,"rule_hash":self.rule_hash,"profile":self.profile,"horizon":self.horizon,
                "family":self.family,"version":self.revision,"title":self.title,"hypothesis":self.hypothesis,
                "data_source":"Fictional validation fixture, dated bar evidence; price-only shadow study",
                "limitations":"Not the full nine-agent investment committee; no validated real-data signals.",
                "features":dict(zip(FEATURES,self.base_weights)),
                "regime_overrides":{r.value:dict(zip(FEATURES,w)) for r,w in self.regime_weights},
                "regimes":sorted(self.allowed_regimes),
                "entry_rule":"Long-only: positive fitted return above threshold, permitted prior market regime, verified eligibility and next bar open after delay",
                "threshold":self.threshold,"stop_atr":self.stop_atr,"target_reward_risk":self.reward_risk,
                "max_duration_bars":SPECS[self.horizon].bars,"risk_limits":lim,
                "exit_rule":"Conservative stop first if ambiguous; target or horizon expiry; no leverage or loss horizon extension.",
                "parent":self.parent_id,"stage":Stage.NOT_READY}

def candidate_cards(profile,horizon,generation=1,prior=None):
    """Finite, explainable proposal grammar. Future rounds can mutate the profile's
    OWN prior research leader; never share another profile's choices."""
    if profile not in ACTIVE or not isinstance(horizon,Horizon) or type(generation)!=int or not 1<=generation<=20:raise ValueError("profile/horizon/generation")
    if prior is not None and (prior.profile!=profile or prior.horizon!=horizon):raise ValueError("foreign prior card")
    allreg=frozenset(Regime);base=ds(BASE[profile]);u,v=map(ds,VARIANTS[profile])
    baseline=StrategyCard(profile,horizon,"baseline",1,"Frozen profile price baseline","Original profile score with fixed ridge fit and conservative execution.",base,(),allreg,D(0),D(2),D(2))
    if generation==1:
        a=StrategyCard(profile,horizon,"trend",1,"Profile-local trend challenger","Test alternate recent/medium term momentum and volatility mix.",u,(),frozenset({Regime.UP,Regime.SIDE}),D(".0005"),D(2),D("2.5"),baseline.id)
        b=StrategyCard(profile,horizon,"regime_blend",1,"Profile-local regime blend","Use recent momentum in uptrend and a defensive mix in sideways/down regimes; avoid volatile entries.",v,((Regime.UP,u),(Regime.DOWN,tuple(x*D(".5") for x in v))),frozenset({Regime.UP,Regime.SIDE,Regime.DOWN}),D(".001"),D("2.5"),D(2),baseline.id)
        return baseline,a,b
    if prior is None:raise ValueError("later round requires own prior research card")
    # Change one bounded rule at a time, frozen before newly disjoint windows.
    w=list(prior.base_weights);w[0]=max(D(-6),min(D(6),w[0]+D(".025")*D(generation-1)))
    a=replace(prior,family="refine_weight",revision=generation,title="Profile-local weight refinement",
              hypothesis="Test a small increase in fast momentum sensitivity on new unseen windows.",base_weights=tuple(w),parent_id=prior.id)
    delta=D(".00025")*D(generation-1)
    threshold=prior.threshold+delta if prior.threshold+delta<=D(".05") else max(D(0),prior.threshold-delta)
    b=replace(prior,family="refine_threshold",revision=generation,title="Profile-local entry refinement",
              hypothesis="Test a stricter entry gate on new unseen windows.",threshold=threshold,parent_id=prior.id)
    # The incumbent for later research is the prior research candidate, not a deployed model.
    return prior,a,b

@dataclass(frozen=True,slots=True)
class FittedCard:
    card_id:str
    profile:str
    horizon:Horizon
    model_id:str
    intercept:D
    slope:D
    trained_until:datetime
    samples:int
    train_hash:str
    def predict(self,card,f):
        if card.id!=self.card_id or card.profile!=self.profile or card.horizon!=self.horizon or f.at<=self.trained_until:
            raise ValueError("foreign model or nonforward prediction")
        return self.intercept+self.slope*card.score(f)

def fit_card(card,stock,market,cutoff,rights):
    aware(cutoff)
    a=stock.asof(cutoff,rights);b=market.asof(cutoff,rights);spec=SPECS[card.horizon]
    if stock.interval_minutes!=spec.minutes or market.interval_minutes!=spec.minutes or tuple(x.at for x in a)!=tuple(x.at for x in b):raise ValueError("card horizon/alignment")
    xs=[];ys=[];ends=[]
    for i in range(20,len(a)-spec.bars-1,spec.bars):
        j=i+spec.bars
        if spec.minutes and a[i].at.date()!=a[j].at.date():continue
        if a[j].evidence.available_at>=a[-1].at:continue
        f=features(a[i-20:i+1],b[i-20:i+1],spec.minutes)
        xs.append(card.score(f));ys.append(a[j].close/a[i].close-1);ends.append(a[j].evidence.available_at)
    if len(xs)<8:raise ValueError("insufficient mature training labels")
    xbar,ybar=mean(xs),mean(ys)
    slope=sum((x-xbar)*(y-ybar) for x,y in zip(xs,ys))/(sum((x-xbar)**2 for x in xs)+D(".001"))
    return FittedCard(card.id,card.profile,card.horizon,card.model_id,ybar-slope*xbar,slope,ends[-1],len(xs),digest((card.id,xs,ys,ends)))

def _independent(obs):
    keep=[]
    for x in sorted(obs,key=lambda r:r.called):
        if not keep or x.called>keep[-1].resolved:keep.append(x)
    return tuple(keep)

def evaluate_card(card,stock,market,folds,rights,capital,costs,delay):
    """Actual chronological price-only replay. All dates and rates are fictional.
    The nine-agent league is unaffected; this evaluates only the shadow rules."""
    check_folds(folds)
    p=ACTIVE[card.profile];h=card.horizon;spec=SPECS[h]
    if stock.expected_times!=market.expected_times:raise ValueError("unaligned data")
    # Entire history is licensed synthetic fixture; asof checks each consumed bar.
    final=max(stock.candles[-1].evidence.available_at,market.candles[-1].evidence.available_at)
    a=stock.asof(final,rights);b=market.asof(final,rights)
    if len(a)!=len(stock.candles) or len(a)!=len(b):raise ValueError("missing coverage")
    tape=Tape(a,stock.expected_times,(),True);bt=Tape(b,market.expected_times,(),True)
    stressed=tuple(replace(c,slippage=c.slippage*2,half_spread=c.half_spread*2) for c in costs)
    detail=[];cal=None
    for fold in folds:
        model=fit_card(card,stock,market,fold.train_cutoff,rights)
        if model.trained_until>=fold.test_start:raise ValueError("training leakage")
        ideas=[];regimes={};seen={r.value:0 for r in Regime}
        for i,c in enumerate(a):
            at=c.evidence.available_at
            if i<20 or not fold.test_start<=at<fold.test_end:continue
            if any(x.evidence.available_at>at for x in (*a[i-20:i+1],*b[i-20:i+1])):raise ValueError("future feature")
            f=features(a[i-20:i+1],b[i-20:i+1],spec.minutes);seen[f.regime.value]+=1
            pred=model.predict(card,f)
            if f.regime not in card.allowed_regimes or pred<=card.threshold:continue
            gap=max(f.atr*card.stop_atr,c.close*D(".004"))
            target=c.close+gap*card.reward_risk;entry=c.close*D("1.015")
            if gap>=c.close*D(".5") or entry>=target:continue
            e=Eligibility(c.isin,at,True,D(70000000),D(80000000),"Fictional sector",c.evidence)
            expiry=at+timedelta(minutes=15) if spec.minutes else at+timedelta(days=4)
            ideas.append(Signal(p.id,c.isin,h,at,expiry,entry,c.close-gap,target,pred,card.model_id,(c.evidence,b[i].evidence,e.evidence),e))
            regimes[at]=f.regime.value
        res=replay(p,h,(tape,),tuple(ideas),capital,fold.test_start,fold.test_end,costs,delay)
        stress=replay(p,h,(tape,),tuple(ideas),capital,fold.test_start,fold.test_end,stressed,delay)
        ben=benchmark(bt,capital,res.start,res.end,costs)
        elapsed=D(str((res.end-res.start).total_seconds()))/D(365*86400)
        m=metrics(res,ben,D("1.04")**elapsed)
        obs=_independent(observations(res,card.model_id))
        report=calibration_report(cal,obs) if cal else {"count":0,"brier":None,"reference_brier":None,"ece":None}
        # Calibrate strictly from previous holdout's resolved observations before next train cutoff.
        idx=len(detail)
        if idx+1<len(folds):
            cutoff=folds[idx+1].train_cutoff;eligible=tuple(x for x in obs if x.resolved<cutoff)
            cal=calibrate(p.id,h,card.model_id,eligible,cutoff) if eligible else None
        rstats={r.value:{"feature_observations":seen[r.value],"entries":0,"resolved":0,"net_trade_pnl":D(0)} for r in Regime}
        for f in res.fills:
            k=regimes[f.signal_at];rstats[k]["entries"]+=1;rstats[k]["resolved"]+=int(f.reason!=Exit.END);rstats[k]["net_trade_pnl"]+=f.pnl
        detail.append({"fold":fold,"training_samples":model.samples,"trained_until":model.trained_until,
                       "training_hash":model.train_hash,"result":m,"stress_net_return":stress.net_return,
                       "stress_drawdown":stress.max_drawdown,"calibration":report,"regime_results":rstats,
                       "signals":len(ideas),"ledger_digest":digest(res),"stress_ledger_digest":digest(stress)})
    return {"card_id":card.id,"model_id":card.model_id,"profile":card.profile,"horizon":h,"card":card.readable(),
            "folds":detail,"synthetic":True,"stage":Stage.NOT_READY}

def select_research(cards,results):
    """Conservative research-only comparison. The shared test windows are now
    consumed selection evidence, requiring an additional fresh confirmation
    set before even considering future operational promotion."""
    cards=tuple(cards);res=tuple(results)
    if len(cards)!=len(res) or len(cards)<2 or len({c.profile for c in cards})!=1 or len({c.horizon for c in cards})!=1:raise ValueError("profile-local comparison required")
    if any(c.id!=r["card_id"] or not r["synthetic"] or r["profile"]!=c.profile or r["horizon"]!=c.horizon for c,r in zip(cards,res)):raise ValueError("foreign evaluation")
    if any(tuple(x["fold"] for x in r["folds"])!=tuple(x["fold"] for x in res[0]["folds"]) for r in res):raise ValueError("unmatched evaluation")
    incumbent=res[0];margin=D(".005")+D(".002")*D(len(cards)-2) # predeclared conservative hurdle, not a p-value
    decisions=[]
    for i,(card,r) in enumerate(zip(cards,res)):
        reasons=[];lim=ACTIVE[card.profile].limits
        for f,base in zip(r["folds"],incumbent["folds"]):
            m=f["result"];bm=m["benchmark_net_return"]
            if m["net_return"]<=bm:reasons.append("did not beat benchmark on every fold")
            if m["max_drawdown"]>=lim.drawdown or f["stress_drawdown"]>=lim.drawdown:reasons.append("drawdown gate")
            if f["stress_net_return"]<=bm:reasons.append("doubled slippage/spread benchmark gate")
            if i and m["net_return"]<=base["result"]["net_return"]+margin:reasons.append("did not clear predeclared incumbent margin on every fold")
            if i and f["stress_net_return"]<=base["stress_net_return"]:reasons.append("did not beat stressed incumbent")
        cr=r["folds"][-1]["calibration"]
        if cr["count"]<100 or cr["brier"] is None or cr["reference_brier"] is None or cr["ece"] is None or cr["brier"]>=cr["reference_brier"] or cr["ece"]>D(".05"):reasons.append("calibration sample/accuracy gate")
        for regime in card.allowed_regimes:
            if sum(f["regime_results"][regime.value]["resolved"] for f in r["folds"])<3:reasons.append("insufficient resolved trades in allowed regime "+regime.value)
        unique=tuple(dict.fromkeys(reasons))
        decisions.append({"card_id":card.id,"status":"RESEARCH_BASELINE" if i==0 else "REJECTED" if unique else "SHADOW_SHORTLIST",
                          "reasons":unique,"mean_net_return":mean(f["result"]["net_return"] for f in r["folds"]),"stage":Stage.NOT_READY})
    # Only candidates clearing all predeclared gates enter shortlist; otherwise retain
    # reference baseline. Neither action changes operating portfolio.
    eligible=[v for v in decisions if v["status"]=="SHADOW_SHORTLIST"]
    lead=max(eligible,key=lambda d:(d["mean_net_return"],d["card_id"]))["card_id"] if eligible else cards[0].id
    return {"research_leader":lead,"selection_margin":margin,"tested_candidates":len(cards),
            "decisions":decisions,"operational_model_replaced":False,"fresh_confirmation_required":True,
            "stage":Stage.NOT_READY,"notice":"Synthetic selection only; no promotion or profitability claim."}

def parse_card(raw):
    r=dict(raw)
    r["horizon"]=Horizon(r["horizon"]);r["base_weights"]=ds(r["base_weights"])
    r["regime_weights"]=tuple((Regime(a),ds(b)) for a,b in r["regime_weights"])
    r["allowed_regimes"]=frozenset(Regime(v) for v in r["allowed_regimes"])
    for k in ("threshold","stop_atr","reward_risk"):r[k]=D(r[k])
    return StrategyCard(**r)

class ProfileLab:
    """One append-only lab journal per active profile. Directory separation is
    application-level isolation, not OS-user sandboxing."""
    def __init__(self,root,profile):
        if profile not in ACTIVE:raise ValueError("passive/unknown profile")
        self.profile=profile;self.root=Path(root).resolve()/profile
        self.root.mkdir(parents=True,exist_ok=True);self.path=self.root/"strategy_lab.sqlite3"
    def _read(self):
        j=Journal(self.path)
        try:return rows(j)
        finally:j.close()
    def _save(self,kind,body):
        j=Journal(self.path)
        try:append(j,kind,body,rows(j))
        finally:j.close()
    def state(self):
        plans={};done={};rule_ids={};card_ids={}
        for _,kind,v,_ in self._read():
            if v["profile"]!=self.profile:raise ValueError("foreign lab journal")
            i=v["batch_id"]
            if kind=="frozen":
                if i in plans or digest(v["plan"])!=i:raise ValueError("invalid frozen plan")
                for raw in v["plan"]["cards"]:
                    c=parse_card(raw)
                    if c.profile!=self.profile:raise ValueError("foreign strategy card")
                    known_cards={**{k:parse_card(x) for k,x in card_ids.items()},**{parse_card(x).id:parse_card(x) for x in v["plan"]["cards"]}}
                    if c.parent_id and (c.parent_id not in known_cards or known_cards[c.parent_id].horizon!=c.horizon):raise ValueError("unknown/foreign-horizon parent")
                    if c.rule_hash in rule_ids and rule_ids[c.rule_hash]!=c.id:raise ValueError("duplicate rule disguised by new metadata")
                    rule_ids[c.rule_hash]=c.id;card_ids[c.id]=raw
                plans[i]=v["plan"]
            elif kind=="evaluated":
                if i not in plans or i in done or v["report"]["batch_id"]!=i:raise ValueError("invalid trial outcome")
                done[i]=v["report"]
            else:raise ValueError("unknown lab event")
        graveyard=[{"batch_id":i,**d} for i,r in done.items() for d in r["selection"]["decisions"] if d["status"]=="REJECTED" or d["status"]=="RESEARCH_BASELINE" and d["reasons"]]
        return {"profile":self.profile,"plans":plans,"completed":done,"graveyard":graveyard,"cards":card_ids,
                "stage":Stage.NOT_READY,"actual_data":False}
    def run(self,cards,stock,market,folds,rights,capital,costs,delay,fixture_generation=None):
        cards=tuple(cards);folds=tuple(folds);check_folds(folds);capital=checked_capital(capital)
        if len(folds)<2:raise ValueError("at least two chronological validation folds")
        if fixture_generation is not None and (type(fixture_generation)!=int or not 1<=fixture_generation<=5):raise ValueError("invalid fixture generation")
        for history in (stock,market):
            if any(not c.evidence.synthetic for c in history.candles):raise PermissionError("synthetic-only strategy lab")
            history.asof(history.candles[-1].evidence.available_at,rights)
        if not 2<=len(cards)<=5 or len({c.rule_hash for c in cards})!=len(cards) or any(c.profile!=self.profile or c.horizon!=cards[0].horizon for c in cards):raise ValueError("isolated bounded candidate batch")
        plan=asjson({"profile":self.profile,"horizon":cards[0].horizon,"cards":cards,"folds":folds,"capital":capital,
                     "dataset_hash":digest((stock,market)),"cost_hash":digest(costs),"rights_hash":digest(tuple(sorted(rights.items()))),
                     "delay_seconds":delay.total_seconds(),"engine_version":LAB_ENGINE,"fixture_generation":fixture_generation,"hurdle":"predeclared-v1","synthetic":True})
        bid=digest(plan)
        with lease(self.root/"lab.lock"):
            st=self.state()
            if bid in st["completed"]:return st["completed"][bid]
            if bid not in st["plans"]:
                prior_rules={parse_card(c).rule_hash:parse_card(c).id for c in st["cards"].values()}
                if any(c.rule_hash in prior_rules and prior_rules[c.rule_hash]!=c.id for c in cards):raise ValueError("duplicate rule disguised by new metadata")
                known={**{k:parse_card(x) for k,x in st["cards"].items()},**{c.id:c for c in cards}}
                if any(c.parent_id and (c.parent_id not in known or known[c.parent_id].horizon!=c.horizon) for c in cards):raise ValueError("unknown/foreign-horizon parent")
                # A different proposal may not reuse a consumed or reserved test period.
                for old in st["plans"].values():
                    if old["horizon"]!=plan["horizon"]:continue
                    for of in old["folds"]:
                        os,oe=map(datetime.fromisoformat,(of["test_start"],of["test_end"]))
                        if any(f.test_start<=oe and os<=f.test_end for f in folds):raise ValueError("holdout already reserved/consumed; use a fresh disjoint period")
                self._save("frozen",{"profile":self.profile,"batch_id":bid,"plan":plan,"recorded_at":timestamp()})
            results=tuple(evaluate_card(c,stock,market,folds,rights,capital,costs,delay) for c in cards)
            sel=select_research(cards,results)
            report=asjson({"batch_id":bid,"profile":self.profile,"horizon":cards[0].horizon,"trial_plan":plan,
                           "results":results,"selection":sel,"completed_at":timestamp(),"actual_data":False})
            self._save("evaluated",{"profile":self.profile,"batch_id":bid,"report":report})
            return report

def run_fixture_lab(root,profile,horizon,generation=1):
    if type(generation)!=int or not 1<=generation<=5:raise ValueError("bounded fixture generation 1–5")
    lab=ProfileLab(root,profile);st=lab.state()
    prior=None
    if generation>1:
        previous=[r for r in st["completed"].values() if r["horizon"]==horizon.value and r["trial_plan"].get("fixture_generation")==generation-1]
        if len(previous)!=1:raise ValueError("run exactly one previous generation first")
        # Select historical generation explicitly; re-running an earlier batch is idempotent.
        chosen=previous[0]
        prior=parse_card(st["cards"][chosen["selection"]["research_leader"]])
    cards=candidate_cards(profile,horizon,generation,prior)
    n0={Horizon.INTRADAY:1200,Horizon.SWING:450,Horizon.SHORT:1200,Horizon.LONG:5600}[horizon]
    n=n0*generation
    a,b=histories(horizon,n)
    if generation==1:folds=make_folds(horizon,a)
    else:
        i=n0*(generation-1)+2;mid=(n+i)//2
        def f(x,y):return Fold(a.candles[x-2].evidence.available_at,a.candles[x].at,a.candles[y].at)
        folds=(f(i,mid-2),f(mid,n-1))
    rights={"fixture":Rights("fixture","synthetic",frozenset(Use),True)}
    return lab.run(cards,a,b,folds,rights,DEFAULT_LEAGUE_CAPITAL,schedules(),timedelta(seconds=30),fixture_generation=generation)


def run_fixture_cycle(root,limit=4,max_generation=2,horizons=tuple(Horizon)):
    """Bounded background research coordinator. Scheduling inspects only per-lab
    completion counters, not competitor strategies, metrics or learned state.
    Call again to advance independently on fresh synthetic windows. This
    deliberately exhausts; actual historical/forward data requires separate rights.
    """
    if type(limit)!=int or not 1<=limit<=16 or type(max_generation)!=int or not 1<=max_generation<=5:raise ValueError("bounded cycle")
    if not isinstance(horizons,tuple) or not horizons or len(set(horizons))!=len(horizons) or any(not isinstance(h,Horizon) for h in horizons):raise ValueError("typed horizon list")
    queue=[]
    for p in ACTIVE:
        st=ProfileLab(root,p).state()
        for h in horizons:
            completed={r["trial_plan"]["fixture_generation"] for r in st["completed"].values()
                       if r["horizon"]==h.value and r["trial_plan"].get("fixture_generation") is not None}
            expected=set(range(1,len(completed)+1))
            if completed!=expected:raise ValueError("nonconsecutive fixture generation history")
            g=len(completed)+1
            if g<=max_generation:queue.append((g,p,h))
    queue.sort(key=lambda x:(x[0],horizons.index(x[2]),tuple(ACTIVE).index(x[1])))
    outcomes=[]
    for g,p,h in queue[:limit]:
        report=run_fixture_lab(root,p,h,g)
        outcomes.append({"profile":p,"horizon":h,"generation":g,"batch_id":report["batch_id"],"decisions":report["selection"]["decisions"]})
    return {"status":"fixture_research_pending" if len(queue)>limit else "fixture_current_round_completed" if outcomes else "fixture_exhausted",
            "batches":outcomes,"remaining_pairs_this_check":max(0,len(queue)-limit),"synthetic":True,"operational_model_replaced":False,"stage":Stage.NOT_READY}
