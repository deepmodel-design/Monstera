"""Deterministic fictional datasets; no real index or equity performance."""
from datetime import datetime,date,time,timedelta
from decimal import Decimal as D
from .contracts import Horizon,Evidence,digest
from .feed import Candle
from .models import PriceHistory,SPECS
from .access import Rights,Use
from .profiles import presets
from .universe import IST
from .replay import Tape,Charges,Eligibility
from .validation import Fold,walk_forward,benchmark,metrics,observations,calibrate,calibration_report,ReadinessEvidence,readiness

CAPITAL=D(1000000)
def evidence(at,available,tag):
    return Evidence("Fictional fixture","fixture:"+tag,at,available,available,digest((at,available,tag)),"fixture",True)
def schedules():
    # Explicitly fictional rates, not representations of Indian tax or fees.
    return (Charges(date(1990,1,1),date(2099,12,31),*map(D,(".0003",".001",".001",".00004",".18",".00015","15",".0005",".00025",".30",".20",".125")),365,D(".20")),)
def histories(h,n=None):
    spec=SPECS[h]
    n=n or {Horizon.INTRADAY:1200,Horizon.SWING:450,Horizon.SHORT:1200,Horizon.LONG:5600}[h]
    days=datetime(2003,1,6,9,15,tzinfo=IST);ts=[]
    while len(ts)<n:
        if days.weekday()<5:
            if spec.minutes:ts.extend(days+timedelta(minutes=5*j) for j in range(75))
            else:ts.append(days)
        days+=timedelta(days=1)
    ts=tuple(ts[:n]);out=[]
    for idx in range(2):
        rows=[];p=D(100)
        for j,at in enumerate(ts):
            # Alternating synthetic regimes and deterministic noise.
            step= (D(".0008") if spec.minutes else D(".0012"))*(1 if (j//173)%4<3 else -1)
            if idx:step*=D(".55")
            noise=D(".0003")*D(j%11-5)
            close=p*(1+step+noise);r=D(".0015") if spec.minutes else D(".004")
            end=at+timedelta(minutes=5) if spec.minutes else at.replace(hour=15,minute=30)
            tag="proxy" if idx else "stock"
            rows.append(Candle("INE000B01001" if idx else "INE000A01001","NSE",at,p,max(p,close)*(1+r),min(p,close)*(1-r),close,1000000,evidence(at,end,tag)))
            p=close
        out.append(PriceHistory(tuple(rows),ts,spec.minutes,True))
    return tuple(out)

def make_folds(h,stock):
    n=len(stock.candles);warm={Horizon.INTRADAY:600,Horizon.SWING:180,Horizon.SHORT:500,Horizon.LONG:2700}[h]
    mid=(n+warm)//2
    def fold(i,j):
        return Fold(stock.candles[i-2].evidence.available_at,stock.candles[i].at,stock.candles[j].at)
    return (fold(warm,mid-2),fold(mid,n-1))

def run(horizons=tuple(Horizon),archive_root=None):
    report=[]
    rights={"fixture":Rights("fixture","synthetic",frozenset(Use),True)}
    for h in horizons:
        a,b=histories(h);folds=make_folds(h,a)
        tape=Tape(a.candles,a.expected_times,(),True);bt=Tape(b.candles,b.expected_times,(),True)
        el={(c.isin,c.evidence.available_at):Eligibility(c.isin,c.evidence.available_at,True,D(70000000),D(80000000),"Fictional sector",c.evidence) for c in a.candles}
        for p in presets():
            if p.passive:continue
            outcomes=walk_forward(p,h,a,b,tape,folds,rights,el,CAPITAL,schedules(),timedelta(seconds=30))
            detail=[];cal=None
            for i,(model,res) in enumerate(outcomes):
                ben=benchmark(bt,CAPITAL,res.start,res.end,schedules())
                elapsed=D(str((res.end-res.start).total_seconds()))/D(86400*365)
                m=metrics(res,ben,D("1.04")**elapsed)
                obs=observations(res,model.model_id)
                # Replays allow signals to be generated while a position is open.
                # Calibration takes a strictly non-overlapping subset, earliest resolved first.
                independent=[]
                for ob in sorted(obs,key=lambda x:x.called):
                    if not independent or ob.called>independent[-1].resolved:independent.append(ob)
                if i==0 and independent:
                    cal=calibrate(p.id,h,model.model_id,independent,folds[1].train_cutoff)
                cr=calibration_report(cal,independent) if i==1 and cal else {"count":0,"brier":None,"reference_brier":None,"ece":None}
                series=[(res.start,res.initial)]+[(m.at,m.equity) for m in res.marks]
                step=max(1,len(series)//40)
                sampled=tuple(series[::step]+([] if (len(series)-1)%step==0 else series[-1:]))
                if archive_root is not None:
                    from .ledger import PaperArchive
                    PaperArchive(archive_root,p.id).append_result(res)
                detail.append({"initial":res.initial,"terminal":res.terminal,"series":sampled,"open_positions":[],"fold":i+1,"start":res.start,"end":res.end,"training_samples":model.samples,"last_training_label":model.trained_until,
                    "result":m,"benchmark":ben,"calibration":cr,"rejections":len(res.rejections),"ledger_digest":digest(res)})
            last=detail[-1]["result"];cr=detail[-1]["calibration"]
            stage,reasons=readiness(p,h,ReadinessEvidence(True,False,False,False,False,True,
                D(str((folds[-1].test_end-folds[0].test_start).days))/D("365.2425"),last["excess"],last["max_drawdown"],cr["count"],cr["brier"],cr["reference_brier"],cr["ece"],None,None,False,False))
            report.append({"profile":p.id,"horizon":h,"stage":stage,"reasons":reasons,"folds":detail})
    return {"notice":"FICTIONAL DATA ONLY. Independent reset per fold; no cumulative league performance. Price-only baseline, not full-agent validation. No readiness or return promise.","cases":report}
