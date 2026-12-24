# Private fictional Lab worker and viewer (proposal)

This is a portable, **offline loopback proof**, not a deployed cloud service, live-market connection, Windows installation verification, or actual investment evidence. The worker runs only the existing bounded fictional cash-equity league or independent strategy research coordinator. It cannot place orders or connect to brokers. It preserves separate virtual journals; no real account state is read. The read-only viewer sees allow-listed, committed synthetic outcome data, not strategy code/model state or raw feeds.

## Run the proof

Requires Python supported by the existing project. From the project root:

1. Use a **new** dedicated synthetic workspace; never reuse a real account or existing unrelated project folder. Run a bounded worker (no secrets, no external services):

    ```sh
    python -m monstera.cli private-worker --state-dir runtime/private-lab --kind paper --cycles 2
    python -m monstera.cli private-worker --state-dir runtime/private-lab --kind research --cycles 1
    ```

   Each batch is bounded to 1–12 fictional sessions or synthetic research batches. Research follows the existing independent strategy coordinator, maximum two generations per profile/horizon in this proof. A paper cycle's committed journal is authoritative; a partial cycle is never counted as completed. Recovery preserves already committed profiles and starts the next operation explicitly, without duplicating simulated fills. No job submitted via HTTP.

2. Generate a fresh token in a local shell and keep it private. For example, Windows PowerShell:

    ```powershell
    $env:MONSTERA_VIEW_TOKEN = python -c "import secrets; print(secrets.token_urlsafe(48))"
    python -m monstera.cli private-snapshot --state-dir runtime/private-lab --port 8766
    ```

   In a separate local shell, set the same token privately (do not upload or paste it into chat or repository). Then launch the viewer:

    ```powershell
    python -m monstera.cli private-viewer --origin http://127.0.0.1:8766 --port 8767 --open
    ```

   Alternatively omit `--open` to print a one-time local launch URL. The server and viewer **only bind to 127.0.0.1**; the token is supplied by environment, never returned by the snapshot API or viewer HTML. Launch URL uses a separate ephemeral local viewer session; keep it private. Refresh the viewer to fetch the latest published snapshot. It reports offline or unavailable without fabricating results. A stale snapshot is visibly labeled; a stale running job is labeled interrupted or stale. The proof is read-only and exposes no remote control. Press Ctrl+C in each shell when finished.

## Transport and safeguards

- Worker-exclusive portable lease, bounded batch, atomically replaced public snapshot, per-job durable status. A killed process may leave a partial journal; recovery of original committed profile records is delegated to the audited league coordinator. Prior artifacts remain intact.
- HTTP GET only at `/v1/snapshot` and `/v1/health`, exact loopback Host, strong private bearer token, no query tokens, no redirects, no proxy/environment forwarding, bounded response, no caching, no per-order or raw feed transfer. Separate viewer session and loopback binding. Read-only viewer HTML escapes all text. Invalid fixture readiness/unknown projection fields are rejected.
- Viewer displays completed fictional league competition and workflow gate counts, independent research batch/failed-attempt counts, virtual NAV and profit/risk ranks. No per-competitor rule weights/learned state, actual portfolio, credentials, actual market raw data or broker call. The chart/event-drilldown-rich existing local dashboard remains separate and unchanged.
- Future hosted backend/Windows viewer: use explicitly authorized private runtime and a secure authenticated tunnel or properly reviewed TLS endpoint with revocable identity, network isolation, resource constraints and data rights. Do not expose this proof's plain HTTP listener to the Internet. Real data requires separate verified rights; no guaranteed persistent service.

## Verification

Run `python -m unittest discover -s tests -v`. New tests exercise bounded batches, fictional-only projection, paper interruption and no duplicate profile commits, failed research/history isolation, recovered abandoned job, auth/Host and read-only restrictions, viewer offline behavior, malformed projection rejection, and escaped HTML. A separate CLI/browser smoke checks actual entry points. Fixture tests do not establish trading profitability, broker authorization, or Windows deployment readiness.
