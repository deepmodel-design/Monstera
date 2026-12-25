import argparse,json
from .terminal import private_console
from .contracts import canonical
from .profiles import load_config
from .demo import run
from .journal import Journal
def main():
    p=argparse.ArgumentParser(description="Monstera development: offline quantitative research laboratory")
    s=p.add_subparsers(dest="command",required=True)
    c=s.add_parser("check-config");c.add_argument("path")
    d=s.add_parser("demo");d.add_argument("--state-dir")
    s.add_parser("universe-demo")
    s.add_parser("agents-demo")
    s.add_parser("validation-demo")
    league=s.add_parser("paper-runner");league.add_argument("--state-dir",default="runtime/dashboard/league");league.add_argument("--interval-seconds",type=int,default=1800);league.add_argument("--capital",help="whole INR virtual only, new league (default 50000000)");league.add_argument("--once",action="store_true");league.add_argument("--max-cycles",type=int)
    status=s.add_parser("paper-status");status.add_argument("--state-dir",default="runtime/dashboard/league")
    ctl=s.add_parser("paper-control");ctl.add_argument("--state-dir",default="runtime/dashboard/league");ctl.add_argument("action",choices=("pause","resume","disable","enable","review"));ctl.add_argument("--horizon");ctl.add_argument("--profile");ctl.add_argument("--reference")
    lab=s.add_parser("strategy-lab");lab.add_argument("--state-dir",default="runtime/dashboard/strategy-lab");lab.add_argument("--profile",choices=("bheema","arjuna","bhisma","yudhishtir"),required=True);lab.add_argument("--horizon",choices=("intraday","swing","short_term","long_term"),default="swing");lab.add_argument("--generation",type=int,default=1)
    lc=s.add_parser("strategy-cycle");lc.add_argument("--state-dir",default="runtime/dashboard/strategy-lab");lc.add_argument("--limit",type=int,default=4);lc.add_argument("--max-generation",type=int,default=2)
    ls=s.add_parser("strategy-status");ls.add_argument("--state-dir",default="runtime/dashboard/strategy-lab");ls.add_argument("--profile",choices=("bheema","arjuna","bhisma","yudhishtir"),required=True)
    fun=s.add_parser("funnel-status");fun.add_argument("--state-dir",default="runtime/dashboard/league");fun.add_argument("--profile",choices=("bheema","arjuna","bhisma","yudhishtir"),required=True);fun.add_argument("--cycle",default="latest")
    mis=s.add_parser("mis");mis.add_argument("--state-dir",default="runtime/dashboard/league");mis.add_argument("--profile",choices=("bheema","arjuna","bhisma","yudhishtir","vidura"),required=True);mis.add_argument("--start",type=int,default=1);mis.add_argument("--end",type=int);mis.add_argument("--horizon",default="all");mis.add_argument("--sector",default="all");mis.add_argument("--model",default="all");mis.add_argument("--from-date");mis.add_argument("--to-date");mis.add_argument("--csv",choices=("daily","trades","breakdown","positions"))
    worker=s.add_parser("private-worker");worker.add_argument("--state-dir",default="runtime/private-lab");worker.add_argument("--cycles",type=int,default=1);worker.add_argument("--capital");worker.add_argument("--kind",choices=("paper","research"),default="paper")
    snap=s.add_parser("private-snapshot");snap.add_argument("--state-dir",default="runtime/private-lab");snap.add_argument("--port",type=int,default=8766)
    viewer=s.add_parser("private-viewer");viewer.add_argument("--origin",default="http://127.0.0.1:8766");viewer.add_argument("--port",type=int,default=8767);viewer.add_argument("--open",action="store_true")
    f=s.add_parser("forecast-fixture");f.add_argument("--state-dir",required=True)
    fs=s.add_parser("forecast-status");fs.add_argument("--state-dir",required=True);fs.add_argument("--profile",choices=("bheema","arjuna","bhisma","yudhishtir","vidura"),required=True)
    fw=s.add_parser("forecast-worker");fw.add_argument("--state-dir",required=True);fw.add_argument("--phase",choices=("freeze","mature"),required=True)
    fp=s.add_parser("forecast-snapshot");fp.add_argument("--state-dir",required=True);fp.add_argument("--port",type=int,default=8776)
    fv=s.add_parser("forecast-viewer");fv.add_argument("--origin",default="http://127.0.0.1:8776");fv.add_argument("--port",type=int,default=8777);fv.add_argument("--open",action="store_true")
    rs=s.add_parser("research-snapshot");rs.add_argument("--state-dir",required=True);rs.add_argument("--port",type=int,default=8786)
    rv=s.add_parser("research-viewer");rv.add_argument("--origin",default="http://127.0.0.1:8786");rv.add_argument("--port",type=int,default=8787);rv.add_argument("--open",action="store_true")
    gs=s.add_parser("governed-snapshot");gs.add_argument("--state-dir",required=True);gs.add_argument("--port",type=int,default=8796)
    gs.add_argument("--budget-variant",default="complete");gs.add_argument("--review-variant",default="agree");gs.add_argument("--upstream-variant",default="complete");gs.add_argument("--restart-variant",default="restart-before-issue")
    gv=s.add_parser("governed-viewer");gv.add_argument("--origin",default="http://127.0.0.1:8796");gv.add_argument("--port",type=int,default=8797);gv.add_argument("--open",action="store_true")
    fr=s.add_parser("forecast-research");fr.add_argument("--state-dir",required=True);fr.add_argument("--targets",type=int,default=3)
    ma=s.add_parser("missed-alerts");ma.add_argument("--state-dir",required=True);ma.add_argument("--phase",choices=("audit","status"),default="audit");ma.add_argument("--variant",choices=("complete","missing-acceptance","late-receipt","foreign-receipt","stale-review","duplicate-replay"),default="complete")
    dg=s.add_parser("deterioration");dg.add_argument("--state-dir",required=True);dg.add_argument("--phase",choices=("audit","status"),default="audit");dg.add_argument("--variant",choices=("complete","missing-context","missing-minute","missing-label","late-label","foreign-label"),default="complete")
    tc=s.add_parser("trailing-capacity");tc.add_argument("--state-dir",required=True);tc.add_argument("--phase",choices=("audit","status"),default="audit")
    ps=s.add_parser("path-stress");ps.add_argument("--state-dir",required=True);ps.add_argument("--phase",choices=("audit","status"),default="audit");ps.add_argument("--variant",choices=("complete","missing-context","missing-minute","missing-label","late-label","foreign-label","path-gap","prefix-rewrite"),default="complete")
    cg=s.add_parser("calibration-gate");cg.add_argument("--state-dir",required=True);cg.add_argument("--phase",choices=("audit","status"),default="audit");cg.add_argument("--variant",choices=("complete","missing-context","missing-minute","missing-label","late-label","foreign-label"),default="complete")
    cc=s.add_parser("candidate-contract");cc.add_argument("--state-dir",required=True);cc.add_argument("--phase",choices=("audit","status"),default="audit");cc.add_argument("--variant",choices=("complete","missing-benchmark","late-benchmark","volatile","context-missing","late-review"),default="complete")
    fold=s.add_parser("intraday-composed-fold");fold.add_argument("--state-dir",required=True);fold.add_argument("--phase",choices=("audit","status"),default="audit");fold.add_argument("--variant",choices=("complete","missing-minute","missing-context"),default="complete")
    ha=s.add_parser("historical-feasibility");ha.add_argument("--state-dir",required=True);ha.add_argument("--phase",choices=("audit","status"),default="audit")
    ex=s.add_parser("experiment-fixture");ex.add_argument("--state-dir",required=True);ex.add_argument("--phase",choices=("freeze","review","mature","status"),required=True);ex.add_argument("--variant",choices=("complete","faults","native-complete","native-gap","native-calendar-gap","context-complete","context-empty","context-missing","context-conflict","context-late","context-withdrawn"),default="complete")
    rev=s.add_parser("review-fixture");rev.add_argument("--state-dir",required=True);rev.add_argument("--targets",type=int,default=3)
    revs=s.add_parser("review-status");revs.add_argument("--state-dir",required=True)
    cat=s.add_parser("strategy-catalog-fixture");cat.add_argument("--state-dir",required=True)
    cs=s.add_parser("strategy-catalog-status");cs.add_argument("--state-dir",required=True);cs.add_argument("--details",action="store_true")
    tr=s.add_parser("trader-risk-fixture");tr.add_argument("--state-dir",required=True)
    ts=s.add_parser("trader-risk-status");ts.add_argument("--state-dir",required=True)
    cr=s.add_parser("central-risk-fixture");cr.add_argument("--state-dir",required=True)
    al=s.add_parser("allocation-fixture");al.add_argument("--state-dir",required=True)
    sc=s.add_parser("scaling-fixture");sc.add_argument("--state-dir",required=True)
    rr=s.add_parser("reconciliation-fixture");rr.add_argument("--state-dir",required=True)
    rrstatus=s.add_parser("reconciliation-status");rrstatus.add_argument("--state-dir",required=True)
    ri=s.add_parser("integrated-fixture");ri.add_argument("--state-dir",required=True)
    bd=s.add_parser("fixture-backup-demo");bd.add_argument("--state-dir",required=True)
    bc=s.add_parser("fixture-backup-create");bc.add_argument("--state-dir",required=True);bc.add_argument("--destination",required=True);bc.add_argument("--fixture-id",required=True)
    dy=s.add_parser("fixture-backup-daily");dy.add_argument("--state-dir",required=True);dy.add_argument("--destination",required=True);dy.add_argument("--fixture-id",required=True);dy.add_argument("--refresh-changed",action="store_true");dy.add_argument("--watch",action="store_true",help="foreground fictional daily session; stop with Ctrl-C")
    bp=s.add_parser("fixture-backup-preview");bp.add_argument("--backup",required=True);bp.add_argument("--fixture-id",required=True)
    br=s.add_parser("fixture-backup-restore");br.add_argument("--backup",required=True);br.add_argument("--destination",required=True);br.add_argument("--fixture-id",required=True)
    tv=s.add_parser("trader-viewer");tv.add_argument("--state-dir",required=True);tv.add_argument("--port",type=int,default=8790);tv.add_argument("--open",action="store_true");tv.add_argument("--backup");tv.add_argument("--fixture-id")
    s.add_parser("doctor")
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
    elif a.command=="paper-runner":
        from .runner import League
        w=League(a.state_dir,a.capital)
        if a.once:print(canonical(w.tick()))
        else:w.loop(a.interval_seconds,a.max_cycles)
    elif a.command=="paper-status":
        from .runner import League
        print(json.dumps(json.loads(canonical(League(a.state_dir).status())),indent=2))
    elif a.command=="paper-control":
        from .runner import League
        w=League(a.state_dir)
        if a.action=="review":w.review(a.profile,a.reference)
        elif a.action in ("pause","resume"):print(canonical(w.set_control({"paused":a.action=="pause"})))
        else:print(canonical(w.set_control({"horizon":a.horizon,"enabled":a.action=="enable"})))
    elif a.command=="strategy-lab":
        from .strategy_lab import run_fixture_lab
        from .contracts import Horizon
        print(json.dumps(json.loads(canonical(run_fixture_lab(a.state_dir,a.profile,Horizon(a.horizon),a.generation))),indent=2))
    elif a.command=="strategy-cycle":
        from .strategy_lab import run_fixture_cycle
        print(json.dumps(json.loads(canonical(run_fixture_cycle(a.state_dir,a.limit,a.max_generation))),indent=2))
    elif a.command=="strategy-status":
        from .strategy_lab import ProfileLab
        print(json.dumps(json.loads(canonical(ProfileLab(a.state_dir,a.profile).state())),indent=2))
    elif a.command=="funnel-status":
        from .runner import League
        from .reporting import get_funnel
        print(json.dumps(json.loads(canonical(get_funnel(League(a.state_dir),a.profile,a.cycle if a.cycle in ("latest","live") else int(a.cycle)))),indent=2))
    elif a.command=="mis":
        from .runner import League
        from .reporting import mis_report,mis_csv
        report=mis_report(League(a.state_dir),a.profile,a.start,a.end,a.horizon,a.sector,a.model,a.from_date,a.to_date)
        print(mis_csv(report,a.csv) if a.csv else json.dumps(json.loads(canonical(report)),indent=2))
    elif a.command=="private-worker":
        from .private_worker import Worker
        print(canonical(Worker(a.state_dir).run(a.cycles,a.capital,kind=a.kind)))
    elif a.command=="private-snapshot":
        from .private_worker import serve_snapshot
        serve_snapshot(a.state_dir,a.port)
    elif a.command=="private-viewer":
        from .private_worker import serve_viewer
        serve_viewer(a.origin,a.port,a.open)
    elif a.command in ("forecast-fixture","forecast-status"):
        from .forecast import fixture_demo,fixture_rights,ForecastJournal
        result=fixture_demo(a.state_dir) if a.command=="forecast-fixture" else ForecastJournal(a.state_dir,a.profile,fixture_rights()).summary()
        print(json.dumps(json.loads(canonical(result)),indent=2))
    elif a.command=="forecast-worker":
        from .forecast_worker import Worker
        print(canonical(Worker(a.state_dir).run(a.phase)))
    elif a.command=="forecast-snapshot":
        from .forecast_worker import serve_snapshot
        serve_snapshot(a.state_dir,a.port)
    elif a.command=="forecast-viewer":
        from .forecast_worker import serve_viewer
        serve_viewer(a.origin,a.port,a.open)
    elif a.command=="research-snapshot":
        from .research_viewer import serve_snapshot
        serve_snapshot(a.state_dir,a.port)
    elif a.command=="research-viewer":
        from .research_viewer import serve_viewer
        serve_viewer(a.origin,a.port,a.open)
    elif a.command=="governed-snapshot":
        from .governed_snapshot import serve_snapshot
        serve_snapshot(a.state_dir,a.port,budget_variant=a.budget_variant,review_variant=a.review_variant,upstream_variant=a.upstream_variant,restart_variant=a.restart_variant)
    elif a.command=="governed-viewer":
        from .governed_view import serve_viewer
        serve_viewer(a.origin,a.port,a.open)
    elif a.command=="forecast-research":
        from .forecast_research import run_fixture
        print(canonical(run_fixture(a.state_dir,a.targets)))
    elif a.command=="missed-alerts":
        from .missed_alerts import run as missed_alerts_run
        print(canonical(missed_alerts_run(a.state_dir,a.phase,a.variant)))
    elif a.command=="deterioration":
        from .deterioration import run as deterioration_run
        print(canonical(deterioration_run(a.state_dir,a.phase,a.variant)))
    elif a.command=="trailing-capacity":
        from .trailing_capacity import run as trailing_capacity
        print(canonical(trailing_capacity(a.state_dir,a.phase)))
    elif a.command=="path-stress":
        from .path_stress import run as path_stress
        print(canonical(path_stress(a.state_dir,a.phase,a.variant)))
    elif a.command=="calibration-gate":
        from .calibration_gate import run as calibration_gate
        print(canonical(calibration_gate(a.state_dir,a.phase,a.variant)))
    elif a.command=="candidate-contract":
        from .candidate_contract import run as candidate_contract
        print(canonical(candidate_contract(a.state_dir,a.phase,a.variant)))
    elif a.command=="intraday-composed-fold":
        from .intraday_fold import run as intraday_fold
        print(canonical(intraday_fold(a.state_dir,a.phase,a.variant)))
    elif a.command=="historical-feasibility":
        from .historical_feasibility import run as history_audit
        print(canonical(history_audit(a.state_dir,a.phase)))
    elif a.command=="experiment-fixture":
        from .experiment_registry import Experiment
        print(canonical(Experiment(a.state_dir).run(a.phase,a.variant)))
    elif a.command in ("review-fixture","review-status"):
        from .review_protocol import Cycle,run_fixture as review_fixture
        print(canonical(review_fixture(a.state_dir,a.targets) if a.command=="review-fixture" else Cycle(a.state_dir).state().summary()))
    elif a.command=="strategy-catalog-fixture":
        from .strategy_catalog import run_fixture as catalog_fixture
        print(canonical(catalog_fixture(a.state_dir)))
    elif a.command=="strategy-catalog-status":
        from .strategy_catalog import Catalog
        print(canonical(Catalog(a.state_dir).status(a.details)))
    elif a.command=="trader-risk-fixture":
        from .trader_risk import run_fixture as risk_fixture
        print(canonical(risk_fixture(a.state_dir)))
    elif a.command=="trader-risk-status":
        from .trader_risk import ProfileRegistry
        print(canonical(ProfileRegistry(a.state_dir).status()))
    elif a.command=="central-risk-fixture":
        from .central_risk import run_fixture as central_fixture
        print(canonical(central_fixture(a.state_dir)))
    elif a.command=="allocation-fixture":
        from .allocation import run_fixture as allocation_fixture
        print(canonical(allocation_fixture(a.state_dir)))
    elif a.command=="scaling-fixture":
        from .scaling import run_fixture as scaling_fixture
        print(canonical(scaling_fixture(a.state_dir)))
    elif a.command=="reconciliation-fixture":
        from .reconciliation import run_fixture as reconciliation_fixture
        print(canonical(reconciliation_fixture(a.state_dir)))
    elif a.command=="reconciliation-status":
        from .reconciliation import Ledger
        print(canonical(Ledger(a.state_dir).status()))
    elif a.command=="integrated-fixture":
        from .reconciliation import integrated_fixture
        print(canonical(integrated_fixture(a.state_dir)))
    elif a.command=="fixture-backup-demo":
        from .fixture_backup import run_fixture
        print(canonical(run_fixture(a.state_dir)))
    elif a.command in ("fixture-backup-create","fixture-backup-daily","fixture-backup-preview","fixture-backup-restore"):
        import sys,getpass,warnings
        from .fixture_backup import backup,preview_backup,restore,watch_daily
        if a.command=="fixture-backup-daily" and a.watch and a.refresh_changed:raise SystemExit("Use --refresh-changed for an explicit one-shot refresh, not --watch")
        if not private_console():raise SystemExit("Interactive private recovery secret required; no piped secret or command-line password")
        def recovery_prompt(prompt):
            with warnings.catch_warnings():
                warnings.simplefilter("error",getpass.GetPassWarning)
                return getpass.getpass(prompt).encode()
        secret=recovery_prompt("Fixture recovery secret (at least 16 bytes): ")
        if a.command in ("fixture-backup-create","fixture-backup-daily"):
            if secret!=recovery_prompt("Confirm recovery secret: "):raise SystemExit("Recovery secrets differ")
            if a.command=="fixture-backup-daily" and a.watch:
                try:watch_daily(a.state_dir,a.destination,secret,a.fixture_id,lambda r:print(canonical(r),flush=True))
                except KeyboardInterrupt:pass
                finally:del secret
                return
            result=backup(a.state_dir,a.destination,secret,a.fixture_id,daily=a.command=="fixture-backup-daily",refresh_changed=getattr(a,"refresh_changed",False))
        elif a.command=="fixture-backup-preview":result=preview_backup(a.backup,secret,a.fixture_id)
        else:result=restore(a.backup,a.destination,secret,a.fixture_id)
        print(canonical(result))
    elif a.command=="trader-viewer":
        from .trader_viewer import serve,VerifiedBackup
        backup=None
        if bool(a.backup)!=bool(a.fixture_id):raise SystemExit("Supply both backup and fixture identity")
        if a.backup:
            import sys,getpass,warnings
            if not private_console():raise SystemExit("Private interactive recovery secret required")
            with warnings.catch_warnings():
                warnings.simplefilter("error",getpass.GetPassWarning)
                secret=getpass.getpass("Fixture recovery secret: ").encode()
            backup=VerifiedBackup(a.backup,secret,a.fixture_id)
            del secret
        serve(a.state_dir,a.port,a.open,backup)
    elif a.command=="doctor":
        from .provider import integration_readiness
        from pathlib import Path
        import sys
        root=Path(__file__).resolve().parent
        print(json.dumps({"python":sys.version.split()[0],"files":{p:(root/p).is_file() for p in ("web/index.html","web/style.css","web/app.js","runner.py","provider.py")},"readiness":integration_readiness()},indent=2))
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
