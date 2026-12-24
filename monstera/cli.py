import argparse,json
from .contracts import canonical
from .profiles import load_config
from .demo import run
from .journal import Journal
def main():
    p=argparse.ArgumentParser(description="Monstera v2 Modules 1–6: offline research foundation")
    s=p.add_subparsers(dest="command",required=True)
    c=s.add_parser("check-config");c.add_argument("path")
    d=s.add_parser("demo");d.add_argument("--state-dir")
    s.add_parser("universe-demo")
    s.add_parser("agents-demo")
    s.add_parser("validation-demo")
    dash=s.add_parser("dashboard");dash.add_argument("--state-dir",default="runtime/dashboard");dash.add_argument("--port",type=int,default=8765);dash.add_argument("--open",action="store_true")
    e=s.add_parser("evidence-demo");e.add_argument("--manifest",default="fixtures/point_in_time.json")
    v=s.add_parser("verify-journal");v.add_argument("path")
    a=p.parse_args()
    if a.command=="check-config":
        cfg=load_config(a.path)
        print(json.dumps(json.loads(canonical({"profiles":cfg.profiles,"virtual_capital":cfg.virtual_capital,"actual_capital":cfg.actual_capital,"kill_switch":cfg.kill_switch,"limits_confirmed":cfg.limits_confirmed,"live_alerts":False,"stage":"NOT_READY"})),indent=2))
    elif a.command=="demo":print(json.dumps(json.loads(canonical(run(a.state_dir))),indent=2))
    elif a.command=="universe-demo":
        from .universe_demo import run as universe_run
        print(json.dumps(json.loads(canonical(universe_run())),indent=2))
    elif a.command=="dashboard":
        from .dashboard import serve
        serve(a.state_dir,a.port,a.open)
    elif a.command=="validation-demo":
        from .validation_demo import run as validation_run
        print(json.dumps(json.loads(canonical(validation_run())),indent=2))
    elif a.command=="agents-demo":
        from .agents_demo import run as agents_run
        print(json.dumps(json.loads(canonical(agents_run())),indent=2))
    elif a.command=="evidence-demo":
        from .evidence_demo import run as evidence_run
        print(json.dumps(json.loads(canonical(evidence_run(a.manifest))),indent=2))
    elif a.command=="verify-journal":
        from pathlib import Path
        if not Path(a.path).is_file(): print("MISSING");return 1
        j=Journal(a.path)
        try:ok=j.verify()
        finally:j.close()
        print("VALID" if ok else "INVALID");return 0 if ok else 1
    return 0
if __name__=="__main__":raise SystemExit(main())
