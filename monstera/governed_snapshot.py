"""Private loopback snapshot of a sealed governed fixture. No source writes.

Validate on private temporary copies of the exact allowlisted journals,
then export only narrow read-only derived fields. Never read arbitrary
directories recursively or expose raw journal records/model/evidence hashes.
"""
from pathlib import Path
import hashlib, tempfile, shutil, os, sqlite3, threading
from http.server import ThreadingHTTPServer
from . import governed_report as governed, governed_view as view
from .contracts import digest
from .forecast_worker import ForecastSnapshotHandler
from .forecast_research import ACTIVE
from .private_worker import checked_token,env_token

FILES=("governed-report.sqlite3","budget/budget-governor.sqlite3","budget/upstream/fresh-risk.sqlite3")
MAX_FILE=64*1024*1024


def regular_path(p,isdir=False):
    if p.is_symlink() or getattr(os,"isjunction",lambda x:False)(p):raise ValueError("linked report state")
    if p.exists() and not (p.is_dir() if isdir else p.is_file()):raise ValueError("unexpected report state type")
    return p


def inventory(root):
    root=Path(root).absolute()
    if ".." in root.parts:raise ValueError("parent traversal")
    for p in (*reversed(root.parents),root):regular_path(p,True)
    if not root.exists() or not any(root.iterdir()):return None
    for rel,expected in (("",{"governed-report.sqlite3","governed-report.lock","budget"}),("budget",{"budget-governor.sqlite3","budget-governor.lock","upstream"}),
                         ("budget/upstream",{"fresh-risk.sqlite3","fresh-risk.lock"})):
        parent=regular_path(root/rel,True)
        if not parent.is_dir() or {p.name for p in parent.iterdir()}!=expected:
            raise ValueError("missing/incomplete or foreign fixture journal")
        for name in expected:
            if name.endswith(".lock"):
                lock=regular_path(parent/name)
                if lock.stat().st_size!=1 or lock.read_bytes()!=b"0":raise ValueError("foreign lock marker")
    result={}
    for n in FILES:
        p=regular_path(root/n)
        if not p.is_file() or not 0<p.stat().st_size<=MAX_FILE:
            raise ValueError("missing or oversized fixture journal")
        with p.open("rb") as f:result[n]=hashlib.file_digest(f,"sha256").hexdigest()
    return result


def project(result):
    r=result["report"]
    if r["schema"]!=governed.SCHEMA or r["actual_data"] is not False or r["promotion_allowed"] is not False or r["actual_transport"] is not False or r["preview_allowed"] is not False or r["native_notice_count"]!=0:
        raise ValueError("invalid governed report")
    by={x["profile"]:x for x in r["profile_decisions"]}
    if len(by)!=len(r["profile_decisions"]) or set(by)!=set(ACTIVE):raise ValueError("unexpected governed roster")
    data={**view.BASE,"availability":"verified_fixture","fixture_asof":r["native_restart_guard"]["asof"],
        "report_digest":digest(r),"required_role_work":r["required_role_work"],"valid_role_work":r["valid_role_work"],
        "missing_role_work":r["missing_required_role_work"],"coverage_complete":r["coverage_complete"],
        "budget_quarantined":r["budget_quarantined"],"fixture_usage_uncertain":r["fixture_usage_uncertain_or_overcap"],
        "native_notices":r["native_notice_count"],"actual_ai_calls":r["actual_ai_calls"],"actual_bill":r["actual_bill"],
        "shared_resources":r["shared_fixture_resources"],
        "profiles":[{"profile":p,"horizon":by[p]["horizon"],"status":by[p]["status"],"role_outcome":by[p]["role_outcome"],
            "coverage":[{k:w[k] for k in ("stage","meter_status","meter_reason","role_valid","role_issue")} for w in by[p]["work_coverage"]],
            "vetoes":by[p]["vetoes"],"resources":by[p]["fixture_resources"]} for p in ACTIVE],
        "unavailable_horizons":[{k:x[k] for k in ("profile","horizon")} for x in r["other_horizons"]]}
    return view.validate(data)


class Worker:
    def __init__(self,root,budget_variant="complete",review_variant="agree",upstream_variant="complete",restart_variant="restart-before-issue"):
        self.root=Path(root).absolute();self.variants=(budget_variant,review_variant,upstream_variant,restart_variant)
        self.cached=None;self.fingerprint=None;self.lock=threading.Lock()
    def snapshot(self):
        with self.lock:return self._snapshot()
    def _snapshot(self):
        fingerprint=inventory(self.root)
        if fingerprint is None:
            self.cached=None;self.fingerprint=None
            return {**view.BASE,"availability":"not_started"}
        if self.cached is not None and self.fingerprint==fingerprint:return self.cached
        self.cached=None;self.fingerprint=None
        # Copy exact files to an isolated temporary directory; verify source
        # inventory again before use. No source DB is opened or lock written.
        with tempfile.TemporaryDirectory(prefix="monstera-governed-view-") as temp:
            temp=Path(temp)
            for n in FILES:
                dst=temp/n;dst.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(self.root/n,dst)
                with dst.open("rb") as f:
                    if hashlib.file_digest(f,"sha256").hexdigest()!=fingerprint[n]:raise ValueError("source changed during copy")
            if inventory(self.root)!=fingerprint:raise ValueError("source changed during verification")
            result=governed.run(temp,"status",*self.variants)
            data=project(result)
        if inventory(self.root)!=fingerprint:raise ValueError("source changed after verification")
        self.cached=data;self.fingerprint=fingerprint
        return data


class GovernedServer(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,root,token,port=8796,**variants):
        self.worker=Worker(root,**variants);self.token=checked_token(token)
        # Pre-verify any complete fixture before the HTTP listener opens; the
        # handler checks inventory again on each GET and never returns stale
        # cached values after a source change/incomplete state.
        try:self.worker.snapshot()
        except (ValueError,OSError,KeyError,TypeError,ArithmeticError,sqlite3.Error):pass
        super().__init__(("127.0.0.1",port),ForecastSnapshotHandler)
        self.expected_host=f"127.0.0.1:{self.server_port}"


def serve_snapshot(root,port,**variants):
    with GovernedServer(root,env_token(),port,**variants) as server:
        print(f"Governed fixture snapshot on http://{server.expected_host} (read-only loopback)",flush=True)
        server.serve_forever()
