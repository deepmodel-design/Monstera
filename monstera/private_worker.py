"""Bounded fictional Lab worker and read-only private viewer transport.

No market data adapters, credentials for brokers, actual ledger, order methods,
remote job submission, public listener, or real performance claims.
Loopback transport is an offline integration fixture, not hosted deployment.
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.parse import urlsplit
from uuid import uuid4
from html import escape
import json
import os
import re
import secrets
import webbrowser

from .contracts import canonical
from .dashboard import write_json, read_json
from .runner import League, lease, ACTIVE, PROFILES
from .reporting import get_funnel

SCHEMA = 1
MAX_BATCH = 12
MAX_BODY = 2_000_000
STALE_SECONDS = 90
PUBLIC_FIELDS = ("profile", "initial", "value", "net_return", "net_profit",
                 "max_drawdown", "trades", "fees", "taxes",
                 "profit_rank", "risk_adjusted_rank", "competition_status",
                 "stage", "pending")
TERMINAL = {"complete", "paused", "fixture_exhausted", "interrupted", "error"}


def now():
    return datetime.now(timezone.utc)


def age(value, reference=None):
    return max(0, ((reference or now()) - datetime.fromisoformat(value)).total_seconds())


def checked_token(token):
    if not isinstance(token, str) or len(token) < 32 or len(token) > 256 or not token.isascii() or not token.isprintable() or any(c.isspace() for c in token):
        raise ValueError("Provide an independently generated private token of at least 32 characters.")
    return token


def stamp_job(state, **fields):
    return {**state, **fields, "updated_at": now().isoformat()}


class Worker:
    """Single writer and append-preserving bounded jobs in a dedicated new root."""
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.jobs = self.root / "jobs"
        self.jobs.mkdir(exist_ok=True)
        self.snapshot_path = self.root / "snapshot.json"

    def _job_path(self, job):
        if not isinstance(job.get("id"), str) or not re.fullmatch(r"[0-9a-f]{32}", job["id"]):
            raise ValueError("Invalid private job identity.")
        return self.jobs / (job["id"] + ".json")

    def _write_job(self, job):
        write_json(self._job_path(job), job)

    def _recover(self):
        for path in sorted(self.jobs.glob("*.json")):
            job = read_json(path)
            if path != self._job_path(job):
                raise ValueError("Private job identity mismatch.")
            if job.get("status") in {"queued", "running"}:
                self._write_job(stamp_job(job, status="interrupted",
                                          reason="Previous worker stopped; committed league history is preserved."))
        # League itself recovers partial profile commits; never synthesize a replacement fill.

    def _publish(self, league, job):
        status = league.status()
        if status["actual_data"] is not False or status["readiness"] != "NOT_READY":
            raise ValueError("Only synthetic, non-ready league snapshots may be published.")
        rows = [{k: row.get(k) for k in PUBLIC_FIELDS} for row in status["profiles"]]
        if tuple(row["profile"] for row in rows) != PROFILES:
            raise ValueError("Unexpected profile projection.")
        # Export only outcome summaries, not raw bars, strategy code, private books,
        # actual ledgers, account records, paths, provider credentials or arbitrary errors.
        funnels = []
        if status["completed"]:
            for p in ACTIVE:
                f = get_funnel(league, p, "latest")
                if not f["committed"] or f["cycle"] != status["completed"] or f["actual_market"] is not False:
                    raise ValueError("Unbound workflow result.")
                funnels.append({"profile": p, "cycle": f["cycle"], "committed": True,
                                "gates": f["gates"],
                                "candidates": [{"symbol": c["symbol"], "horizon": c["horizon"],
                                                "state": c["state"],
                                                "events": [{"agent": e["agent"], "status": e["status"],
                                                            "seq": e["seq"]} for e in c["events"]]}
                                               for c in f["candidates"]]})
        # Only per-profile research outcome counts enter the viewer. No card rules,
        # weights, models, shared competitor learned state or raw evidence.
        from .strategy_lab import ProfileLab
        research = []
        for profile in ACTIVE:
            st = ProfileLab(self.root / "strategy-lab", profile).state()
            if st["actual_data"] is not False:
                raise ValueError("Nonfictional research cannot enter this transport.")
            research.append({"profile": profile, "registered_batches": len(st["plans"]),
                             "completed_batches": len(st["completed"]),
                             "rejected_or_failed": len(st["graveyard"]),
                             "candidate_versions": len(st["cards"])})
        projection = {"schema": SCHEMA, "mode": "FICTIONAL_FIXTURE", "actual_data": False,
                      "readiness": "NOT_READY", "paper_requirement_met": False,
                      "generated_at": now().isoformat(), "completed": status["completed"],
                      "partial_cycle": status["partial_cycle"], "virtual_capital": status["virtual_capital"],
                      "job": {k: job[k] for k in ("id", "kind", "status", "requested", "completed", "created_at", "updated_at")},
                      "profiles": rows, "funnels": funnels, "research": research,
                      "notice": "Fictional committed sessions only. Not broker data or real investment validation."}
        # Canonical size cap: a partial write cannot replace the previous complete snapshot.
        if len(canonical(projection).encode()) > MAX_BODY:
            raise ValueError("Projection exceeds bounded transport size.")
        write_json(self.snapshot_path, projection)

    def run(self, cycles=1, capital=None, fail_after=None, kind="paper"):
        if type(cycles) is not int or not 1 <= cycles <= MAX_BATCH:
            raise ValueError("Batch must contain 1–12 fictional sessions.")
        if kind not in ("paper", "research"):
            raise ValueError("Only fictional paper or research batches.")
        if kind == "research" and (capital is not None or fail_after is not None):
            raise ValueError("Research coordinator uses independent fixed fixture configuration.")
        with lease(self.root / "worker.lock"):
            self._recover()
            league = League(self.root / "league", capital)
            job = {"id": uuid4().hex, "kind": kind, "status": "queued", "requested": cycles,
                   "completed": 0, "created_at": now().isoformat(), "updated_at": now().isoformat()}
            self._write_job(job)
            try:
                job = stamp_job(job, status="running")
                self._write_job(job)
                self._publish(league, job)
                for _ in range(cycles):
                    if kind == "paper":
                        result = league.tick(fail_after=fail_after)
                        if result["status"] != "complete":
                            job = stamp_job(job, status=result["status"])
                            break
                    else:
                        from .strategy_lab import run_fixture_cycle
                        result = run_fixture_cycle(self.root / "strategy-lab", limit=1, max_generation=2)
                        if not result["batches"]:
                            job = stamp_job(job, status="fixture_exhausted")
                            break
                    job = stamp_job(job, completed=job["completed"] + 1)
                    self._write_job(job)
                    self._publish(league, job)
                else:
                    job = stamp_job(job, status="complete")
                self._write_job(job)
                self._publish(league, job)
                return job
            except BaseException:
                job = stamp_job(job, status="interrupted")
                self._write_job(job)
                # Preserve the last valid projection even if validation fails; do not expose exception details.
                try:
                    self._publish(league, job)
                except Exception:
                    pass
                raise

    def snapshot(self, reference=None):
        if not self.snapshot_path.is_file():
            return {"schema": SCHEMA, "mode": "FICTIONAL_FIXTURE", "actual_data": False,
                    "readiness": "NOT_READY", "paper_requirement_met": False,
                    "availability": "not_started", "profiles": [], "funnels": []}
        data = read_json(self.snapshot_path)
        if (data.get("schema") != SCHEMA or data.get("mode") != "FICTIONAL_FIXTURE"
                or data.get("actual_data") is not False or data.get("readiness") != "NOT_READY"
                or data.get("paper_requirement_met") is not False):
            raise ValueError("Invalid projection boundary.")
        if set(data) != {"schema", "mode", "actual_data", "readiness", "paper_requirement_met",
                         "generated_at", "completed", "partial_cycle", "virtual_capital", "job",
                         "profiles", "funnels", "research", "notice"}:
            raise ValueError("Unexpected snapshot fields.")
        if tuple(p.get("profile") for p in data["profiles"]) != PROFILES or any(set(p)!=set(PUBLIC_FIELDS) for p in data["profiles"]):
            raise ValueError("Invalid scoreboard projection.")
        if tuple(r.get("profile") for r in data["research"]) != ACTIVE or any(set(r)!={"profile","registered_batches","completed_batches","rejected_or_failed","candidate_versions"} for r in data["research"]):
            raise ValueError("Invalid research projection.")
        if set(data["job"]) != {"id","kind","status","requested","completed","created_at","updated_at"}:
            raise ValueError("Invalid public job summary.")
        if any(set(f)!={"profile","cycle","committed","gates","candidates"} for f in data["funnels"]):
            raise ValueError("Invalid public workflow summary.")
        for f in data["funnels"]:
            if f["profile"] not in ACTIVE or f["cycle"] != data["completed"] or f["committed"] is not True:
                raise ValueError("Uncommitted public workflow.")
            for c in f["candidates"]:
                if set(c)!={"symbol","horizon","state","events"} or any(set(e)!={"agent","status","seq"} for e in c["events"]):
                    raise ValueError("Unexpected workflow event detail.")
        data["age_seconds"] = round(age(data["generated_at"], reference), 1)
        data["availability"] = "stale" if data["age_seconds"] > STALE_SECONDS else "available"
        # Job file can indicate a recovered or interrupted operation more recently than the snapshot.
        job = data["job"]
        if job["status"] in {"queued", "running"} and data["availability"] == "stale":
            data["availability"] = "interrupted_or_stale"
        return data


class JSONHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"
    def log_message(self, *args):
        pass

    def send(self, status, payload, ctype="application/json; charset=utf-8", extra=None):
        body = canonical(payload).encode() if isinstance(payload, dict) else payload.encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        self.send(405, {"error": "Read-only transport."})
    do_PUT = do_POST
    do_PATCH = do_POST
    do_DELETE = do_POST
    do_OPTIONS = do_POST
    do_HEAD = do_POST


class SnapshotServer(ThreadingHTTPServer):
    daemon_threads = True
    def __init__(self, root, token, port=8766):
        self.worker = Worker(root)
        self.token = checked_token(token)
        super().__init__(("127.0.0.1", port), SnapshotHandler)
        self.expected_host = f"127.0.0.1:{self.server_port}"


class SnapshotHandler(JSONHandler):
    def do_GET(self):
        if self.headers.get("Host") != self.server.expected_host:
            return self.send(403, {"error": "Loopback endpoint required."})
        auth = self.headers.get("Authorization", "")
        if not secrets.compare_digest(auth.encode(), ("Bearer " + self.server.token).encode()):
            return self.send(401, {"error": "Authentication required."})
        if self.path not in {"/v1/snapshot", "/v1/health"}:
            return self.send(404, {"error": "Unknown read-only endpoint."})
        try:
            data = self.server.worker.snapshot()
            if self.path == "/v1/health":
                data = {k: data.get(k) for k in ("schema", "mode", "actual_data", "readiness",
                                                 "availability", "age_seconds", "completed", "generated_at")}
            self.send(200, data)
        except (OSError, ValueError, KeyError, TypeError):
            self.send(503, {"error": "Verified snapshot unavailable."})


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class SnapshotClient:
    """Only explicit loopback tunnel endpoint; disallow redirects/proxies and arbitrary hosts."""
    def __init__(self, origin, token):
        u = urlsplit(origin)
        try:
            port = u.port
        except ValueError:
            port = None
        if u.scheme != "http" or u.netloc != f"127.0.0.1:{port}" or not port or u.path not in ("", "/") or u.query or u.fragment:
            raise ValueError("Use an explicit 127.0.0.1 tunnel endpoint with port.")
        self.origin = f"http://127.0.0.1:{port}"
        self.token = checked_token(token)
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def fetch(self):
        req = Request(self.origin + "/v1/snapshot", headers={"Authorization": "Bearer " + self.token})
        with self.opener.open(req, timeout=5) as response:
            raw = response.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            raise ValueError("Snapshot size limit exceeded.")
        data = json.loads(raw)
        if data.get("schema") != SCHEMA or data.get("mode") != "FICTIONAL_FIXTURE" or data.get("actual_data") is not False or data.get("readiness") != "NOT_READY" or data.get("paper_requirement_met") is not False:
            raise ValueError("Invalid synthetic projection.")
        return data


def render_view(data=None):
    def e(v):
        return escape(str(v if v is not None else "—"))
    def amt(v):
        try:
            if v is None:return "—"
            d=Decimal(str(v))
            return e(format(d,",.2f")) if d.is_finite() else "—"
        except (InvalidOperation, ValueError):
            return "—"
    def pct(v):
        try:
            if v is None:return "—"
            d=Decimal(str(v))
            return e(format(d*100,".2f")+"%") if d.is_finite() else "—"
        except (InvalidOperation, ValueError):
            return "—"
    if data is None:
        details = '<p role="alert">Offline / unavailable. No new information shown. No trades or recommendations.</p>'
    else:
        details = f'<p>Availability: <strong>{e(data["availability"])}</strong> | Last generated: {e(data.get("generated_at"))} | Committed fictional sessions: {e(data.get("completed", 0))}</p>'
        if "job" in data:
            j=data["job"]
            details += f'<p>Last batch: {e(j["kind"])} | {e(j["status"])} | {e(j["completed"])} of {e(j["requested"])} completed</p>'
        details += '<table><thead><tr><th>Profile</th><th>Virtual NAV (INR)</th><th>Net profit (INR)</th><th>Max drawdown</th><th>Profit rank</th><th>Risk rank</th></tr></thead><tbody>'
        for p in data.get("profiles", ()):
            details += "<tr>" + "".join(f"<td>{v}</td>" for v in (e(p.get("profile")),amt(p.get("value")),amt(p.get("net_profit")),pct(p.get("max_drawdown")),e(p.get("profit_rank")),e(p.get("risk_adjusted_rank")))) + "</tr>"
        details += "</tbody></table>"
        details += '<h2>Independent research batches (fictional)</h2><table><thead><tr><th>Profile</th><th>Registered</th><th>Completed</th><th>Candidate versions</th><th>Graveyard records</th></tr></thead><tbody>'
        for research in data.get("research", ()):
            details += "<tr>" + "".join(f"<td>{e(research.get(k))}</td>" for k in ("profile", "registered_batches", "completed_batches", "candidate_versions", "rejected_or_failed")) + "</tr>"
        details += "</tbody></table>"
        for f in data.get("funnels", ()):
            details += f'<h2>{e(f["profile"])}: committed workflow #{e(f["cycle"])}</h2>'
            details += '<table><thead><tr><th>Stage</th><th>Candidate survivors</th><th>Pending</th></tr></thead><tbody>'
            for gate in f["gates"]:
                details += "<tr>" + "".join(f"<td>{e(gate.get(k))}</td>" for k in ("stage", "candidate_count", "pending")) + "</tr>"
            details += "</tbody></table>"
            for c in f.get("candidates", ()):
                details += f'<details><summary>{e(c["symbol"])} / {e(c["horizon"])}: {e(c["state"])} (recorded events)</summary><ol>'
                for event in c["events"]:
                    details += f'<li>{e(event["agent"])}: {e(event["status"])}</li>'
                details += "</ol></details>"
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Monstera Private Lab Viewer</title><style>body{font:16px system-ui;background:#f7faf7;color:#16372b;max-width:1080px;margin:28px auto;padding:0 18px}table{border-collapse:collapse;width:100%;margin-bottom:24px}th,td{text-align:left;border:1px solid #cadbd1;padding:8px}th{background:#e3efe5}p{line-height:1.5}@media(max-width:700px){table{display:block;overflow-x:auto;max-width:100%}body{margin:18px auto;box-sizing:border-box}}</style>'
            '<h1>Monstera Private Lab Viewer</h1><p><strong>FICTIONAL FIXTURE · NOT READY · READ ONLY</strong></p>'
            '<p>No live market data, broker connection, orders or investment validation. Refresh to fetch the latest verified published snapshot.</p>'
            + details + '</html>')


class ViewerServer(ThreadingHTTPServer):
    daemon_threads = True
    def __init__(self, client, port=8767):
        self.client = client
        self.session = secrets.token_urlsafe(32)
        super().__init__(("127.0.0.1", port), ViewerHandler)
        self.expected_host = f"127.0.0.1:{self.server_port}"

    @property
    def launch_url(self):
        return f"http://{self.expected_host}/?key={self.session}"


class ViewerHandler(JSONHandler):
    def do_GET(self):
        if self.headers.get("Host") != self.server.expected_host:
            return self.send(403, {"error": "Loopback endpoint required."})
        if secrets.compare_digest(self.path.encode(), ("/?key=" + self.server.session).encode()):
            return self.send(303, "", "text/plain", {"Location": "/", "Set-Cookie":
                             "monstera_view=" + self.server.session + "; HttpOnly; SameSite=Strict; Path=/"})
        if self.path != "/":
            return self.send(404, {"error": "Unknown read-only endpoint."})
        try:
            cookies = SimpleCookie(self.headers.get("Cookie", ""))
            authorized = "monstera_view" in cookies and secrets.compare_digest(cookies["monstera_view"].value, self.server.session)
        except Exception:
            authorized = False
        if not authorized:
            return self.send(401, {"error": "Open the private local viewer URL."})
        try:
            rendered = render_view(self.server.client.fetch())
        except Exception:
            rendered = render_view()
        return self.send(200, rendered, "text/html; charset=utf-8")


def env_token():
    return checked_token(os.environ.get("MONSTERA_VIEW_TOKEN"))


def serve_snapshot(root, port):
    with SnapshotServer(root, env_token(), port) as server:
        print(f"Private synthetic snapshot server on http://{server.expected_host} (read-only, loopback)", flush=True)
        server.serve_forever()


def serve_viewer(origin, port, open_browser=False):
    with ViewerServer(SnapshotClient(origin, env_token()), port) as server:
        if open_browser:
            webbrowser.open(server.launch_url)
        else:
            # Deliberate once-per-launch local handoff; never include backend bearer token.
            print(server.launch_url, flush=True)
        server.serve_forever()
