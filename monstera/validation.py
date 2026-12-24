"""Frozen chronological tests and calibration. Synthetic only; no readiness bypass."""
from dataclasses import dataclass
from datetime import datetime,timedelta
from decimal import Decimal as D
from statistics import mean,stdev
from .contracts import Horizon,Stage,aware,dec,digest
from .models import SPECS,fit,features
from .replay import Signal,Eligibility,ReplayResult,Exit,replay,_schedule
from .universe import IST

@dataclass(frozen=True,slots=True)
class Fold:
    train_cutoff:datetime
    test_start:datetime
    test_end:datetime
    def __post_init__(self):
        for t in (self.train_cutoff,self.test_start,self.test_end):aware(t)
        if not self.train_cutoff<self.test_start<self.test_end:raise ValueError("chronological fold")

def check_folds(folds):
    if not folds or any(a.test_end>=b.test_start or a.test_end>=b.train_cutoff for a,b in zip(folds,folds[1:])):
        raise ValueError("overlapping folds or missing embargo")

@dataclass(frozen=True,slots=True)
class Observation:
    profile:str
    horizon:Horizon
    model_id:str
    score:D
    called:datetime
    resolved:datetime
    hit:bool
    def __post_init__(self):
        dec(self.score);aware(self.called);aware(self.resolved)
        if self.resolved<=self.called or type(self.hit)!=bool or not self.model_id.startswith(self.profile+":"):raise ValueError("invalid resolved observation")

@dataclass(frozen=True,slots=True)
class Calibrator:
    profile:str
    horizon:Horizon
    model_id:str
    cutoff:datetime
    edges:tuple[D,...]
    # Beta(1,1) smoothing; prior-only bins cannot report probabilities.
    buckets:tuple[tuple[int,int],...]
    prior:D
    source_hash:str
    def predict(self,score,asof,min_bin=10):
        if asof<=self.cutoff:raise ValueError("calibration must precede call")
        i=sum(score>=e for e in self.edges);n,k=self.buckets[i]
        if type(min_bin)!=int or min_bin<10:raise ValueError("minimum calibration bin size 10")
        return (D(k+1)/D(n+2),n) if n>=min_bin else (None,n)

def _nonoverlap(rows):
    ordered=sorted(rows,key=lambda r:r.called)
    if any(a.resolved>=b.called for a,b in zip(ordered,ordered[1:])):raise ValueError("overlapping forecasts are not independent")
def calibrate(profile,horizon,model_id,rows,cutoff,edges=(D(".0"),D(".02"),D(".05"))):
    aware(cutoff);rows=tuple(rows);_nonoverlap(rows)
    if not rows or any(r.profile!=profile or r.horizon!=horizon or r.model_id!=model_id or r.resolved>=cutoff for r in rows):raise ValueError("calibration leakage or identity")
    if tuple(sorted(set(edges)))!=edges:raise ValueError("bin edges must be frozen and increasing")
    counts=[[0,0] for _ in range(len(edges)+1)]
    for r in rows:
        n=counts[sum(r.score>=e for e in edges)];n[0]+=1;n[1]+=int(r.hit)
    return Calibrator(profile,horizon,model_id,cutoff,edges,tuple(tuple(v) for v in counts),D(sum(r.hit for r in rows)+1)/D(len(rows)+2),digest(rows))

def calibration_report(cal,rows,min_bin=10):
    rows=tuple(rows);_nonoverlap(rows)
    if any((r.profile,r.horizon,r.model_id)!=(cal.profile,cal.horizon,cal.model_id) or r.called<=cal.cutoff for r in rows):raise ValueError("unseen observations required")
    evaluated=[];groups={}
    for r in rows:
        p,n=cal.predict(r.score,r.called,min_bin)
        if p is None:continue
        y=D(int(r.hit));evaluated.append((p,y));groups.setdefault(p,[]).append(y)
    if not evaluated:return {"count":0,"unscored":len(rows),"brier":None,"reference_brier":None,"ece":None,"reliability":()}
    n=len(evaluated)
    return {"count":n,"unscored":len(rows)-n,"brier":mean((p-y)**2 for p,y in evaluated),
            "reference_brier":mean((cal.prior-y)**2 for p,y in evaluated),
            "ece":sum(D(len(v))/D(n)*abs(p-mean(v)) for p,v in groups.items()),
            "reliability":tuple((p,len(v),mean(v)) for p,v in sorted(groups.items()))}

def observations(result,model_id):
    # Timeout counts as no target before expiry. Administrative end is censored.
    return tuple(Observation(result.profile,result.horizon,model_id,f.score,f.signal_at,f.exited,f.reason==Exit.TARGET)
        for f in result.fills if f.reason in (Exit.TARGET,Exit.STOP,Exit.TIME,Exit.DELIST))

@dataclass(frozen=True,slots=True)
class Benchmark:
    initial:D
    terminal:D
    cost:D
    tax:D
    max_drawdown:D
    start:datetime
    end:datetime
    source_hash:str
    notice:str="Synthetic total-return proxy, not actual Nifty 500 fund NAV"
    series:tuple=()
    zero_rf_sharpe:D|None=None
    @property
    def net_return(self):return self.terminal/self.initial-1

def benchmark(tape,capital,start,end,schedules,annual_fee=D(".002")):
    dec(capital,positive=True);dec(annual_fee,nonnegative=True)
    if annual_fee>=1 or tape.actions:raise ValueError("requires synthetic total-return tape, no separate corporate actions")
    b=[x for x in tape.bars if start<=x.at<=end]
    if len(b)<2 or b[0].at!=start or b[-1].at!=end:raise ValueError("matching benchmark dates")
    # Fractional NAV units, no repeated switches. Synthetic fund-cost assumption.
    first=_schedule(schedules,start);last=_schedule(schedules,b[-1].evidence.available_at)
    # Fund-specific expense load; no equity brokerage/STT/demat assumption.
    units=capital/b[0].open;peak=capital;dd=D(0);prior=start;factor=D(1);series=[(start,capital)]
    for x in b:
        elapsed=D(str((x.evidence.available_at-prior).total_seconds()))/D(86400*365)
        factor*=1-annual_fee*elapsed;prior=x.evidence.available_at
        v=units*x.close*factor;peak=max(peak,v);dd=max(dd,1-v/peak);series.append((x.evidence.available_at,v))
    gross=units*b[-1].close*factor;cost=units*b[-1].close-gross
    tax=last.tax(gross-capital,(b[-1].evidence.available_at-start).days,False)
    series[-1]=(series[-1][0],gross-tax)
    byday={}
    for at,value in series[1:]:byday[at.astimezone(IST).date()]=value
    nav=[capital,*byday.values()]
    daily=[b/a-1 for a,b in zip(nav,nav[1:]) if a>0]
    vol=stdev(daily) if len(daily)>=20 else D(0)
    sharpe=mean(daily)/vol*D(252).sqrt() if vol>0 else None
    step=max(1,len(series)//40);sample=tuple(series[::step]+([] if (len(series)-1)%step==0 else series[-1:]))
    return Benchmark(capital,gross-tax,cost,tax,max(dd,1-(gross-tax)/peak),start,end,digest((tape,capital,start,end,schedules,annual_fee)),series=sample,zero_rf_sharpe=sharpe)

def metrics(result,bench,inflation_factor):
    dec(inflation_factor,positive=True)
    if (result.initial,result.start,result.end)!=(bench.initial,bench.start,bench.end):raise ValueError("benchmark mismatch")
    years=D(str((result.end-result.start).total_seconds()))/D(365.2425*86400)
    real=result.terminal/result.initial/inflation_factor
    wins=[f.pnl for f in result.fills if f.pnl>0];losses=[f.pnl for f in result.fills if f.pnl<0]
    byday={}
    for m in result.marks:byday[m.at.astimezone(IST).date()]=m.equity
    nav=[result.initial,*byday.values()]
    daily=[b/a-1 for a,b in zip(nav,nav[1:]) if a>0]
    vol=stdev(daily) if len(daily)>=20 else D(0)
    # Session-close zero-risk-free proxy; no intraday annualisation from a few bars.
    sharpe=mean(daily)/vol*D(252).sqrt() if vol>0 else None
    return {"net_return":result.net_return,"benchmark_net_return":bench.net_return,"benchmark_real_cagr":(bench.terminal/bench.initial/inflation_factor)**(1/years)-1 if years>=1 else None,"excess":result.net_return-bench.net_return,
            "real_return":real-1,"real_cagr":real**(1/years)-1 if years>=1 else None,
            "max_drawdown":result.max_drawdown,"zero_rf_sharpe":sharpe,"session_count":len(byday),"trades":len(result.fills),"wins":len(wins),
            "win_rate":D(len(wins))/D(len(result.fills)) if result.fills else None,"average_win":mean(wins) if wins else None,
            "average_loss":mean(losses) if losses else None,"cost":result.cost,"tax":result.tax}

def walk_forward(profile,horizon,stock,market,tape,folds,rights,eligibility,capital,schedules,delay):
    """Refit once per fold on fully mature observations; no tuning on test.
    Runs a price baseline only, not the full nine-agent strategy. Eligibility is
    supplied by a point-in-time adapter; same-date synthetic evidence required.
    """
    check_folds(folds);out=[];spec=SPECS[horizon]
    if tape.actions:raise ValueError("model training requires separately verified point-in-time adjusted history; replay supports raw actions")
    for fold in folds:
        model=fit(profile,horizon,stock,market,fold.train_cutoff,rights)
        if model.trained_until>=fold.test_start:raise ValueError("model leaks test")
        a=stock.candles;b=market.candles
        if stock.expected_times!=market.expected_times:raise ValueError("unaligned prices")
        ideas=[]
        for i,c in enumerate(a):
            at=c.evidence.available_at
            if i<20 or not fold.test_start<=at<fold.test_end:continue
            if any(x.evidence.available_at>at for x in (*a[i-20:i+1],*b[i-20:i+1])):raise ValueError("future feature")
            f=features(a[i-20:i+1],b[i-20:i+1],spec.minutes)
            pred=model.predict(profile,horizon,f)
            # Frozen illustrative trigger, not optimized for fixture returns.
            if pred<=D(0):continue
            e=eligibility.get((c.isin,at))
            if e is None:continue
            stop_gap=max(f.atr*2,c.close*D(".004"))
            if stop_gap>=c.close*D(".5"):continue
            expiry=at+timedelta(minutes=15) if spec.minutes else at+timedelta(days=4)
            ideas.append(Signal(profile.id,c.isin,horizon,at,expiry,c.close*(1+D(".015")),c.close-stop_gap,
                c.close+stop_gap*2,pred,model.model_id,(c.evidence,b[i].evidence,e.evidence),e))
        result=replay(profile,horizon,(tape,),tuple(ideas),capital,fold.test_start,fold.test_end,schedules,delay)
        out.append((model,result))
    return tuple(out)

@dataclass(frozen=True,slots=True)
class ReadinessEvidence:
    synthetic:bool
    rights_verified:bool
    point_in_time_complete:bool
    delisted_complete:bool
    real_costs_verified:bool
    holdout_frozen:bool
    historical_years:D
    benchmark_excess:D
    drawdown:D
    calibration_count:int
    brier:D|None
    reference_brier:D|None
    ece:D|None
    paper_start:datetime|None
    paper_end:datetime|None
    owner_approved:bool
    thresholds_approved:bool

def readiness(profile,horizon,e,min_count=100,max_ece=D(".05")):
    """Return all unmet gates. Module 5 intentionally cannot emit VALIDATED."""
    reasons=[]
    if e.synthetic:reasons.append("synthetic data")
    if not all((e.rights_verified,e.point_in_time_complete,e.delisted_complete,e.real_costs_verified,e.holdout_frozen)):reasons.append("rights/data/cost/holdout evidence missing")
    if horizon==Horizon.LONG and e.historical_years<10:reasons.append("less than ten years")
    if e.benchmark_excess<=0:reasons.append("does not beat Vidura")
    if profile.passive or e.drawdown>profile.limits.drawdown:reasons.append("drawdown limit")
    if e.calibration_count<min_count or e.brier is None or e.reference_brier is None or e.ece is None or e.brier>=e.reference_brier or e.ece>max_ece:reasons.append("insufficient probability calibration")
    if e.paper_start is None or e.paper_end is None or (e.paper_end-e.paper_start)<timedelta(days=92):reasons.append("prospective paper period incomplete")
    if not e.owner_approved or not e.thresholds_approved:reasons.append("owner validation criteria not approved")
    reasons.append("activation unavailable until authenticated final integration")
    return Stage.NOT_READY,tuple(reasons)

def paired_comparison(incumbent,candidate):
    """Same frozen unseen replay, no model replacement here. Requires matching inputs
    represented by a frozen externally supplied evaluation-set hash."""
    for key in ("evaluation_hash","profile","horizon","start","end","capital"):
        if key not in incumbent or key not in candidate or incumbent[key]!=candidate[key]:raise ValueError("unmatched evaluation")
    if not incumbent.get("unseen") or not candidate.get("unseen"):raise ValueError("unseen holdout required")
    return {"candidate_better":candidate["net_return"]>incumbent["net_return"] and candidate["drawdown"]<=incumbent["drawdown"],
            "return_delta":candidate["net_return"]-incumbent["net_return"],"promotion":"NOT_READY"}

def ablation(agent,full,without):
    if agent in {"data","risk","committee"}:raise ValueError("mandatory controls cannot be ablated")
    return {"agent":agent,**paired_comparison(full,without)}

def signal_from_agent_run(run,eligibility):
    """Preserve a Module 4 committee decision in the offline replay envelope.
    No risk/committee approval means no candidate. Position size is a maximum,
    not a guarantee of a simulated fill. Unexpired entry band is unchanged.
    """
    from .contracts import Action,Decision,Agent
    from .agents import EventState
    if run.idea is None or run.result is None or run.model is None or run.forecast_return is None:
        return None
    if run.result.disposition!=Decision.RESEARCH or run.result.quantity<=0:
        return None
    core=run.idea.idea
    if (run.idea.profile!=run.profile or run.result.profile!=run.profile or run.result.idea_id!=run.idea.id
        or core.action!=Action.ENTRY or core.model_stage!=Stage.NOT_READY or core.horizon!=run.horizon
        or run.model.model_id!=core.model_id):
        raise ValueError("mismatched agent decision")
    for a in (Agent.RISK,Agent.COMMITTEE):
        if not any(e.agent==a and e.status==EventState.COMPLETE for e in run.events):raise ValueError("missing final gate")
    return Signal(run.profile,core.instrument.isin,core.horizon,core.generated_at,core.expires_at,
        core.entry_high,core.stop,core.target,run.forecast_return,core.model_id,core.evidence,eligibility,core.entry_low,run.result.quantity)
