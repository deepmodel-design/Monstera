# Module 4: independent agent pipelines and quantitative baselines

Version 2.4.0. Entirely offline, **synthetic data only**. Run:

```powershell
py -3.13 -m monstera.cli agents-demo
py -3.13 -m unittest discover -s tests -v
```

The demo runs 16 separate research cases (four active profiles × four horizons), each with equal virtual starting capital. Vidura does not issue ideas; fund benchmark accounting arrives in Module 5. Every forecast is NOT READY. No forecast probability is produced because no calibration or unseen-data validation has yet occurred.

## Baselines and regimes
- Five-minute bars for intraday, six bars (30 min) forward, no labels crossing the local session date. Daily bars for swing (10 sessions), short term (42) and long term (252). Completed, aligned histories only; missing dates, missing rights, mismatched benchmark and unverified coverage fail closed. Synthetic expected schedules supplied in fixture; real point-in-time calendars/corporate actions and adjustment methodology must be integrated and audited before validation.
- Deterministic 5/20-bar momentum, 20-bar relative return versus benchmark, return volatility, true range and volume ratio. Each profile independently derives features and fits its own small ridge baseline. Bheema emphasizes near-term momentum and volume; Arjuna trend/relative strength; Bhisma incorporates volatility penalty; Yudhishtir most defensive volatility-weighted score. Each profile has separate model key/hash and cannot use another profile or horizon's prediction. New competitors require approved independent policy/model implementation.
- Fixed, not optimized hyperparameter. Train only on matured forward labels, fixed nonoverlapping stride and strictly before forecast bar. Minimum eight observations is a fixture sufficiency threshold, not readiness. Long-duration fixture has nine nonoverlapping labels; this proves operation, not forecasting reliability. No real training data and no tuning on a test set. Future walk-forward training/validation with rigorous purging and embargo, benchmark and costs, model version promotion only on unseen data.
- Classify uptrend, downtrend, sideways and volatile from completed benchmark bars with fixed duration-specific thresholds. Volatile classification takes precedence. Each competitor has different allowed regimes and valuation/risk thresholds. Adverse regimes attenuate research target return using fixed multipliers 1.0/0.8/0.45/0.5 (up/side/down/volatile), never raise risk. These are unvalidated hypotheses; profile regime checks may reject an idea.

## Actual agent workflow
1. Data: aligned, fresh synthetic coverage and eligibility.
2. News: verified supplied categorical adverse events; no inference from raw article instructions or claims. Inert text only.
3. Fundamental: point-in-time revenue and EPS growth, cash conversion, FCF, debt/equity and annual EPS valuation. Lenders use explicit GNPA, CAR, NIM instead of industrial debt/cash-conversion ratios, with distinct thresholds. Missing data, invalid denominator and stale reporting block ideas. Thresholds are illustrative hypotheses; sector-specific validation pending.
4. Technical: momentum and volatility threshold by profile.
5. Macro/sector: source-linked India inflation and global policy rate plus benchmark regime. This initial baseline does not yet have comprehensive sector series, breadth or cross-market factor models.
6. Quant: separate fixed-feature ridge per profile/horizon.
7. Bear case: separately evaluate recent drawdown, valuation stretch, classified adverse events and volatility.
8. Risk: valid stop/target geometry with ATR stop multiplier, positive risk/reward, then existing independent portfolio sizing and veto, liquidity/position/sector/loss locks, kill switch.
9. Committee: rejects if any agent fails or risk vetoes; can only record a hypothetical RESEARCH_ONLY idea, never live or paper execution. Missing calibration is explicit.

The agent runner emits genuine structured start/completion/rejection/veto/error/skipped events, including profile, run ID, sequence, processing time, market-data cutoff, reason and evidence hashes. A synchronous event callback is called as work happens; events are persisted in the same profile-bound append-only journal for replay, checked on restart. No invented workflow animation or hidden reasoning. Duplicate evaluated idea IDs cannot produce new assessments. Future GUI consumes these events via an authenticated stream, not a fake progress display. If event handling or journal fails, stop; never send alerts.

## Results
The 16 fixture runs produced 272 real processing events; eight hypothetical research-only assessments and eight rejections under the conservative target/risk geometry. No actual profits, fills or calibration measured. The different score policies produce distinct numerical forecasts and a separate high-inflation fixture verifies that Bheema may permit an idea that Yudhishtir rejects. All strategies remain NOT READY and no broker or real data feed is connected.

See the compact `evidence/agents_demo.json` for run outcomes and one genuine synthetic workflow; run the CLI for full local evidence. Next after explicit approval: Module 5 walk-forward simulator, cost/tax/delay, Vidura benchmark and calibration/model validation.
