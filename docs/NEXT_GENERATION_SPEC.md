# Monstera next-generation research specification

> **Current production-scope amendment (24 Dec 2026):** [Forecast-only data-purpose boundary](FORECAST_BOUNDARY.md) supersedes earlier real-market paper competition, virtual capital/returns and alternate-feed assumptions. All paper artifacts below are historical or fictional software QA only. No real Kite data may enter a paper ledger. The production Lab remains blocked pending data rights, exact source quality and real workflow timing; no strategy promotion is authorized.
Accepted product design, 2026-12-24. This is a forward specification, not a claim of implemented features. The 2.7.0 fictional baseline and its audit evidence remain unchanged.

## Phase boundaries
- Research and paper competition only. No order endpoints, order code, automated orders, real money, live recommendations or external trade notifications. All trade events are virtual and visible in the app.
- Cloud-first compute, private research workspace, and an installed Windows viewer. No requirement for the desktop to stay powered on, to host price history, or to run compute. Portable backend interfaces allow future local deployment. No paid compute, source or AI subscription without explicit consent. Existing scheduled batch capacity is not an always-on server.
- Public GitHub contains source and synthetic test data only. Keep credentials, account identity, personal holdings, raw licensed data and private reports outside public artifacts.
- Future actual-money use is out of scope. No cross-profile consolidation; future actual risk layer must remain separate.

## Independent tournament
Each newly initialized fictional league has a shared start date, equal configurable virtual capital (default example INR 50,000,000 per competitor), and a separate journal, model, agent, allocation, and strategy history per competitor. Don't change prior runs. Bheema, Arjuna, Bhisma and Yudhishtir evolve within their established fixed limits. Vidura is passive Nifty 500 total-return benchmark with fund costs where data permit. Active ranking: net virtual profit subject to approved risk limits; show risk-adjusted measures separately. Share raw data only; no competitor accesses another's learned state, strategies, decisions, trades or signals. All horizons available for hypothetical research; no bar shift to avoid loss, no leverage/F&O/short-selling without a separately approved design. Horizon allocation is configurable and not a confirmed fixed decision.
  
## Strategy Research Labs
Each profile may propose, define, test, refine, combine and reject strategies independently using a safe parameterized strategy specification rather than untrusted executable code. Versioned readable cards include identifier, objective, hypothesis, inputs/source availability, rules, regime restrictions, entry/exit, duration, sizing, risk constraints, benchmark, costs, chronological split, data provenance, trial outcome and human-readable reason for selection/rejection. Keep an append-only graveyard with failed experiments, dataset and configuration hashes, failure reasons and results; never erase or retune history. Detect duplicated hypotheses/configurations. Compare against a frozen champion using fresh holdout, walk-forward, execution cost/stress, calibration, drawdown, complexity penalty and per-regime outcomes; account for multiple trials. A development winner is not a deployed or validated strategy. Keep shadow candidates separate; promotion only with independent validation and recorded gate decisions. At least three months of prospective paper validation; no live readiness claim based on synthetic evidence. Track agent contribution with controlled ablation. Blends must themselves be tested with correlated risk and point-in-time regime rules; no future-dependent selection.

## Data access and integrity
Zerodha Kite Connect paid existing-account path is preferred; no new brokerage account is required. Before real data access, audit instrument identity, timestamp coverage, historical delistings, surveillance flags, corporate actions, missing candles, news/filings vintages, historical caps and rate limits, and storage/use rights. Use temporary, authorized data processing only unless explicit permission is obtained for permanent retention. Do not publish raw price data or display prohibited feeds. See [Zerodha data policy](https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/can-i-use-historical-and-live-data-taken-from-kite-connect-api-on-other-platforms), [historical documentation](https://kite.trade/docs/connect/v3/historical/) and [Kite staff retention clarification](https://forum.kite.trade/t/can-i-download-and-permanently-store-15-years-of-historical-daily-nse-data-for-500-stocks-using-kite/15414). Verify rights to permitted cloud processing and derived reports. Do not assume that the availability of public files grants unrestricted retention. Use legitimate alternative datasets when necessary; never fabricate missing observations or use today's universe retrospectively. Data-only mode has no transaction methods; credentials stay in private secure storage, never public GitHub or chat. Guided authentication and reconnect wizard, no automated MFA bypass. Sources and times must be inspectable. Stop on stale, missing, unhealthy or prohibited data.

## Control room and Windows
- Command centre: status, clock, feed age, paper-only mode, actual heartbeat/pause/kill switch.
- Live workflows: each profile separately, genuine unique-stock counts input and remaining at each stage, traceable event times, exact rejections/vetoes and drill-down. No fabricated animation or sample counts labelled live. Show actual page freshness and offline state.
- Competition: equal-start standings, net profit, risk, Vidura, timeframe and strategy.
- Portfolio & trades: separate paper positions/trade history, virtual entry/exit timestamps and realized/unrealized P&L; private actual ledger remains isolated and inactive.
- Strategy lab: strategy cards, champion/challengers, rationale, history, graveyard and regime results.
- MIS: date/profile/strategy/sector/timeframe filters, trade blotter, cost/tax, risk, NAV, cash and realized/unrealized reconciliation; export authorized derived reports only.
- Settings & health: connection wizard, dataset status, reconnect, pause/resume, resource usage and update status.
- Install once via Monstera-Setup.exe, bundled runtime, desktop shortcut, standard uninstall; in-app check for verified updates, hashes, upgrade preserving settings and safe rollback. Windows clean install, launch, upgrade, and uninstall tests required before release. Unsigned builds clearly marked; no automatic installation of unverified code.
- Private authenticated backend endpoints, transport encryption, no public market data, revoked session handling; do not expose local loopback service as public production server. If backend is unavailable show offline and last authorized report, not a fake live stream. No credentials in release assets. Independent platform release verification.

## Incremental delivery order
1. Reconcile revised contracts and configurable league identity/capital; add profit ranks. Test immutable history.
2. Versioned strategy lab/graveyard, independent candidate sets, honest validation/selection/promotions, regime comparisons.
3. Genuine stock funnels, event drill-down, trade/MIS views and export testing.
4. Private batch backend and viewer transport, recoverable jobs, resource and freshness tests; probe real cloud limits. No public data deployment.
5. Windows packaging/setup/updater, safe wizard, clean Windows acceptance. Until tested, setup is not release-ready.
6. Licensed data approval/coverage audit, constrained historical batch pilot, incremental expansion and prospective paper validation. No guarantee of complete history or uninterrupted compute.
   
Before claiming completion: compare each change with acceptance requirements, run relevant automated and entry-point tests, verify results on the actual target where possible, distinguish code tests from real-data readiness and explicitly identify blockers. No guaranteed return.

## Later proposed product design
See [Lab and Trader expanded design](LAB_TRADER_SPEC.md) for the separate future local Trader, strategy package lifecycle, and approved direction on risk, portfolio/alerts and testing. The current Research Lab remains signals-only and virtual; the expanded design does not enable real market access or execution.
