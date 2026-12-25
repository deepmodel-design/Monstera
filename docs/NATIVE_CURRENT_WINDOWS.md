# Native-shaped current feature windows (fictional proposal)

**Not ready. No live prices, actual AI calls or strategy promotion.** The
registry's new schema `fixture-native-current-v2` now actually consumes
the existing native historical parser and completed candle aggregation for
the **current** forecast features. Prior v1 variants and their sealed
replay semantics remain unchanged.

## Run

Use a new private directory for each variant:

```sh
python -m monstera.cli experiment-fixture --state-dir runtime/native-demo --variant native-complete --phase freeze
python -m monstera.cli experiment-fixture --state-dir runtime/native-demo --variant native-complete --phase review
python -m monstera.cli experiment-fixture --state-dir runtime/native-demo --variant native-complete --phase mature
python -m monstera.cli experiment-fixture --state-dir runtime/native-demo --variant native-complete --phase status
```

`native-gap` removes one completed current minute; `native-calendar-gap`
removes an explicit historical calendar date. Both are separately sealed
fault fixtures. No replacement values. Use `complete` / `faults` only for
the previous v1 model-window fixture. A different schema/variant cannot
be used to re-open a sealed experiment.

## Evidence path

- Native fixture selection uses the same eligible selected venue, ISIN,
  symbol at cutoff and historical token resolution as the v1 registry.
  The separate fixture source extends the selected symbol's fictional
  identity/calendar to Jan 2025, retaining the existing rename and recent
  calendar. Every historical date is explicit, including closed weekends;
  the calendar is simplified, not exchange-certified. Full source batch
  fingerprint (identity, token, raw rows, receipt and cutoff, calendar and
  historical records, coverage) is committed in the v2 manifest before
  fitting. Shared source is composed once per eligible target per build,
  not separately by each profile/horizon.
- Provider-shaped minute rows for four completed sessions and current
  prefix, and daily rows since Jan 2025, use the real offline
  `feed.parse_candles` path with synthetic rights. Both sources have the
  same explicit deterministic fictional within-session formula: overlapping
  complete minute groups reconcile exactly to daily OHLCV. Validate every
  expected completed minute, session alignment, identity and receipt,
  including the genuine last short hourly bucket (15:15–15:30 IST).
  Do not emit an open hourly bar. An explicit coverage failure invalidates
  that source. No calendar omission is inferred to be a holiday.
- Calendar aggregation uses the existing `aggregate_calendar_period` for
  full closed Monday–Sunday weeks and complete calendar months, with
  exact explicit completed daily-session membership and no partial
  current week/month. The last 21 completed bars per interval supply
  `Window` inputs for 1/5/15/60-minute, daily, weekly and monthly features.
  Each proof binds source digest, full selected OHLCV/timestamps/evidence
  digest, window digest, count, available bars and last availability.
  A cross-check mismatch between overlapping minute and daily OHLCV
  invalidates both branches; even a missing current minute does not
  suppress reference checks on other completed sessions.
- Replace the current synthetic snapshot's windows with these actual
  parsed/aggregated closes before the unchanged per-profile fitted model
  computes its prediction. Exact source/aggregation proof is included in
  the sealed case fingerprint alongside the actual model input digest,
  review roster and forecast record. No current feature is invented for
  an invalid source. Each horizon requiring invalid evidence retains an
  explicit blocked case; other horizons use only valid sources. No
  numerical forecast, primary or score for the blocked case.
- The review roles and comparator remain fictional; the complete case
  grid, frozen-before-outcome check, exact review seal and benchmark
  denominator from the previous registry remain active. Native complete:
  80 planned cases, 20 forecasts, 60 ineligible, 4/16 matched cohorts.
  Either fault: 5 forecasts (one unaffected horizon), 60 ineligible,
  15 blocked evidence cases, 1/16 matched, 15 unscored. Mature/status
  checks remain deterministic and no real approval is possible.

## Still missing

Historical training/calibration/holdout windows remain old labelled toy
snapshots; current context remains toy numerical context, not factual
news/filings/macro. The maturation labels are generated fictional returns,
not market data. Current 21-close features are an integration check, **not**
proof of required 20/125 trading-session and ten-year history coverage.
Synthetic calendar, feed coverage, reference quality and price generation
are not market-certified. Actual source rights, corporate actions,
verified lookback/historical feature composition, point-in-time non-price
context, scenario/regime/plan risk, independently tested models/reviewers
and actual costs/timing remain blocked. No production claims or data
retention authorization from these tests.
