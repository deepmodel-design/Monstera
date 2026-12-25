# Historical fold feasibility and source slice (fictional proposal)

**Not ready. No real data, no fitting or strategy promotion.** Ten years of
daily data is not evidence for 42 independent annual-return outcomes.
This audit challenges the existing toy 18 train / 12 calibration / 12
holdout design before trying to compose full historical features.

## Run the separate audit

```sh
python -m monstera.cli historical-feasibility --state-dir runtime/history-audit
python -m monstera.cli historical-feasibility --state-dir runtime/history-audit --phase status
```

The first phase durably seals the exact fictional calendar, horizon
durations, proposed warm-up/embargo, input universe manifest, ordered
theoretical sample roster and the three fixed historical slice offsets.
Only then does it compose actual fictional historical samples and labels.
Interrupted plan-only runs can resume; status cannot claim a completed
audit when only the plan is present. Repeated audit/status reconstruct the
same payload, reject semantic/hash-valid foreign changes and foreign
workspaces. Prior v1–v3 experiment schemas and workflows are unchanged.
No model is fitted from this audit.

## Feasibility challenge

The calendar contains explicit fictional weekday sessions (not actual
exchange holidays) from 24 Dec 2016 to 24 Dec 2026. Audit cutoff is the close
on 24 Dec 2026. Hypothetical issue grid is every 30 minutes starting
09:30 for intraday and 09:30 each session for other horizons. Maturity is
the exact existing toy elapsed duration (30m/10d/42d/365d), at a known
eligible session timestamp, strictly before the audit cutoff. If exact
maturity lands on a closed/out-of-session date, it is excluded with
reason, not moved to another day. These are illustrative predeclared
horizon conventions; real trading-session horizon semantics need validation.

The report separates:
- Raw eligible matured grid, exact calendar exclusions, and optimistic
  elapsed-duration ceiling, ignoring warm-up and embargo.
- Maximum-cardinality temporally disjoint sample grid, greedy earliest
  finish, with strict chronological ordering. Existing toy generation uses
  a one-calendar-day separation beyond label maturity, retained here as
  conservative planning embargo (not a statistically validated threshold).
  **Nonoverlapping outcome windows do not establish statistical independence.**
- Optimistic ten-year all-interval source: planning 5/20/60/125 completed
  sessions for intraday candle intervals and at least 125 prior sessions
  wherever 60m required; long-term minimum toy context of 21 completed
  months. This counts theoretical slots, not acquired/validated evidence.
- Conditional operational rolling 20-session minute/125-session 15m and
  ten-year daily source fetch separately. With the full 125 prior sessions
  required for hourly feature context, the rolling acquisition alone has
  no available matured training slots for intraday/swing/short. Long-term
  toy 21-month warmup may have candidate slots but not adequate folds.
  If full ten-year daily context is required **at each issue**, the same
  ten-year history provides zero matured training slots for the daily-based
  horizons. This last interpretation is a separate conservative scenario,
  not a new owner requirement or permission to shorten historical context.
- Exact precommitted ordered train/calibration/holdout roster of up to 42
  nonoverlapping hypothetical cohorts. Actual historical sample gate
  checks exact cohort, target, no duplicates, feature receipt no later than
  issue, label receipt no earlier than maturity and strictly before later
  feature cutoff/embargo, cutoff maturity, and missing expected cases.
  Neither a partial roster nor overlapping samples qualify.

At these illustrative clocks, the raw long-term matured grid is 1,879
overlapping issue windows; the mathematical elapsed-duration ceiling is
only 10 annual windows **even before** warm-up/embargo, versus 42 required.
After toy 21-month warm-up, explicit session/maturity rule and one-day
embargo, only eight temporally disjoint annual outcomes fit; shortfall 34.
Intraday/swing/short have 2,484/298/80 theoretical nonoverlapping warmed
slots respectively, not verified training data or statistical sample counts.
All four horizons remain Not Ready. Do not force 42 years of synthetic
history or silently lower minimums to make the 10-year gate pass. A
production alternative requires empirically justified purged chronological
splits, appropriate independent-sample/uncertainty accounting, sufficient
regime observations and independently validated quality thresholds.

## Bounded actual historical fixture evidence slice

Uses the selected ISIN, venue and token from the existing v3 universe
manifest. The prior explicit selection at 09:30 is reused within this
one synthetic session only; it is not a historical universe proof.
For three issued cutoffs (09:30, 10:15, 11:00 IST, earlier than the audit
close) the distinct native current prefix is regenerated with receipt
at its own issue clock. Historical 1/5/15/60m exact completed features and
typed receipt-aware financial/macro/news context actually construct the
Snapshot. Current feature evidence contains no later raw prices or
late reports. The 11:00 snapshot is allowed to observe a fictional
macro revision received at 10:30; the earlier snapshot cannot.

For each separate exact 30-minute maturity, the existing parser and
exact completed-minute prefix produce a mature price observation. The
issue prefix must be an exact prefix of that maturity source. Historical
label is the actual return between the two final completed fictional
one-minute closes, not the earlier toy random/feature-derived outcome
generator. Each sample binds source, window, model-input and feature
receipt, exact observed label/maturity receipt, both full bar hashes,
source hashes and context proof. These three actual synthetic observations
are **not the precommitted training roster**. Their within-day gap permits
only one with the one-day embargo, none fills the planned earliest
42-cohort roster, and no model is fitted or qualified. All 80 profile/
target/horizon cases have explicit ineligible, insufficient nonoverlap,
or missing full historical evidence reason; no made-up forecasts.

Full historical native/point-in-time context pipeline across planned
cohorts, real rights and history, actual date-specific exchange calendar,
corporate actions, benchmark, model and regime/calibration quality,
actual AI, cost/latency, and Windows deployment remain gated.
