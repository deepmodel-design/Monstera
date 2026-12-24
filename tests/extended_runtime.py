"""Optional extended end-to-end fixture QA; never contacts real data or brokers.

Usage: PYTHONPATH=. python tests/extended_runtime.py --state-dir runtime/extended-qa --sessions 40
The target directory must be empty for a new test. Use --audit-only to
independently reconcile an already completed fixture league.
"""
from argparse import ArgumentParser
from collections import Counter
from datetime import datetime,timedelta
from decimal import Decimal as D
from pathlib import Path
import json,time
from monstera.runner import League,PROFILES,ACTIVE,CAPITAL,config,DELAY
from monstera.journal import Journal

def audit(league,n):
    s=league.status()
    assert s["completed"]==n and s["readiness"]=="NOT_READY" and s["paper_requirement_met"] is False
    records={p:league._profile_records(p)[0] for p in PROFILES}
    report={}
    for i in range(n):
        assert len({records[p][i]["raw_hash"] for p in PROFILES})==1
    for p in PROFILES:
        recs=records[p];assert len(recs)==n
        assert [r["cycle"] for r in recs]==list(range(1,n+1))
        j=Journal(league._profile_path(p))
        try:assert j.verify()
        finally:j.close()
        cash=league.capital;fees=D(0);taxes=D(0)
        ideas={};open_pos={};entered=set();exited=set();counts=Counter();events=Counter();scans=0
        for rec in recs:
            r=rec["result"]
            assert D(r["nav"])>=0
            for scan in r["scans"]:
                scans+=1;assert scan["profile"]==p and all(e["profile"]==p for e in scan["events"])
                assert [e["seq"] for e in scan["events"]]==list(range(1,len(scan["events"])+1))
                events.update(e["status"] for e in scan["events"])
                if scan["idea"] and scan["result"]:
                    ideas[scan["result"]["idea_id"]]=(scan["idea"]["idea"],scan["result"])
            last=None
            for e in r["events"]:
                at=datetime.fromisoformat(e["at"])
                assert last is None or at>=last
                last=at;kind=e["kind"];counts[kind]+=1
                if kind=="paper_entry":
                    id=e["idea_id"];i=e["isin"];q=e["qty"];price=D(e["price"]);fee=D(e["fee"])
                    idea,res=ideas[id]
                    assert res["disposition"]=="RESEARCH_ONLY" and res["readiness"]=="NOT_READY"
                    assert id not in entered and i not in open_pos and type(q)==int and 0<q<=res["quantity"]
                    assert datetime.fromisoformat(idea["generated_at"])+DELAY<at<datetime.fromisoformat(idea["expires_at"])
                    assert D(idea["entry_low"])<=price<=D(idea["entry_high"])
                    assert e["horizon"]==idea["horizon"]
                    assert price*q<D("80000000")*D(".01")
                    cash-=price*q+fee;fees+=fee
                    entered.add(id);open_pos[i]=(id,q,price,fee,e["horizon"])
                    assert len(open_pos)<=config().profile(p).limits.max_positions and cash>=0
                elif kind=="paper_exit":
                    i=e["isin"];id=e["idea_id"];q=e["qty"];price=D(e["price"]);fee=D(e["fee"]);tax=D(e["tax"])
                    prev=open_pos.pop(i)
                    assert prev[:2]==(id,q) and prev[4]==e["horizon"] and id not in exited
                    calc=price*q-fee-prev[2]*q-prev[3]-tax
                    assert calc==D(e["pnl"])
                    cash+=price*q-fee-tax;fees+=fee;taxes+=tax;exited.add(id)
                    assert cash>=0
            if p!="vidura":
                b=r["state"];ps=b["positions"]
                assert cash==D(b["cash"]) and fees==D(b["fees"]) and taxes==D(b["taxes"])
                assert set(ps)==set(open_pos)
                assert all(v["qty"]==open_pos[i][1] and v["horizon"]==open_pos[i][4] and v["idea_id"]==open_pos[i][0] for i,v in ps.items())
                assert all(v["horizon"]!="intraday" for v in ps.values())
                nav=cash+sum(D(b["marks"][i])*v["qty"] for i,v in ps.items())
                assert nav==D(r["nav"])
                assert b["trades"]==len(exited)
        report[p]={"cycles":n,"scans":scans,"workflow_events":sum(events.values()),"workflow_status_counts":dict(events),"entries":len(entered),"exits":len(exited),"open_positions":len(open_pos),"event_counts":dict(counts)}
    assert League(league.root).status()["profiles"]==s["profiles"]
    return {"notice":"Synthetic fixture QA, not investment results or real prospective validation.","completed":n,
      "accounting_reconciled":True,"same_raw_hash":True,"journal_integrity":True,"entry_delays_expiry_bands_caps_verified":True,
      "profile_summary":report,"profiles":s["profiles"],"real_paper_requirement_met":False}

def main():
    p=ArgumentParser();p.add_argument("--state-dir",required=True);p.add_argument("--sessions",type=int,default=40);p.add_argument("--audit-only",action="store_true");p.add_argument("--capital",help="virtual INR for new test, default 50000000");a=p.parse_args()
    if not 2<=a.sessions<=120:raise ValueError("2–120 fixture sessions only")
    root=Path(a.state_dir)
    if not a.audit_only and root.exists() and any(root.iterdir()):raise ValueError("new run requires an empty state directory")
    l=League(root,a.capital);start=time.monotonic();fault=False;paused=False
    if not a.audit_only:
        for i in range(1,a.sessions+1):
            if i==12:
                try:l.tick(fail_after=2)
                except RuntimeError as e:
                    if "QA interruption" not in str(e):raise
                    assert l.status()["completed"]==11 and l.status()["partial_cycle"]==12
                    saved=l._profile_records("bheema")[0][-1]
                    l=League(root);assert l.tick()["completed"]==12
                    assert l._profile_records("bheema")[0][-1]==saved;fault=True
                else:raise AssertionError("expected fault")
            else:assert l.tick()["completed"]==i
            if i==20:
                l.set_control({"paused":True})
                assert l.tick()["status"]=="paused" and l.status()["completed"]==20
                l.set_control({"paused":False});paused=True
            if i%5==0 or i==1:print("Fixture sessions completed:",i,flush=True)
    result=audit(l,a.sessions)
    result.update({"elapsed_seconds":round(time.monotonic()-start,2),"fault_recovery_exercised":fault,"pause_resume_exercised":paused,"audit_only":a.audit_only})
    (root/"independent_audit.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k!="profiles"},indent=2))
if __name__=="__main__":main()
