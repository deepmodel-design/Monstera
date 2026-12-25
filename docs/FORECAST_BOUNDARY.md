# Forecast-only Lab proposal: executable safety boundary

## Superseding product scope
The owner requires one private personal user, a single India-region worker, Zerodha Kite only for share-price/trading data, permitted fundamentals/filings/news/macro context, four independent competitors and a passive benchmark. Genuine prospective frozen forecast evaluation is **not** paper trading: no simulated fills, positions, virtual capital, P&L, execution backtests using Kite data, or portfolio profitability claim. Historic fictional paper league/reporting/worker code and evidence are retained only for offline regression. They are not the deployable real-market Lab. The local Trader remains separate, manual, cash-equity only, and inactive for real-money strategies until all distinct evidence and owner approval gates pass.

No raw market-data persistence, credentials or raw external AI input. No alternate market-data source or paid API/cloud activation. Real source access and derived forecast retention/scoring rights are unresolved; the build denies them. Software assertions and fixture labels are not binding licensing grants, exchange attestation, or a security sandbox against arbitrary local Python/SQLite modifications.

## Implemented in this proposal
- Non-synthetic rights cannot authorize paper, raw storage, display, redistribution, external AI, forecast persistence or outcomes under this offline build even with all permission flags set.
- The real Kite HTTP transport is non-operational even with claimed owner consent and verified flags. The source adapter permits only injected fictional transports. Synthetic evidence has strict boolean provenance and a fixture URL; real HTTPS evidence is not a fixture. Legacy runner rejects non-fictional bar input before state mutation, and the analyst path rejects non-fictional quote/history data before event persistence.
- Each profile has a separate forecast journal; immutable SHA-256 chained records, exact profile/target/horizon/model version/issue/maturity binding, three ordered probability-weighted scenarios, duplicate and premature outcome rejection. Only fictional returns and metadata; no quantity, raw price, cash, fill or P&L. Corrupt/foreign schema is rejected. Zero-return forecast error and directional Brier loss are examples of predictive scoring, not proof of beat-the-market performance. Demo Vidura is a fictional profile, not a real index return. Input clocks and evidence are synthetic fixtures; a production trusted observation clock, independent source attestation, complete experiment registry and maturity/version/calibration/benchmark policy remain to be implemented.
- Exact **full session** intraday aggregation from complete fictional 1/5/15-minute source bars; bounded allowed output intervals, correct volume/high/low/open/close, final partial hour, gaps/duplicates/unfinished bars/identity mismatches blocked; any unresolved reconnect, unknown trade completeness or unverified reference blocks eligibility. This is not an actual live packet parser or a claim that Kite's quote stream is exact. Daily/weekly/monthly calendar aggregation and live reconnect verification still need independent tests.

## Entry-point smoke test (Python 3.12/3.13)
Use a fresh isolated directory:
```
python -m monstera.cli doctor
python -m monstera.cli forecast-fixture --state-dir runtime/forecast-demo
python -m monstera.cli forecast-status --state-dir runtime/forecast-demo --profile bheema
python -m unittest discover -s tests -v
```
The fixture writes five sealed fictional forecasts and observations; repeated fixture creation in that directory is rejected. It does not run market research, a trained AI model, or connect the viewer. All scores are arithmetic examples. Use forecast-status to inspect a completed synthetic experiment.

## Deployment and release
Maintain independent profile/model state, all four horizon candle matrices, full planned lookbacks, 10-minute intraday and two-hour other-horizon deadlines, mandatory quality re-review, fundamentals and scenario coverage. The candidate cost and 8.25-hour schedule in [cost proposal](CLOUD_AI_DATA_COSTS.md) are conditional; actual runtime and source rights must be verified. Kite's quote stream is not tick-by-tick; exact OHLCV and strategy-specific eligibility are unproven. Fail closed if the source cannot meet the quality gate, rather than weakening it. Complete verified real-index comparator and independently calibrated frozen forecasts on permitted data only, sufficient matured samples over applicable horizons; three months alone cannot establish long-horizon or execution evidence. Do not claim prospective forecast accuracy proves portfolio execution or approve any real-money strategy on that basis. No new purchase or live connection authorized.

## Separate forecast worker and read-only viewer proposal
A bounded fixture-only worker now freezes four horizon-specific forecast targets for each of five profiles, then matures the same 20 predictions in a second explicit phase using deterministic fictional observations. This is a staged arithmetic/transport test, not elapsed market time or an AI-trained forecast. Model-specific predictions are fixed ahead of outcomes. Every comparison requires the same target, horizon, issue and maturity timestamps and identical observed return/reference digest across all five journals. Missing or immature cohorts stay unscored, and conflicting outcome references or overlapping model versions fail closed. Mean absolute expected-return error and directional Brier loss are reported separately for four horizons and a fictional passive Vidura reference. No actual index benchmark or claims of skill.

Use a dedicated new directory, never the old paper worker workspace:
```
python -m monstera.cli forecast-worker --state-dir runtime/forecast-lab --phase freeze
python -m monstera.cli forecast-worker --state-dir runtime/forecast-lab --phase mature
```
Set a private randomly generated `MONSTERA_VIEW_TOKEN` in both local processes, then run:
```
python -m monstera.cli forecast-snapshot --state-dir runtime/forecast-lab
python -m monstera.cli forecast-viewer --origin http://127.0.0.1:8776
```
Open the one-time local viewer URL printed by the viewer. Read-only loopback transport, explicit authentication and no remote job submission; fresh, stale and unavailable states are distinguishable. No raw data, simulated positions, P&L, credential or peer model state in the projection. The separate worker can resume incomplete fixture freeze or maturation without duplicate records. An incomplete or inconsistent journal cannot replace the last valid snapshot. This is not a private cloud deployment.

Daily-to-week/month arithmetic now requires all independently supplied fixture session dates, a closed calendar period, and verified fictional reference coverage. Known fixture holidays can be absent only if omitted by the explicit calendar. Missing/extra sessions, open periods, incorrect boundaries and unverified source coverage are rejected. Actual Indian exchange calendar and market data remain unverified.

## Independent numerical forecast research (offline proposal)
```
python -m monstera.cli forecast-research --state-dir runtime/forecast-research-demo --targets 3
```
Four profile-isolated ridge models derive momentum and volatility from explicitly labelled synthetic 21-close feature windows for every required interval: intraday 1/5/15/60m; swing 15/60m/day/week; short term 60m/day/week; long term day/week/month. Each synthetic context includes bounded numerical fundamental, macro and news values with point-in-time fictional provenance. All eligible fictional target/horizon/profile combinations are screened, with a fixed positive expected-return and held-out-quality gate selecting a dynamic shortlist. There is no forced winner. All predictions, including rejects, remain frozen for prospective fictional evaluation; the fixed passive reference is a toy comparator rather than an actual index.

Fixed split per target/horizon/profile: 18 nonoverlapping matured training labels, 12 later calibration labels for three empirical residual-scenario groups, 12 still-later untouched validation labels. No validation labels participate in model coefficients or residual grouping. Label intervals and availability are strictly ordered; the current prediction is generated after the last matured historical label. All profile/target/horizon predictions are journaled before generating the fixture outcomes. Independent evaluation matches all five profile cohorts; the candidate selection cannot promote any strategy.

This is a **bounded arithmetic/software experiment**, not actual model quality, market data readiness, or the required 4,000-name live workflow. The synthetic per-interval close windows are separate toy snapshots, not exchange-certified candle reconstructions or production lookbacks; the nonoverlapping long-horizon toy chronology may extend beyond ten years and does not establish sufficient real-market long-horizon samples. Context is fixed fictional evidence, not actual filings, news or macro analysis. No external model calls, no order execution, no positions, cash or P&L. Production exact candle/coverage, actual independent quantitative and AI review, source/derived retention rights, real chronological sample sizing, latency and forecast validation all remain gated.

### Private fitted research viewer (fictional only)

Run one complete bounded research fixture in a **new empty** directory:
```
python -m monstera.cli forecast-research --state-dir research-demo --targets 3
```
Each of the four active profiles screens each fictional target and horizon independently. The report is sealed by digest in its forecast journal before outcomes are generated. All forecasts, including rejects and the passive reference, mature before the completed research summary is atomically written. An interrupted run is not a completed experiment; preserve it and use a new directory rather than overwriting historical evidence.

For the read-only viewer, set the same high-entropy `MONSTERA_VIEW_TOKEN` environment variable in the snapshot and viewer terminals (see the private worker configuration for the exact secret-handling procedure). Run:
```
python -m monstera.cli research-snapshot --state-dir research-demo --port 8786
python -m monstera.cli research-viewer --origin http://127.0.0.1:8786 --port 8787 --open
```
Only the local session holder can view the results. The server verifies the completed report against the sealed journals on each GET. It rejects missing rows, changed evidence, invalid metrics, raw/foreign fields, contradictory scores and incomplete cohorts. It emits only fictional derived screening/evaluation values. The static forecast viewer is a different mode and will reject this projection. The timestamp is the completion time, not the viewing time. Neither a fictional shortlist nor a lower loss constitutes strategy approval or evidence of real-market performance. No public endpoint or real-data activation is supported.

### Closed-candle prefix correction (fixture-only)

The requirements challenge identified a mismatch: full-session aggregation
could not run before market close, the fixture historical request adapter
omitted native 1m/15m routes, and intraday candle parsing accepted off-grid
starts or rejected the legitimate last short 60-minute candle. The offline
correction supports fixture-only native minute/5/15/60/day requests (no real
transport), exact session-open alignment and true closing-bucket availability.
`aggregate_completed_prefix` validates every completed source bucket through
the cutoff (including those in an unfinished target candle) then emits only
completed targets; it never reports a still-open partial hour, and emits the
real final short bucket only after session close. Missing, duplicate,
out-of-order, mismatched, future/delayed, unverified or reconnect-pending
source records fail closed; no pruning a missing trailing source to report
success. Session length bounded to a day. Tests compare all 376 minute
boundaries across all four intervals with independently full-session
aggregates on a complete fictional grid, direct/via-15 at selected boundaries,
valid short closing candle, incorrect timestamp, native routes and real access
denial. This still uses complete synthetic bars with an explicit fixture
coverage assertion, not actual Kite stream completeness, extended history
coverage, source rights, or the 10-minute research SLA.

The proposed [independent review protocol](INDEPENDENT_REVIEW_PROTOCOL.md)
is a separate fixture-only executable for digest-bound per-case objective
vetoes, mandated and separately sampled independent-role reviews, and a
bounded correction/re-review audit. It uses fitted fictional report
fingerprints and clearly labelled QA cases; it never calls actual AI,
modifies the existing forecast journal, accesses real data or promotes a
strategy. Actual validated priorities, separate AI reasoning quality,
complete registry integration and measured production timing remain blocked.
