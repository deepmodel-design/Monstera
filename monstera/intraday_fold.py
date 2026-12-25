"""Complete bounded intraday historical fold rehearsal on synthetic sources only."""
from dataclasses import replace
from .access import Rights,Use
from datetime import date,datetime,time,timedelta
from decimal import Decimal as D
from pathlib import Path
from .contracts import Horizon,digest
from .universe import IST,known
from .universe_demo import fixture_universe
from .native_windows import _ohlcv
from .feed import parse_candles
from .candle_quality import Coverage,aggregate_completed_prefix
from .evidence import Source,Stamp,Financial,Fact,Macro,Document,Kind,Scope,Period,Metric,Unit,EvidenceStore,Clock,record_id
from .fundamentals import ResearchView
from .forecast_research import (ACTIVE,TRAIN,CAL,VALID,INTERVALS,DURATIONS,Snapshot,Window,Label,ev,fit_and_forecast,PASSIVE)
from .forecast import Forecast
from .historical_feasibility import Cohort,Sample,EMBARGO,MINIMUM,disjoint,validate_samples
from .experiment_registry import fixture_manifest
from .review_protocol import plain
from .journal import Journal
from .ledger import rows,append
from .runner import lease

SCHEMA="fixture-intraday-composed-fold-v1"
TARGET="FIXTURE_INE000A01001"
ISIN="INE000A01001"
EXCHANGE="NSE"
H=Horizon.INTRADAY
START=date(2026,8,3)
VARIANTS=("complete","missing-minute","missing-context")
COVERAGE=Coverage(True,True,False,True)
CONTEXT_POLICY="historical-fixture-quarter-macro-activity-v1"
SOURCES={"f_hist_a":Kind.FINANCIAL,"f_hist_b":Kind.FINANCIAL,"macro_hist":Kind.MACRO,
         "macro_global_hist":Kind.MACRO,"filing_hist":Kind.FILING,"news_hist_a":Kind.NEWS,"news_hist_b":Kind.NEWS}

def ts(d,h=9,m=30):return datetime.combine(d,time(h,m),IST)
def stamp(src,family,published,received=None,revision=1,supersedes=None):
    return Stamp(src,family,revision,supersedes,published,published,received or published,
                 "fixture:"+src+"/"+family,"Fictional "+family,"Inert synthetic release "+family,True)

def calendar_source():
    u,at,bars=fixture_universe()
    sessions={s.date:s for s in u.calendar.sessions if s.exchange==EXCHANGE}
    return u,at,sessions

def roster_plan(variant):
    if variant not in VARIANTS:raise ValueError("unknown intraday fixture variant")
    u,at,sessions=calendar_source()
    manifest=fixture_manifest("context-complete")
    member=next(m for m in manifest["members"] if m["eligible"])
    if member["target"]!=TARGET or member["selected_exchange"]!=EXCHANGE:raise ValueError("unexpected selected fixture")
    candidates=tuple(Cohort(H,ts(d),ts(d,10,0)) for d,s in sorted(sessions.items())
                     if d>=START and s.is_open_day and ts(d,10,0)<at)
    cohort=disjoint(candidates,EMBARGO)[:sum(MINIMUM)]
    if len(cohort)!=sum(MINIMUM):raise ValueError("insufficient fixture calendar roster")
    ctx=ContextSource()
    cutoffs=tuple(c.issued for c in cohort)+(at,)
    coverage={digest(t):digest(ctx.coverage(t)) for t in cutoffs}
    identities={digest(t):digest(u.historical(EXCHANGE,ISIN,t)) for t in cutoffs}
    return plain({"schema":SCHEMA,"variant":variant,"source_manifest":digest(manifest),
        "target":TARGET,"exchange":EXCHANGE,"cutoff":at,"calendar_digest":digest(tuple(sessions.values())),
        "source_policy":"explicit deterministic native rows; four prior complete sessions and current prefix",
        "context_policy":CONTEXT_POLICY,"expected_context_coverage":coverage,"expected_identity":identities,"embargo_seconds":int(EMBARGO.total_seconds()),"folds":MINIMUM,
        "roster":[{"fold":"train" if i<TRAIN else "calibration" if i<TRAIN+CAL else "holdout","cohort":c,"key":c.key}
                  for i,c in enumerate(cohort)],"forecast_horizon":H,"required_intervals":INTERVALS[H],
        "production_lookbacks_verified":False,"historical_eligibility_verified":False,
        "actual_data":False,"promotion_allowed":False})

class PriceSource:
    """Shared deterministic native-shaped raw rows, prior session aggregate cache."""
    def __init__(self,variant="complete",bad_day=None):
        self.u,self.cutoff,self.sessions=calendar_source()
        self.variant=variant;self.bad_day=bad_day
        self.raw_cache={};self.full_cache={}
    def session(self,d,cutoff):
        s=self.u.calendar.resolve(EXCHANGE,d,cutoff)
        if not s or not known(s.evidence,cutoff,self.u.rights) or s.evidence.retrieved_at>cutoff:
            raise ValueError("unverified historical calendar date")
        return s
    def raw(self,d):
        if d not in self.raw_cache:
            s=self.sessions[d]
            if not s.is_open_day:raise ValueError("closed session")
            rows=tuple(((s.opens+timedelta(minutes=i)).isoformat(),*_ohlcv(d,i,i+1)) for i in range(375))
            self.raw_cache[d]=rows
        return self.raw_cache[d]
    def identity(self,cutoff):
        row=self.u.historical(EXCHANGE,ISIN,cutoff)
        if row is None or not row.verified or not row.listed:raise ValueError("historical identity unavailable")
        return row
    def parsed(self,d,cutoff,raw):
        row=self.identity(cutoff)
        return parse_candles({"status":"success","data":{"candles":raw}},self.u,EXCHANGE,ISIN,row.token,cutoff,cutoff,"fixture",1)
    def prefix(self,cutoff):
        d=cutoff.astimezone(IST).date();s=self.session(d,cutoff)
        if not s.is_open_day or not s.opens<cutoff<=s.closes:raise ValueError("historical prefix outside session")
        count=int((cutoff-s.opens).total_seconds()//60)
        raw=self.raw(d)[:count]
        if self.variant=="missing-minute" and d==self.bad_day:raw=raw[:-1]
        parsed=self.parsed(d,cutoff,raw)
        result={i:aggregate_completed_prefix(parsed,s.opens,s.closes,1,i,cutoff,COVERAGE) for i in (1,5,15,60)}
        return raw,result
    def full(self,d):
        if d not in self.full_cache:
            s=self.sessions[d]
            self.full_cache[d]=self.prefix(s.closes)
        return self.full_cache[d]
    def windows(self,issued):
        d=issued.astimezone(IST).date()-timedelta(days=1);prior=[]
        while len(prior)<4:
            s=self.session(d,issued)
            if s.is_open_day:prior.append(d)
            d-=timedelta(days=1)
        prior.reverse()
        raw,now=self.prefix(issued)
        sources=[(d,*self.full(d)) for d in prior]+[(issued.astimezone(IST).date(),raw,now)]
        identity=self.identity(issued)
        # Only visible historical identity/calendar/price bytes, no future rows.
        source_digest=digest((identity,issued,tuple((d,digest(r)) for d,r,_ in sources),
                              tuple(self.sessions[d] for d,_,_ in sources),COVERAGE))
        windows=[];proof=[]
        for i in (1,5,15,60):
            bars=tuple(b for _,_,group in sources for b in group[i])[-21:]
            if len(bars)!=21 or any(b.evidence.retrieved_at>issued or b.evidence.available_at>issued for b in bars):
                raise ValueError("historical window unavailable")
            if any(a.at>=b.at for a,b in zip(bars,bars[1:])):raise ValueError("historical candle overlap")
            interval=str(i)+"m";closes=tuple(b.close for b in bars)
            w=Window(interval,issued,closes,ev(issued,"composed-historical-window",digest((interval,issued,closes))))
            windows.append(w);proof.append({"interval":interval,"bars":digest(bars),"window":digest(w),
                "first_at":bars[0].at,"last_at":bars[-1].at,"last_available":bars[-1].evidence.available_at,"count":21})
        bar=now[1][-1]
        if bar.at+timedelta(minutes=1)!=issued:raise ValueError("no exact issue price")
        return tuple(windows),tuple(proof),source_digest,bar,raw
    def label_bar(self,maturity,issue_prefix):
        raw,now=self.prefix(maturity)
        if raw[:len(issue_prefix)]!=issue_prefix:raise ValueError("historical issue prefix changed")
        b=now[1][-1]
        if b.at+timedelta(minutes=1)!=maturity:raise ValueError("missing exact maturity price")
        return b,digest((self.identity(maturity),maturity,raw,COVERAGE))

class ContextSource:
    """Shared fictional release calendar; exact visible source coverage per cutoff."""
    def __init__(self,variant="complete",bad_day=None):
        u,self.cutoff,sessions=calendar_source()
        self.variant=variant;self.bad_day=bad_day
        self.sources=tuple(Source(k,v,"Fictional "+k,"fixture",True) for k,v in SOURCES.items())
        self.rights=(Rights("fixture","synthetic",frozenset({Use.RESEARCH,Use.STORAGE,Use.PAPER}),True),)
        self.financial_schedule=[];self.macro_schedule=[];self.rate_schedule=[];records=[]
        for q,(start,end,release) in enumerate(((date(2026,4,1),date(2026,6,30),date(2026,7,24)),
                                               (date(2026,7,1),date(2026,9,30),date(2026,10,24)))):
            publication=ts(release,12);self.financial_schedule.append((publication,start,end))
            for source in ("f_hist_a","f_hist_b"):
                old_start=start.replace(year=2025);old_end=end.replace(year=2025)
                prior=Financial(stamp(source,"prior"+str(q),ts(release.replace(year=2025),12)),
                    ISIN,Scope.CONSOLIDATED,Period.QUARTER,old_start,old_end,(Fact(Metric.REVENUE,D(100+q*5),Unit.INR_CRORE),))
                current=Financial(stamp(source,"current"+str(q),publication),
                    ISIN,Scope.CONSOLIDATED,Period.QUARTER,start,end,(Fact(Metric.REVENUE,D(115+q*9),Unit.INR_CRORE),
                    Fact(Metric.PAT,D(10+q),Unit.INR_CRORE),Fact(Metric.CFO,D(13+q),Unit.INR_CRORE),
                    Fact(Metric.CAPEX,D(4),Unit.INR_CRORE)))
                records.extend((prior,current))
                revised=replace(current,stamp=stamp(source,"current"+str(q),publication+timedelta(days=20),
                    publication+timedelta(days=21),2,record_id(current)),
                    facts=tuple(replace(f,value=f.value-D(2)) if f.metric==Metric.REVENUE else f for f in current.facts))
                records.append(revised)
        for month in range(6,12):
            start=date(2026,month,1);following=date(2026,month+1,1);end=following-timedelta(days=1)
            pub=ts(date(2026,month+1,12),12);self.macro_schedule.append((pub,start,end))
            records.append(Macro(stamp("macro_hist","cpi"+str(month),pub),"cpi","IN","monthly","NSA",
                                 start,end,D("3.5")+D(month%4)/D(10),Unit.PERCENT))
        for d,session in sorted(sessions.items()):
            if not session.is_open_day:continue
            pub=session.closes
            self.rate_schedule.append((pub,d))
            records.append(Macro(stamp("macro_global_hist","rate"+d.isoformat(),pub),"rate","US","daily","NA",
                                 d,d,D("3")+D(d.day%5)/D(10),Unit.PERCENT))
            if d.day%7==0:
                for source,kind,minute in (("filing_hist",Kind.FILING,0),("news_hist_a",Kind.NEWS,5),("news_hist_b",Kind.NEWS,10)):
                    t=ts(d,10,minute)
                    records.append(Document(stamp(source,"story"+d.isoformat(),t),kind,(ISIN,),"activity","event"+d.isoformat()))
        self.records=tuple(records)
        # Baseline explicit complete receipt roster, not an external attestation.
    def coverage(self,issued):
        visible=tuple(r for r in self.records if r.stamp.received_at<=issued and r.stamp.event_at<=issued)
        return {k:tuple(sorted(record_id(r) for r in visible if r.stamp.source_id==k)) for k in SOURCES}
    def features(self,issued,expected=None):
        baseline=tuple(r for r in self.records if r.stamp.received_at<=issued and r.stamp.event_at<=issued)
        observed=baseline
        if self.variant=="missing-context" and issued.astimezone(IST).date()==self.bad_day:
            observed=tuple(r for r in baseline if r.stamp.source_id!="news_hist_b")
        ids=lambda items,k:tuple(sorted(record_id(r) for r in items if r.stamp.source_id==k))
        coverage={k:ids(baseline,k) for k in SOURCES}
        if expected is not None and digest(coverage)!=expected:raise ValueError("historical context precommit mismatch")
        if any(ids(observed,k)!=v for k,v in coverage.items()):raise ValueError("required historical context coverage incomplete")
        st=EvidenceStore(self.sources,self.rights,observed);view=ResearchView(st,issued,Clock.LIVE)
        _,start,end=max(x for x in self.financial_schedule if x[0]<=issued)
        _,ms,me=max(x for x in self.macro_schedule if x[0]<=issued)
        _,rate_day=max(x for x in self.rate_schedule if x[0]<=issued)
        query=(ISIN,Scope.CONSOLIDATED,Period.QUARTER,start,end)
        active={record_id(r):r for r in st.asof(issued,Clock.LIVE)}
        for source in ("f_hist_a","f_hist_b"):
            for yy,metrics in ((start.year,{Metric.REVENUE,Metric.PAT,Metric.CFO,Metric.CAPEX}),(start.year-1,{Metric.REVENUE})):
                hits=[r for r in active.values() if isinstance(r,Financial) and r.stamp.source_id==source and
                      r.key==(ISIN,Scope.CONSOLIDATED,Period.QUARTER,start.replace(year=yy),end.replace(year=yy))]
                if len(hits)!=1 or not metrics<={f.metric for f in hits[0].facts}:raise ValueError("historical comparable financial input missing")
        values={"yoy":view.yoy(*query,Metric.REVENUE),"cash":view.cash_conversion(*query),"fcf":view.free_cash_flow(*query),
                "cpi":view.macro("cpi","IN","monthly","NSA",Unit.PERCENT,ms,me),
                "rate":view.macro("rate","US","daily","NA",Unit.PERCENT,rate_day,rate_day)}
        if any(x.value is None or not x.record_ids or any(i not in active for i in x.record_ids) for x in values.values()):
            raise ValueError("missing/conflicting historical context")
        if (issued.date()-end).days>130 or (issued.date()-me).days>45 or (issued.date()-rate_day).days>7:
            raise ValueError("stale historical context")
        window=issued-timedelta(days=60);events=[]
        for g in view.events(ISIN):
            copies=tuple((x["record_id"],active[x["record_id"]].stamp.source_id,x["kind"],x["available_at"])
                         for x in g["sources"] if active[x["record_id"]].stamp.event_at>=window)
            if copies:events.append((g["event_key"],g["entities"],copies))
        n=sum(any(x[2]==Kind.NEWS for x in g[2]) for g in events)
        clip=lambda x,lim:max(-lim,min(lim,x))
        features=(clip((values["yoy"].value+values["cash"].value-D(100))/D(10000),D(".02")),
                  clip(-(values["cpi"].value+values["rate"].value)/D(1000),D(".01")),min(D(".01"),D(n)/D(1000)))
        return features,{"policy":CONTEXT_POLICY,"clock":Clock.LIVE,"cutoff":issued,"coverage":coverage,
            "source_digest":digest((self.sources,self.rights,observed,issued)),
            "inputs":values,"events":events,"unique_news_events":n,"feature_digest":digest(features)}

def _snapshot_with(context,issued,windows,proof,source,bar,prefix,expected_context=None):
    values,cp=context.features(issued,expected_context)
    f,m,n=values
    ss=Snapshot(TARGET,H,issued,issued+DURATIONS[H],windows,f,m,n,
        ev(issued,"historical-composed-context",digest((TARGET,issued,f,m,n))))
    return ss,{"native":proof,"source_digest":source,"context":cp,"issue_bar":digest(bar)},bar,prefix

def row(prices,context,c,expected_context=None,expected_identity=None):
    if expected_identity is not None and digest(prices.identity(c.issued))!=expected_identity:raise ValueError("historical identity precommit mismatch")
    windows,proof,source,bar,prefix=prices.windows(c.issued)
    ss,meta,bar,prefix=_snapshot_with(context,c.issued,windows,proof,source,bar,prefix,expected_context)
    close,maturity_source=prices.label_bar(c.maturity,prefix)
    y=close.close/bar.close-D(1)
    label=Label(ss,c.maturity,y,ev(c.maturity,"historical-composed-price",digest((TARGET,H,c.maturity,y))))
    sample=Sample(TARGET,c,c.issued,c.maturity,digest(ss),digest(label),digest((meta,maturity_source,digest(close))))
    report={"sample":sample,"features":meta,"issue_price":bar.close,"maturity_price":close.close,
            "maturity_bar":digest(close),"maturity_source":maturity_source,"realized":y}
    return label,sample,report

def _cohort(v):
    return Cohort(H,datetime.fromisoformat(v["issued"]),datetime.fromisoformat(v["maturity"]))

def compose_fold(plan):
    planned=tuple(_cohort(x["cohort"]) for x in plan["roster"])
    bad_day=planned[TRAIN+CAL].issued.astimezone(IST).date()
    prices=PriceSource(plan["variant"],bad_day);ctx=ContextSource(plan["variant"],bad_day)
    if digest(tuple(prices.sessions.values()))!=plan["calendar_digest"]:raise ValueError("historical calendar precommit mismatch")
    samples=[];labels=[];reports=[]
    for i,c in enumerate(planned):
        try:
            lab,sample,report=row(prices,ctx,c,plan["expected_context_coverage"][digest(c.issued)],plan["expected_identity"][digest(c.issued)]);samples.append(sample);labels.append(lab)
            reports.append({"key":c.key,"fold":plan["roster"][i]["fold"],"status":"completed","report":report})
        except (ValueError,PermissionError,LookupError) as exc:
            reports.append({"key":c.key,"fold":plan["roster"][i]["fold"],"status":"blocked","reason":str(exc)})
    cutoff=datetime.fromisoformat(plan["cutoff"])
    gate=validate_samples(TARGET,planned,tuple(samples),cutoff)
    current=None;current_meta=None
    try:
        if digest(prices.identity(cutoff))!=plan["expected_identity"][digest(cutoff)]:raise ValueError("historical current identity precommit mismatch")
        win,proof,source,b,prefix=prices.windows(cutoff)
        current,current_meta,_,_=_snapshot_with(ctx,cutoff,win,proof,source,b,prefix,plan["expected_context_coverage"][digest(cutoff)])
    except (ValueError,PermissionError,LookupError) as exc:current_meta={"blocked":str(exc)}
    result={"plan_digest":digest(plan),"cases":reports,"sample_gate":gate,"current_snapshot":digest(current) if current else None,
            "current_evidence":current_meta,"history_digest":digest(labels),"production_ready":False}
    return plain(result),tuple(labels),current

def fit_fixture(composed,history,current):
    # No complete exact roster => do not fit any profile. No real promotion.
    if composed["history_digest"]!=digest(history) or composed["current_snapshot"]!=(digest(current) if current else None):
        raise ValueError("fitted input differs from sealed historical evidence")
    result=[]
    for p in ACTIVE:
        if not composed["sample_gate"]["complete"] or current is None:
            result.append({"profile":p,"status":"NOT_READY","reason":"incomplete precommitted historical fold"});continue
        try:
            f,m=fit_and_forecast(p,history,current)
            result.append({"profile":p,"status":"fictional_fit_only","forecast":f,"metrics":m,"independent_review_complete":False,"promotion_allowed":False})
        except ValueError as exc:
            result.append({"profile":p,"status":"NOT_READY","reason":str(exc)})
    passive=Forecast("vidura",TARGET,H,current.issued,current.maturity,"fictional-passive-v1",PASSIVE) if composed["sample_gate"]["complete"] and current else None
    return plain({"composed_digest":digest(composed),"models":result,"passive_forecast":passive,"prospective_current_outcome":None,"real_approvals":0,"actual_data":False,
                  "promotion_allowed":False,"production_lookbacks_verified":False,"historical_eligibility_verified":False})

def run(root,phase="audit",variant="complete"):
    root=Path(root)
    if phase not in ("audit","status"):raise ValueError("unknown composed-fold phase")
    if root.is_symlink():raise ValueError("symlink fold root")
    root.mkdir(parents=True,exist_ok=True)
    path=root/"intraday-fold.sqlite3"
    with lease(root/"intraday-fold.lock"):
        if any(x.name not in {"intraday-fold.lock","intraday-fold.sqlite3"} or x.is_symlink() for x in root.iterdir()):
            raise ValueError("foreign fold state")
        if phase=="status" and not path.exists():raise ValueError("fold not sealed")
        j=Journal(path)
        try:
            old=rows(j);plan=roster_plan(variant)
            if not old:
                if phase=="status":raise ValueError("fold not sealed")
                append(j,"plan",plan,old);old=rows(j)
            if len(old)>3 or old[0][1]!="plan" or old[0][2]!=plan:raise ValueError("fold plan mismatch")
            if phase=="status" and len(old)!=3:raise ValueError("fold processing incomplete")
            composed,history,current=compose_fold(plan)
            if len(old)==1:append(j,"composed",composed,old);old=rows(j)
            elif old[1][1]!="composed" or old[1][2]!=composed:raise ValueError("fold evidence mismatch")
            fitted=fit_fixture(composed,history,current)
            if len(old)==2:append(j,"fitted",fitted,old)
            elif old[2][1]!="fitted" or old[2][2]!=fitted:raise ValueError("fold fit mismatch")
            return {"schema":SCHEMA,"plan":plan,"composition":composed,"fits":fitted,
                    "actual_data":False,"model_calls":0,"promotion_allowed":False}
        finally:j.close()
