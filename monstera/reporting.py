"""Fictional workflow funnels and independently reconciled virtual MIS.

The journal, not a dashboard animation, is the evidence. Open/partial
cycles are never counted as completed performance. No actual ledger,
broker, external message or live market data is accessed.
"""
from datetime import datetime,timezone,date
from decimal import Decimal as D
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
import csv,io,json
from .contracts import Agent,Horizon,canonical,digest
from .profiles import presets
from .scenario import SYMBOLS,SECTORS,frame
from .universe import IST

PROFILE_IDS=tuple(p.id for p in presets())
ACTIVE=PROFILE_IDS[:-1]
STAGES=tuple(a.value for a in Agent)
TERMINAL={"complete","rejected","veto","error","skipped"}
TOL=D("0.00000001")  # INR, much less than one paisa
def utcnow():return datetime.now(timezone.utc)
def dd(v):return D(str(v))
def dt(v):return datetime.fromisoformat(v) if isinstance(v,str) else v
def asjson(v):return json.loads(canonical(v))
def candidate_key(isin,horizon):return f"{isin}|{horizon}"
@lru_cache(maxsize=4)
def cached_frame(cycle):return frame(cycle)

def fixture_manifest(f,enabled):
    """Derive inputs from the actual immutable frame; no claimed exchange coverage."""
    out=[]
    for h,bars in f.stock:
        isins={b.isin for b in bars}
        if len(isins)!=1:raise ValueError("fixture identity changed")
        i=next(iter(isins))
        out.append({"key":candidate_key(i,h.value),"isin":i,"symbol":SYMBOLS[h],"sector":SECTORS[h],
                    "horizon":h.value,"enabled":h.value in enabled,"source":"synthetic fixture frame"})
    return out

def empty_traces(manifest):
    return {c["key"]:{"state":"pending" if c["enabled"] else "disabled","events":[]} for c in manifest}

def archive_traces(manifest,record):
    p=record["profile"];r=record["result"]
    trace=empty_traces(manifest);byh={c["horizon"]:c for c in manifest}
    disabled=set()
    for e in r["events"]:
        if e["kind"]=="scan_disabled":
            c=byh[e["horizon"]]
            if c["enabled"] or c["isin"]!=e["isin"] or c["key"] in disabled:raise ValueError("invalid disabled trace")
            disabled.add(c["key"])
    if disabled!={c["key"] for c in manifest if not c["enabled"]}:raise ValueError("missing disabled scan records")
    scanned=set()
    for s in r["scans"]:
        c=byh[s["horizon"]];k=c["key"]
        if not c["enabled"] or s["profile"]!=p or s["symbol"]!=c["symbol"] or k in scanned:raise ValueError("foreign or duplicate scan")
        if not s["events"] or any(e["run_id"]!=s["run_id"] for e in s["events"]):raise ValueError("scan run binding")
        scanned.add(k);trace[k]={"state":"completed","events":s["events"]}
    if scanned!={c["key"] for c in manifest if c["enabled"]}:raise ValueError("incomplete committed scan coverage")
    return trace

def summarize_funnel(manifest,traces,profile):
    """Cumulative intersection of actual gate passes, not a claim that
    analysts stopped sequentially. Count unique ISINs separately from
    ISIN×horizon candidates. Pending work is never counted as passed."""
    if profile not in ACTIVE:raise ValueError("active profile required")
    ids={c["key"]:c for c in manifest}
    if len(ids)!=len(manifest) or set(ids)!=set(traces):raise ValueError("incomplete or duplicate funnel manifest")
    evaluated={};detail=[]
    for k,c in ids.items():
        if k!=candidate_key(c["isin"],c["horizon"]) or c["horizon"] not in tuple(h.value for h in Horizon) or type(c["enabled"])!=bool:raise ValueError("invalid candidate identity")
        t=traces[k];states={};all_events=t["events"];run=None;last_stage=-1
        if t["state"] not in {"pending","running","completed","disabled"}:raise ValueError("invalid trace state")
        if c["enabled"]==(t["state"]=="disabled"):raise ValueError("horizon eligibility mismatch")
        if not c["enabled"] and all_events:raise ValueError("disabled candidate cannot have events")
        for seq,e in enumerate(all_events,1):
            if e["profile"]!=profile or e["seq"]!=seq or e["agent"] not in STAGES or e["status"] not in TERMINAL|{"running"}:raise ValueError("invalid workflow trace")
            if run is None:run=e["run_id"]
            if e["run_id"]!=run:raise ValueError("mixed run")
            a=e["agent"];prev=states.get(a);index=STAGES.index(a)
            if index<last_stage or index>last_stage+1 or index>last_stage and last_stage>=0 and states.get(STAGES[last_stage]) not in TERMINAL:raise ValueError("out-of-order agent stages")
            last_stage=index
            if prev in TERMINAL or prev=="running" and e["status"]=="running":raise ValueError("duplicate terminal/running event")
            states[a]=e["status"]
        if t["state"]=="completed" and (set(states)!=set(STAGES) or any(s not in TERMINAL for s in states.values())):raise ValueError("incomplete terminal agent trace")
        if t["state"]=="pending" and all_events:raise ValueError("pending candidate cannot have events")
        evaluated[k]=states
        reason=next((e for stage in STAGES for e in all_events if e["agent"]==stage and e["status"] in TERMINAL-{"complete"}),None)
        detail.append({**c,"state":t["state"],"run_id":run,"first_nonpass":reason,"events":all_events})
    def counts(keys):
        return {"candidate_count":len(keys),"unique_stock_count":len({ids[k]["isin"] for k in keys})}
    survive=set(ids);gates=[{"stage":"input",**counts(survive),"evaluated":len(survive),"pending":0,"failures":0}]
    survive={k for k in survive if ids[k]["enabled"]}
    gates.append({"stage":"enabled",**counts(survive),"evaluated":len(ids),"pending":0,"failures":len(ids)-len(survive)})
    for a in STAGES:
        prior=survive
        complete={k for k,st in evaluated.items() if st.get(a)=="complete"}
        terminals={k for k,st in evaluated.items() if st.get(a) in TERMINAL}
        survive=prior&complete
        gates.append({"stage":a,**counts(survive),"evaluated":len(terminals),
                      "pending":len(ids)-len(terminals)-sum(not x["enabled"] for x in manifest),
                      "failures":len(prior&terminals-complete),
                      "status_counts":{s:sum(st.get(a)==s for st in evaluated.values()) for s in ("complete","rejected","veto","error","skipped","running")}})
    return {"profile":profile,"actual_market":False,"coverage":"Only the recorded fictional input universe; not all NSE stocks",
            "gates":gates,"candidates":detail,"notice":"Survivors pass all gates cumulatively. Seven analysts may still evaluate stocks removed earlier; evaluated counts are actual terminal agent events."}

class LiveFunnel:
    """Transient atomic dashboard projection of genuine agent callbacks.
    Durable journal records remain the authoritative completed-cycle audit.
    Recovery discards interrupted partial traces and reloads already committed profile records."""
    def __init__(self,path,manifest,cycle,raw_hash):
        self.path=Path(path)
        self.manifest=manifest
        self.data={"cycle":cycle,"raw_hash":raw_hash,"manifest":manifest,"actual_market":False,
                   "profiles":{p:empty_traces(manifest) for p in ACTIVE},"status":"processing","profile":None}
        self.write()
    def write(self):
        from .dashboard import write_json
        self.data["updated_at"]=utcnow();write_json(self.path,self.data)
    def observe(self,profile,horizon,kind,payload):
        c=next(x for x in self.manifest if x["horizon"]==horizon.value)
        t=self.data["profiles"][profile][c["key"]];self.data["profile"]=profile
        if kind=="start":
            if t["state"]!="pending":raise ValueError("duplicate scan start")
            t["state"]="running"
        elif kind=="disabled":
            if c["enabled"]:raise ValueError("wrong disabled trace")
            t["state"]="disabled"
        elif kind=="event":
            if t["state"]!="running":raise ValueError("event outside running scan")
            t["events"].append(payload)
        elif kind=="finished":
            if t["state"]!="running":raise ValueError("scan finished without start")
            t["state"]="completed"
        else:raise ValueError("unknown funnel callback")
        self.write()
    def archive(self,record):
        if record["profile"] in ACTIVE:self.data["profiles"][record["profile"]]=archive_traces(self.manifest,record)
        self.write()
    def finish(self,status):
        self.data["status"]=status;self.write()

def get_funnel(league,profile,cycle="latest"):
    if profile not in ACTIVE:raise ValueError("active profile required")
    done,pending=league._coord_state();league._verify_committed(done)
    path=league.root/"workflow_live.json"
    if cycle=="live":
        if path.is_file():
            from .dashboard import read_json
            snapshot=read_json(path)
            # A stale/interrupted projection is explicitly non-committed.
            age=max(0,(utcnow()-dt(snapshot["updated_at"])).total_seconds())
            health=read_json(league.health_path) if league.health_path.is_file() else {}
            if snapshot["cycle"]>done:
                if pending is None or pending["cycle"]!=snapshot["cycle"] or pending["raw_hash"]!=snapshot["raw_hash"]:raise ValueError("live projection not bound to coordinator")
                status="processing" if snapshot["status"]=="processing" and age<=90 and health.get("status")=="processing" and health.get("cycle")==snapshot["cycle"] else "interrupted_or_stale"
                return {**summarize_funnel(snapshot["manifest"],snapshot["profiles"][profile],profile),"cycle":snapshot["cycle"],"committed":False,
                        "status":status,"last_observed_profile":snapshot["profile"],"updated_at":snapshot["updated_at"],"raw_hash":snapshot["raw_hash"]}
        cycle="latest"
    if cycle=="latest":cycle=done
    if not done and not cycle:return {"profile":profile,"status":"not_started","committed":False,"gates":[],"candidates":[],"actual_market":False,"coverage":"No completed fixture cycle"}
    if type(cycle)!=int or not 1<=cycle<=done:raise LookupError("completed cycle required")
    record=league.history(profile,cycle);f=cached_frame(cycle)
    if f.raw_hash!=record["raw_hash"]:raise ValueError("fixture raw hash mismatch")
    starts=[v for _,k,v,_ in league._log(league.coord) if k=="cycle_started" and v["cycle"]==cycle]
    if len(starts)!=1:raise ValueError("missing frozen universe/horizon control")
    manifest=fixture_manifest(f,starts[0]["horizons"])
    return {**summarize_funnel(manifest,archive_traces(manifest,record),profile),"cycle":cycle,"committed":True,"status":"committed",
            "updated_at":record["recorded_at"],"raw_hash":record["raw_hash"],"fixture_day":f.day}

# MIS: all values derived from committed profile records. Reconcile independently.
def near(a,b,what):
    if abs(a-b)>TOL:raise ValueError("MIS reconciliation failed: "+what)

def group_key(idea):return (idea["isin"],idea["symbol"],idea["sector"],idea["horizon"],idea["model_id"])
def group_detail(k):return dict(zip(("isin","symbol","sector","horizon","model_id"),k))
def blank():return {"realized":D(0),"unrealized_change":D(0),"net_pnl":D(0),"fees":D(0),"taxes":D(0),"entries":0,"exits":0}
def total(groups):
    o=blank()
    for x in groups:
        for k in o:o[k]+=x[k]
    return o

def positions_value(book,ideas):
    out={}
    for i,p in book["positions"].items():
        a=ideas.get(p["idea_id"])
        if a is None or a["isin"]!=i or a["horizon"]!=p["horizon"] or a["sector"]!=p["sector"]:raise ValueError("missing position strategy evidence")
        value=dd(book["marks"][i])*p["qty"];u=value-dd(p["basis"])-dd(p["entry_fee"])
        out[i]={**group_detail(group_key(a)),"qty":p["qty"],"mark":dd(book["marks"][i]),"entry":dd(p["entry"]),
                "entered":p["entered"],"idea_id":p["idea_id"],"value":value,"unrealized":u,"basis":dd(p["basis"]),"entry_fee":dd(p["entry_fee"])}
    return out

def make_idea_index(profile,records):
    out={}
    for record in records:
        if record["profile"]!=profile:raise ValueError("foreign profile in MIS")
        for s in record["result"]["scans"]:
            if not s["result"] or s["result"]["disposition"]!="RESEARCH_ONLY":continue
            e=s["idea"];a=e["idea"];i=a["instrument"];id=s["result"]["idea_id"]
            if e["profile"]!=profile or s["profile"]!=profile or s["result"]["profile"]!=profile or a["horizon"]!=s["horizon"] or i["symbol"]!=s["symbol"] or not a["model_id"].startswith(profile+":") or s["model"]["model_id"]!=a["model_id"] or digest(e)!=id:raise ValueError("foreign idea attribution")
            item={"isin":i["isin"],"symbol":i["symbol"],"sector":i["sector"],"horizon":a["horizon"],"model_id":a["model_id"],"generated_at":a["generated_at"],"expires_at":a["expires_at"],"entry_low":a["entry_low"],"entry_high":a["entry_high"],"quantity":s["result"]["quantity"],"run_id":s["run_id"]}
            if id in out and out[id]!=item:raise ValueError("conflicting strategy attribution")
            out[id]=item
    return out

def active_mis(league,profile,start,end,horizon="all",sector="all",model="all"):
    records,_=league._profile_records(profile);records=records[:end]
    if len(records)!=end:raise ValueError("missing committed MIS coverage")
    ideas=make_idea_index(profile,records)
    previous=records[start-2]["result"] if start>1 else None
    prior=previous["state"] if previous else {"positions":{},"marks":{},"cash":str(league.capital),"fees":"0","taxes":"0","trades":0}
    old_nav=dd(previous["nav"]) if previous else league.capital
    opening_nav=old_nav
    daily=[];all_trades=[];agg=defaultdict(blank);all_positions={}
    def included(k):return (horizon=="all" or k[3]==horizon) and (sector=="all" or k[2]==sector) and (model=="all" or k[4]==model)
    for record in records[start-1:end]:
        r=record["result"];book=r["state"];cycle=record["cycle"]
        day=dt(r["fixture_end"]).astimezone(IST).date().isoformat()
        opening=positions_value(prior,ideas);closing=positions_value(book,ideas)
        near(dd(prior["cash"])+sum((v["value"] for v in opening.values()),D(0)),old_nav,"opening NAV")
        current={i:dict(v) for i,v in opening.items()}
        movements=defaultdict(blank);cash_move=D(0);fees=D(0);taxes=D(0);exits=0;previous_at=None
        for i,v in opening.items():movements[group_key(v)]["unrealized_change"]-=v["unrealized"]
        for e in r["events"]:
            t=dt(e["at"])
            if previous_at and t<previous_at:raise ValueError("out-of-order cycle event")
            previous_at=t
            if e["kind"] not in {"paper_entry","paper_exit"}:continue
            a=ideas.get(e["idea_id"]);i=e["isin"]
            if a is None or a["isin"]!=i or a["horizon"]!=e["horizon"] or dt(a["generated_at"])>=t:raise ValueError("missing/invalid fill signal provenance")
            k=group_key(a);fee=dd(e["fee"]);tax=dd(e.get("tax","0"));qty=e["qty"];price=dd(e["price"]);gross=qty*price
            if type(qty)!=int or qty<=0 or price<=0 or fee<0 or tax<0:raise ValueError("invalid fill amounts")
            g=movements[k];g["fees"]+=fee;g["taxes"]+=tax;fees+=fee;taxes+=tax
            if e["kind"]=="paper_entry":
                if i in current or tax or qty>a["quantity"] or t>=dt(a["expires_at"]) or not dd(a["entry_low"])<=price<=dd(a["entry_high"]):raise ValueError("duplicate, taxed or out-of-band entry")
                current[i]={"qty":qty,"basis":gross,"entry_fee":fee,"idea_id":e["idea_id"],"entered":e["at"],"entry":price,**group_detail(k)}
                g["entries"]+=1;cash_move-=gross+fee
                realized=None
            else:
                old=current.pop(i,None)
                if old is None or old["qty"]!=qty or old["idea_id"]!=e["idea_id"]:raise ValueError("unmatched paper exit")
                realized=gross-fee-old["basis"]-old["entry_fee"]-tax
                near(realized,dd(e["pnl"]),"realized exit")
                g["realized"]+=dd(e["pnl"]);g["exits"]+=1;exits+=1;cash_move+=gross-fee-tax
            if included(k):
                all_trades.append({"cycle":cycle,"fixture_day":day,"profile":profile,**group_detail(k),"at":e["at"],"receipt":record["recorded_at"],
                                   "side":"ENTRY" if e["kind"]=="paper_entry" else "EXIT","qty":qty,"price":price,"gross":gross,"fee":fee,"tax":tax,
                                   "realized_net_trade_pnl":dd(e["pnl"]) if realized is not None else None,"reason":e.get("reason","validated fixture entry"),
                                   "idea_id":e["idea_id"],"run_id":a["run_id"],"raw_hash":record["raw_hash"]})
        if set(current)!=set(closing):raise ValueError("paper position set reconciliation")
        for i,v in closing.items():
            x=current[i]
            if x["qty"]!=v["qty"] or x["idea_id"]!=v["idea_id"] or dt(x["entered"])!=dt(v["entered"]):raise ValueError("position quantity/idea reconciliation")
            near(x["basis"],v["basis"],"position basis");near(x["entry_fee"],v["entry_fee"],"position fee")
            movements[group_key(v)]["unrealized_change"]+=v["unrealized"]
        near(dd(prior["cash"])+cash_move,dd(book["cash"]),"cash")
        near(dd(prior["fees"])+fees,dd(book["fees"]),"fees");near(dd(prior["taxes"])+taxes,dd(book["taxes"]),"taxes")
        if prior["trades"]+exits!=book["trades"]:raise ValueError("exit count reconciliation")
        nav=dd(r["nav"]);near(dd(book["cash"])+sum((v["value"] for v in closing.values()),D(0)),nav,"end NAV")
        for k,g in movements.items():
            g["net_pnl"]=g["realized"]+g["unrealized_change"]
            for field in g:agg[k][field]+=g[field]
        all_totals=total(movements.values());selected=total(g for k,g in movements.items() if included(k))
        near(all_totals["net_pnl"],nav-old_nav,"daily marked P&L")
        daily.append({"cycle":cycle,"fixture_day":day,"receipt":record["recorded_at"],"raw_hash":record["raw_hash"],
                      "opening_nav":old_nav,"closing_nav":nav,"opening_cash":dd(prior["cash"]),"closing_cash":dd(book["cash"]),
                      "portfolio_nav_change":nav-old_nav,"reconciliation_residual":(nav-old_nav)-all_totals["net_pnl"],
                      **all_totals,"selected":selected,"max_drawdown":dd(book["max_drawdown"])})
        old_nav=nav;prior=book;all_positions=closing
    all_totals=total(agg.values());selected=total(g for k,g in agg.items() if included(k))
    near(all_totals["net_pnl"],old_nav-opening_nav,"range marked P&L")
    opts={"sectors":sorted({k[2] for k in agg}),"models":sorted({k[4] for k in agg})}
    return {"profile":profile,"start":start,"end":end,"daily":daily,"trades":all_trades,"breakdown":[{**group_detail(k),**v} for k,v in sorted(agg.items()) if included(k)],
            "positions":[v for v in all_positions.values() if included(group_key(v))],"options":opts,"opening_nav":opening_nav,"closing_nav":old_nav,"totals":all_totals,"selected_totals":selected,"actual_market":False,"reconciled":True,
            "notice":"Virtual mark-to-market: realized net lifetime P&L of exits plus change in unrealized P&L including entry fees. Fees/taxes already included; do not deduct twice. Filters change selected P&L, not total portfolio NAV."}

def mis_report(league,profile,start=1,end=None,horizon="all",sector="all",model="all",from_date=None,to_date=None):
    if profile not in PROFILE_IDS or horizon not in ("all",*(h.value for h in Horizon)):raise ValueError("invalid MIS filter")
    if not isinstance(sector,str) or not isinstance(model,str) or len(sector)>100 or len(model)>120:raise ValueError("invalid MIS filter")
    done,_=league._coord_state();league._verify_committed(done)
    empty={"profile":profile,"actual_market":False,"reconciled":False,"daily":[],"trades":[],"breakdown":[],"positions":[],"options":{"sectors":[],"models":[]},"notice":"No completed fixture sessions available"}
    if from_date is not None or to_date is not None:
        if start!=1 or end is not None:raise ValueError("choose cycle range or fixture date range, not both")
        lo=date.fromisoformat(from_date) if from_date is not None else date.min
        hi=date.fromisoformat(to_date) if to_date is not None else date.max
        if lo>hi:raise ValueError("date range reversed")
        covered=[v["cycle"] for _,k,v,_ in league._log(league.coord) if k=="cycle_committed" and v["cycle"]<=done and lo<=date.fromisoformat(v["fixture_day"])<=hi]
        if not covered:return {**empty,"notice":"No completed fixture sessions in the selected date range"}
        start,end=min(covered),max(covered)
    if not done and end is None:return empty
    end=done if end is None else end
    if type(start)!=int or type(end)!=int or not 1<=start<=end<=done:raise LookupError("completed cycle range required")
    if profile in ACTIVE:return active_mis(league,profile,start,end,horizon,sector,model)
    if (horizon,sector,model)!=("all","all","all"):raise ValueError("benchmark cannot be filtered by trade attributes")
    rec,_=league._profile_records("vidura");old=dd(rec[start-2]["result"]["nav"]) if start>1 else league.capital
    initial=old;daily=[]
    for record in rec[start-1:end]:
        r=record["result"];nav=dd(r["nav"])
        if r["events"] or r["scans"] or r["state"] is not None:raise ValueError("benchmark active ledger forbidden")
        daily.append({"cycle":record["cycle"],"fixture_day":r["fixture_day"],"receipt":record["recorded_at"],"raw_hash":record["raw_hash"],
                      "opening_nav":old,"closing_nav":nav,"portfolio_nav_change":nav-old,"net_pnl":nav-old,"opening_cash":None,"closing_cash":None,
                      "realized":None,"unrealized_change":None,"fees":None,"taxes":None,"max_drawdown":dd(r["max_drawdown"]),"selected":{"net_pnl":nav-old}})
        old=nav
    return {"profile":profile,"start":start,"end":end,"daily":daily,"trades":[],"breakdown":[],"positions":[],"options":{"sectors":[],"models":[]},"opening_nav":initial,"closing_nav":old,"totals":{"net_pnl":old-initial},"selected_totals":{"net_pnl":old-initial},"actual_market":False,"reconciled":True,
            "notice":"Passive fictional total-return benchmark proxy. Marked NAV change includes assumed fund expense; no active trading, cash, realized or liquidation-tax breakdown."}

def mis_csv(report,kind):
    """CSV of authorized synthetic derived results only; escape formula-like text."""
    if report.get("actual_market") is not False or kind not in {"daily","trades","breakdown","positions"}:raise PermissionError("synthetic MIS export only")
    items=report[kind]
    buf=io.StringIO(newline="");writer=csv.writer(buf)
    fields=list(dict.fromkeys(k for row in items for k in row if k!="selected"))
    if kind=="daily":fields+=list(dict.fromkeys("selected_"+k for row in items for k in row.get("selected",{})))
    writer.writerow(["data_mode",*fields])
    for row in items:
        selected=row.get("selected",{});row={**row,**{"selected_"+k:v for k,v in selected.items()}}
        def cell(v):
            if v is None:return ""
            # Decimal/int monetary values are safe numeric; untrusted text can be a formula.
            if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@","\t","\r")):return "'"+v
            return v
        writer.writerow(["FICTIONAL_NOT_READY",*(cell(row.get(k)) for k in fields)])
    return buf.getvalue()
