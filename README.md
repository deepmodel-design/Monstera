# Monstera — multi-profile research laboratory

> **Current production-scope amendment (24 Dec 2026):** [Forecast-only data-purpose boundary](docs/FORECAST_BOUNDARY.md) supersedes earlier real-market paper competition, virtual capital/returns and alternate-feed assumptions. All paper artifacts below are historical or fictional software QA only. No real Kite data may enter a paper ledger. The production Lab remains blocked pending data rights, exact source quality and real workflow timing; no strategy promotion is authorized.

**Current pending-branch scope audit:** [Integrated requirements and remaining gates](docs/INTEGRATED_REQUIREMENTS_AUDIT.md).

**Team:** [Start here](docs/TEAM_START_HERE.md) · [Progress log](CHANGELOG.md) · [Approved next-generation design](docs/NEXT_GENERATION_SPEC.md)

Signals-only Indian equity research laboratory. This is a new cumulative baseline for the five-profile research architecture. The previous v0.1/v0.2 ZIP packages are superseded prototypes; do not merge them. There is no active broker connection, transaction endpoint, order automation, paid service, AI API or real stock data. An optional gated raw-read interface exists, but is not activated by this release.

## Start here on Windows

1. Download and extract this ZIP into a new folder, e.g. Downloads\Monstera_v2.
2. Open the extracted folder in Explorer. Click the address field, type `powershell`, press Enter.
3. Install Python 3.13 (Python 3.12 also supported). Run:
   ```powershell
   py -3.13 --version
   py -3.13 -m monstera.cli check-config config/default.json
   py -3.13 -m unittest discover -s tests -v
   py -3.13 -m monstera.cli universe-demo
   py -3.13 -m monstera.cli evidence-demo
   py -3.13 -m monstera.cli agents-demo
   py -3.13 -m monstera.cli validation-demo
   py -3.13 -m monstera.cli dashboard --open
   py -3.13 -m monstera.cli demo --state-dir demo_state
   py -3.13 -m monstera.cli verify-journal demo_state/bheema.sqlite3
   ```
   No pip installation or API key is required. The dashboard prints a private loopback URL; keep the terminal open. For full usage see [Module 6](MODULE_06.md). Linux/macOS: use `python3` instead of `py -3.13`. The demo can run again safely with the same immutable configuration. Use a new directory for a new experiment; archived history is preserved.
4. All profiles must show NOT READY. Vidura rejects an active idea. The demo uses fictional stock data, ₹10 lakh **virtual** capital for each profile, one timestamp and illustrative risk settings: it does not represent actual performance, calibrated forecasting or any instruction to trade.
5. You can test without creating persistent demo files by omitting `--state-dir`. Do not edit an old SQLite journal to change configuration; use a new experiment and keep the old record.

**Start with [Module 7 installation and operational guide](MODULE_07.md).** Real data and live alerts are disabled. Use `py -3.13 -m monstera.cli doctor` for preflight and `py -3.13 -m monstera.cli paper-runner --once` for a fictional persistent league cycle.

## Workflow and MIS reporting (proposal)

See [Workflow and MIS guide](docs/WORKFLOW_MIS.md) for actual recorded fictional stock funnels, drill-down, daily P&L, trade history and CSV export.

## Strategy Research Lab (proposed next-generation feature)

See [Strategy Lab guide and verification](docs/STRATEGY_LAB.md). Choose the new Strategy lab tab in the local dashboard, or use the bounded CLI research coordinator. Every card, frozen test, and rejection remains profile-local. Synthetic shadow only; no live model promotion.

## Independent forecast-only model research (proposal)

Use the separate [fictional fitted research viewer](docs/FORECAST_BOUNDARY.md#private-fitted-research-viewer-fictional-only) for real recorded toy screen decisions and calibrated forecast comparisons. The archived paper dashboard is not a real-market validation tool.

## Portable viewer package (proposal)

[Offline viewer package and upgrade/rollback](docs/VIEWER_PACKAGING.md) describes the reviewed source-only installer candidate. Windows execution and signed Setup.exe remain pending.

## Strategy catalog (offline contract proposal)

[Fixture-only package and approval contract](docs/STRATEGY_CATALOG_CONTRACT.md) rehearses versioned rejection history; no candidate is ready or approved.

## Local Trader risk contract (offline proposal)

[Fixture-only suitability and common-pool impact](docs/TRADER_RISK_CONTRACT.md) rehearses profile selection and exposure limits without any real portfolio or order authority.

## Extended QA

[60-session runtime verification and 326 unit tests](docs/EXTENDED_QA.md) · [60-session dashboard capture](docs/screenshots/extended-league-desktop.png). All results are fictional; no strategy is live-ready.

## Dashboard previews (actual Chromium render, fictional data only)

[Competitor arena](docs/screenshots/arena-desktop.png) · [Agent pipeline](docs/screenshots/workflow-desktop.png) · [Mobile arena](docs/screenshots/arena-mobile.png) · [Paper operations](docs/screenshots/league-desktop.png)

## What is implemented

- Independent profile/strategy identifiers, model namespaces, evidence-report envelopes tagged by profile and idea ID; immutable shared raw evidence only.
- Separate SQLite files per profile with bound config and start/capital seals, append-only application hash chain, stale writer rejection and cross-profile replay rejection. This is software isolation, not OS/process security or cryptographic attestation of source truth. Subsequent agent/model stores must retain the same boundary.
- Four active profiles with owner-proposed per-trade/stock/drawdown values. Sector, count, daily/weekly/aggregate risk caps and allocation are proposed, configurable, and unconfirmed in default config. Vidura is passive; the fixture-only total-return benchmark is implemented in Module 5; real fund NAV remains pending.
- Equal virtual initial capital/start. No actual capital is assumed, intraday and other real-money permissions start off. All live alert delivery is permanently unavailable in this module. Synthetic sizing only when fixture config explicitly enables hypothetical risk and horizon; default configuration has kill switch on and no capital.
- Valuation snapshots are typed contracts (not filled trades). Session/day/week loss and peak drawdown use portfolio NAV, with IST calendar dates; day/week boundaries roll from the preceding verified mark. Locks remain through recovery within the day/week, and drawdown lock persists across restart and requires recorded review after recovery below the limit. No resetting historical high-water. Actual exchange sessions, gap coverage, and verified valuation/fill inputs belong to later modules. Maximum loss is a suspension threshold, not a guaranteed loss cap: prices can gap.
- Per-entry hypothetical size uses worst entry, round-trip costs, 2% stop gap stress, cash, single-stock/sector/position-count, horizon budget, aggregate risk and strict <1% average turnover. Six-month median turnover ₹5 crore is the proposed floor; module 2 will calculate it from historical sessions, not trust arbitrary live data. No NSE non-EQ or unapproved BSE series, and no unknown restrictions/ineligible stock. No leverage/F&O/averaging down; averaging up and exit sizing correctly deferred pending holdings/cost basis. An open position cannot be moved to another horizon. A future actual ledger must enforce that across trade lifecycle.
- Every profile decision must have its own seven analyst reports, with evidence and the same profile/idea identity; risk can veto and committee can only emit RESEARCH_ONLY or REJECTED. Module 1 has no trained/calibrated models. Probability may be absent rather than fabricated. No executable signal or paper fill.
- Local halt is persistent and prevents synthetic sizing. A stale state or corrupt history blocks assessments. No remote kill-switch delivery service yet. Review ref is an offline fixture/operator contract rather than authenticated owner approval; real approval/authentication is part of later integration.

## Proposed profile limits

| Profile | per trade | max fall | per stock | sector | count | daily | weekly | aggregate open risk |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Bheema | 2% | 35% | 20% | 35% | 8 | 4% | 8% | 6% |
| Arjuna | 1.5% | 25% | 15% | 30% | 10 | 3% | 6% | 4.5% |
| Bhisma | 1% | 18% | 10% | 25% | 12 | 2% | 4% | 3% |
| Yudhishtir | 0.5% | 10% | 7% | 20% | 15 | 1% | 2% | 1.5% |
| Vidura | passive | n/a | n/a | n/a | n/a | n/a | n/a | n/a |

This is not a real-capital recommendation. Illustrative allocations in demo: 0% intraday, 20% swing, 30% short and 50% long. Actual capital, actual risk/liquidity and allowed horizons remain for owner confirmation and employment clearance.

## Seven stage approval gates (revised)

1. **Completed for offline fixtures:** competitor config/identity/state, risk, safety.
2. **Completed for offline fixtures:** historical instrument master, restrictions, exchange calendars, six-month liquidity, mock read-only Kite adapter and explicit coverage failure.
3. **Completed for offline fixtures:** point-in-time fundamentals, filings, macro, news with revisions, provenance and strict normalized fixture ingestion.
4. **Completed for offline fixtures:** independent profile agents, numerical ridge baselines, regime classification and genuine journaled workflow events.
5. **Completed for offline fixtures:** walk-forward replay engine, corporate actions and delisting payoff, dated costs, Vidura proxy, probability calibration, paired comparison and blocked readiness. Real 10+ year licensed history and full-agent validation remain pending.
6. **Completed for offline fixtures:** private local control room, real workflow event stream, same-fold scoreboard, independent synthetic archives and actual manual ledger, local research alert preview/follow-up queue. Live data/delivery remain blocked.
7. **Completed for offline fixtures:** integrated persistent multi-profile paper league, one fictional session per invocation, operational pause/heartbeat/recovery, read-only provider/delivery gates, CLI/GUI and final review checklist. Actual 3+ month paper validation and live infrastructure/rights remain pending.

Rights gate: [Kite WebSocket](https://kite.trade/docs/connect/v3/websocket/) documents up to three sockets of 3,000 instruments. [Zerodha display policy](https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/can-i-use-historical-and-live-data-taken-from-kite-connect-api-on-other-platforms) prohibits display on other platforms. [NSE non-display policy](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/Non_Display_Policy.pdf) covers automated decision support. Obtain appropriate authorizations for automated use, historical retention and private derived messages before enabling any real feed; otherwise use an authorized data vendor. Personal manual execution and employer approvals remain separate. No automatic order capability will be added. No guarantee of future returns.

## Evidence
`evidence/test_results.txt` and `evidence/demo.json` are actual offline generated results. Test count includes no live source, network, actual broker or Windows test. The actual environment was Linux Python 3.12; Windows commands are provided but not independently tested on Windows. Test output confirms controls, not strategy performance.

New paper-runner leagues default to equal ₹5 crore virtual capital. To choose a different fictional amount use `python -m monstera.cli paper-runner --state-dir runtime/new-league --capital 1000000 --once`. Capital is sealed in the original journal; reopening auto-detects it and rejects a different value. Archived ₹10 lakh fixture evidence remains unchanged. The isolated one-shot demo above remains the old ₹10 lakh fixture. The paper scoreboard now also shows net marked profit and rank among active profiles that have not reached their max drawdown, with Vidura excluded from active ranking. No real capital is configured.

See [Module 2](MODULE_02.md), [Module 3](MODULE_03.md), [Module 4](MODULE_04.md), [Module 5](MODULE_05.md), [Module 6](MODULE_06.md), [Module 7](MODULE_07.md) and [GUI roadmap](docs/GUI_ROADMAP.md). Public repository is code and synthetic fixtures only. Never commit real data, account files, passwords, API tokens or journal databases.

### Private Lab worker / viewer (proposed offline proof)

See [private worker and viewer setup](docs/PRIVATE_WORKER_VIEWER.md) for bounded fictional research/paper batches and authenticated read-only loopback transport. This does not deploy cloud infrastructure, access real market data or enable trading.

## Central risk and strategy conflict (offline proposal)

[Fixture-only central veto and conflict contract](docs/CENTRAL_RISK_CONTRACT.md) rehearses
freshness, shared capital, crisis/recovery and conflict attribution without
creating trades or approving strategies.

## Allocation and scaling (offline proposal)

[Deterministic fixture allocation and tranche contract](docs/ALLOCATION_SCALING_CONTRACT.md)
compares four illustrative shared capital policies, enforces central risk
limits, and rehearses explicit partial confirmation without creating trades.

## Durable fictional reconciliation (offline proposal)

[Separate reconciliation ledger](docs/FIXTURE_RECONCILIATION.md) rehearses
explicit fill confirmation, delayed imports, conflicts, accounting,
corrections and restart recovery, without touching real accounts.

## Durable allocation and scaling integration (offline proposal)

[Integrated fictional plan and fill reconciliation](docs/DURABLE_SCALE_ALLOCATION.md)
binds allocation and tranche decisions to the single durable ledger and
explicit unique synthetic fill evidence.

## Encrypted rolling fixture backup (offline proposal)

[Encrypted backup and replacement-device restore](docs/FIXTURE_BACKUP.md)
rehearses an authenticated single-latest archive of three allowlisted
synthetic journals and verifies complete recovery before replacement.

## Private local Trader viewer (offline proposal)

[Private Trader control desk](docs/PRIVATE_TRADER_VIEWER.md) is a separate
read-only local surface for verified synthetic portfolio, risk, strategy,
allocation, reconciliation, MIS and backup state. Default approved-only
view remains empty; no live trading or real accounts.

### Proposed forecast-only candidate contract (fictional software QA)
```powershell
py -3.13 -m monstera.cli candidate-contract --state-dir candidate_fixture
py -3.13 -m monstera.cli candidate-contract --state-dir candidate_fixture --phase status
```
Use a fresh directory per variant. `--variant missing-benchmark`,
`late-benchmark`, `volatile`, `context-missing` and `late-review`
exercise failure paths. All alternatives remain NOT_READY. See
[requirements challenge](docs/REQUIREMENTS_CHALLENGE.md) for precise limitations.

### Proposed historical distribution scoring (fictional)
```powershell
py -3.13 -m monstera.cli calibration-gate --state-dir calibration_fixture
py -3.13 -m monstera.cli calibration-gate --state-dir calibration_fixture --phase status
```
Use separate directories for `--variant missing-context`, `missing-minute`,
`missing-label`, `late-label` or `foreign-label`.
See the [requirements challenge](docs/REQUIREMENTS_CHALLENGE.md) for sample,
score and inference boundaries; this does not validate performance.

### Proposed exact native barrier/path observation (fictional)
```powershell
py -3.13 -m monstera.cli path-stress --state-dir path_fixture
py -3.13 -m monstera.cli path-stress --state-dir path_fixture --phase status
```
Use separate directories per variant: `missing-context`, `missing-minute`,
`missing-label`, `late-label`, `foreign-label`, `path-gap`, `prefix-rewrite`.
This reports OHLC barrier observations, not trades, profits or probabilities.
