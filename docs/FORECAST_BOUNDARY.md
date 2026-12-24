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
