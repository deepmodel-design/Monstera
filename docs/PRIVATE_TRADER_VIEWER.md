# Private local Trader viewer (offline proposal)

The Trader workspace is a new, separate local read-only application surface.
It never loads or changes the Research Lab or the actual ledger. Nothing
is hosted publicly, no original market data or real account information
is requested, and no operational strategy has been approved.

## Start a reproducible fictional workspace

Use a new private local directory, never an existing real trading folder:

```text
python -m monstera.cli integrated-fixture --state-dir <fixture-root>
python -m monstera.cli strategy-catalog-fixture --state-dir <fixture-root>/catalog
python -m monstera.cli trader-viewer --state-dir <fixture-root> --port 8790
```

Open the private launch URL printed once by the process (do not share it).
`--open` requests your local browser instead. No app data or secrets are
created by opening the viewer itself. The default page is explicitly
**approved-only** and shows zero approved strategies and no actual
action/portfolio values. The separately labelled **Open fictional workspace**
link deliberately exposes synthetic test records, not a trade permission.

The fixture view requires the exact three known catalog/profile/
reconciliation journal streams. Each page captures the real committed
synthetic entries under read-only SQLite transactions, checks coherent
heads, exact fixture schema, original event hash chains and semantic
replay, then builds in-memory derived projections. This is not a
pre-populated or simulated GUI ticker. If the required journals are
missing, corrupted or inconsistent, recorded values are withheld and
an unavailable state appears. Refresh reads again; no auto-generated
events, no inferred execution, no claimed real-time feed.

## Ten read-only sections

- **Overview:** cash vs designated holdings, recorded fixture NAV,
  realized/unrealized results, confirmed fixture fill count, risk gate
  and recorded event counts.
- **Portfolio:** exact attributed lots, purchase-price fixture marks,
  cost basis, quantity and full-pool stock/sector/group/strategy/version/
  horizon exposure. Holdings can be filtered by symbol, strategy and
  horizon; exposure tables remain full-pool totals.
- **Strategies:** empty operational approved catalog, actual recorded
  fictional strategy package versions and denied review reasons.
- **Risk & crisis:** selected fictional profile history, seven options
  and default unavailable without actual validation; recorded profile
  limits, full-pool breaches, drawdown, crisis phase and freshness gates.
- **Allocation & scaling:** plan progress, durable linked reservations,
  recorded allocation candidates/constraints, costs and central offsets.
- **Model actions:** historical source attribution, proposed/confirmed
  units, creation/expiry fixture ticks and lifecycle. Not actionable.
- **Reconciliation:** unresolved exceptions, audited review and void history.
- **Fill history:** explicit confirmed synthetic evidence only, not
  actual tradebook or model action.
- **P&L / MIS:** cash-equity fixture attribution by strategy/version/
  horizon, fees and status counts; attribution filter by strategy/horizon,
  summary cards remain full-pool totals.
- **System & backup:** verified fixture status, journal heads, real
  broker/access/notification/Windows gates, no setup credential forms.

Model action and fill pages support symbol, strategy, horizon and
fixture clock interval filters (action status applies only to model
actions). These clocks are not actual dates. All tables have bounded
rendering and escaping, semantic headings, keyboard-accessible scrolling,
responsive navigation and labelled GET filter controls. The read-only
surface does not support creating/approving/switching profiles or
strategies, changing allocations, sending signals or executing trades.

## Optional verified encrypted backup

Launch with `--backup <local-encrypted-fixture-archive> --fixture-id FIXTURE_EXAMPLE`
only when both arguments are supplied. The no-echo prompt is interactive;
the recovery secret is not retained by the viewer. Verification decrypts
and semantically replays the archive, then records only its digest,
timestamp, journal counts and heads for this local session. Every health
view checks whether those exact encrypted bytes are still available and
whether archive heads match the viewed state. Missing or changed archive
is not treated as verified. There is no automatic backup, upload, keychain
integration, password disclosure or restore from the UI.

## Local transport and limitations

The server binds 127.0.0.1 only. Random per-launch handoff redirects to a
clean URL and uses a private HttpOnly SameSite=Strict session cookie.
Strict Host/origin/fetch-site checks, no cross-origin access, no-store,
CSP, no frames, escaped server-rendered HTML and no scripts or external
assets. All mutating methods and unknown routes reject; no raw JSON or
journal file endpoint. Only the private fixture directories are read;
no public web service, backend credentials, remote API or real data.

HTML/HTTP entry, all ten sections, filter behavior, origin/auth checks,
escaping, read-only file hashes and backup verification are tested.
The local Chromium launcher and Playwright browser binaries are absent
in the development computer; separate cloud browser could not connect
to the private loopback listener. Graphical pixel/layout QA and actual
Windows installation are **not verified**. No real desktop/mobile UI,
trade entry, active broker setup, full-scale latency, financial
performance, daily backup scheduling, external upload or market data
rights are established. This is a proposed read-only fixture milestone.
