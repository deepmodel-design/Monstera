"""Optional complete fictional lab verification; no actual exchange data.
PYTHONPATH=. python tests/strategy_lab_matrix.py --state-dir runtime/lab-matrix
"""
from argparse import ArgumentParser
from pathlib import Path
from time import monotonic
from monstera.contracts import Horizon, canonical
from monstera.strategy_lab import ProfileLab, run_fixture_cycle, run_fixture_lab, ACTIVE
from monstera.journal import Journal

def main():
    p=ArgumentParser();p.add_argument("--state-dir",required=True);a=p.parse_args()
    root=Path(a.state_dir)
    if root.exists() and any(root.iterdir()):raise ValueError("use a new folder for full QA")
    root.mkdir(parents=True,exist_ok=True)
    start=monotonic();matrix=[]
    # Four bounded coordinator calls, all four rivals and all four horizons.
    for i in range(4):
        result=run_fixture_cycle(root,limit=4,max_generation=1)
        assert len(result["batches"])==4
        for b in result["batches"]:
            p,h=b["profile"],b["horizon"];r=ProfileLab(root,p).state()["completed"][b["batch_id"]]
            assert not r["actual_data"] and not r["selection"]["operational_model_replaced"]
            row={"profile":p,"horizon":h,"generation":1,"cards":len(r["results"]),"folds":sum(len(x["folds"]) for x in r["results"]),"rejected":sum(d["status"]=="REJECTED" for d in r["selection"]["decisions"]),"promoted":0}
            matrix.append(row);print(canonical(row),flush=True)
    assert run_fixture_cycle(root,limit=4,max_generation=1)["status"]=="fixture_exhausted"
    # Four independent refinement rounds, on new chronological windows.
    for p in ACTIVE:
        r=run_fixture_lab(root,p,Horizon.SWING,2)
        assert not r["actual_data"] and not r["selection"]["operational_model_replaced"]
        assert r["selection"]["fresh_confirmation_required"]
        lab=ProfileLab(root,p);st=lab.state();assert len(st["completed"])==5 and st["graveyard"]
        assert run_fixture_lab(root,p,Horizon.SWING,2)==r
        j=Journal(lab.path)
        try:assert j.verify()
        finally:j.close()
        row={"profile":p,"horizon":"swing","generation":2,"cards":len(r["results"]),"folds":sum(len(x["folds"]) for x in r["results"]),"rejected":sum(d["status"]=="REJECTED" for d in r["selection"]["decisions"]),"promoted":0}
        matrix.append(row);print(canonical(row),flush=True)
    out={"notice":"Synthetic data only, not strategy profitability","batches":len(matrix),"candidate_evaluations":sum(x["cards"] for x in matrix),"holdout_replays":sum(x["folds"] for x in matrix),"stress_replays":sum(x["folds"] for x in matrix),"rejected_challengers":sum(x["rejected"] for x in matrix),"operational_promotions":0,
         "elapsed_seconds":round(monotonic()-start,2),"matrix":matrix}
    (root/"matrix.json").write_text(canonical(out)+"\n",encoding="utf-8")
    print(canonical({k:v for k,v in out.items() if k!="matrix"}),flush=True)
if __name__=="__main__":main()
