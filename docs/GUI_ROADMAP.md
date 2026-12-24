# Monstera control room: phase 6 GUI (implemented for offline fixtures)

A browser-based, responsive dashboard running locally or on user-selected infrastructure. Keep UI and Python service separate, with no provider lock-in and no broker order controls.

1. **Overview**: market/feed status, source freshness, real-vs-paper status, active profile, kill switch, approved horizons, watchlist summary. Every figure shows timestamp and source/availability.
2. **Competitor arena**: five cards and same-date benchmark comparison. Equity curves, return after costs/tax, inflation-adjusted return, drawdown, win/loss, open risk and exposure, horizon split. NOT READY and incomplete data visible. Keep actual transactions separate and private.
3. **Live workflow**: profile filter and collapsible event graph, Data -> News/Fundamental/Technical/Macro -> Quant -> Bear -> Risk -> Committee -> alert outbox. Each node shows queued/running/complete/rejected/veto/error, timing, sources, numeric evidence and succinct decision rationale. Events are genuine application events, never invented activity, chain-of-thought or simulated live market claims. Replay immutable event history; pause/failure visible. Filter by stock/run.
4. **Ideas and holdings**: entry/stop/target, probability supported by validation or unavailable, horizon, duration, size, opposing case, sources, expiry, follow-ups, and manual actual-fill entry only. No place/modify/cancel controls.
5. **Validation & controls**: per-profile backtest and paper status, sample size, calibration, out-of-sample metrics, costs, drawdown, risk/approval gates, restrictions, provenance, data rights, pause/resume. Manual review required for a drawdown lock; no hidden state.
6. **Appearance**: restrained green/charcoal theme; high-contrast readable typography; simple mobile layouts; clear status badges rather than promotional graphics. Server-sent events or a swappable authenticated stream of structured workflow records; private local data never exposed in public repository. The local UI is implemented in Module 6. Real combined league NAV, live feed, authenticated remote deployment and Telegram delivery are pending. See MODULE_06.md.

Public GitHub hosts source and synthetic fixtures only. It is not the live market-data service, Telegram channel or account dashboard.
