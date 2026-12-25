# Integrated fictional forecast experiment registry (proposal)

**Not ready. No live provider, actual AI or approval.** This is the first
composed demonstration of existing point-in-time universe screening,
fictional numerical model fits, exact forecast journals and independent-role
review protocol. It is not real-market validation or a simulated trading book.

## Reproduce

Use a new private directory. Run each command in sequence:

```sh
python -m monstera.cli experiment-fixture --state-dir runtime/experiment --variant faults --phase freeze
python -m monstera.cli experiment-fixture --state-dir runtime/experiment --variant faults --phase review
python -m monstera.cli experiment-fixture --state-dir runtime/experiment --variant faults --phase mature
python -m monstera.cli experiment-fixture --state-dir runtime/experiment --variant faults --phase status
```

Use `--variant complete` in a separate directory to omit injected failures.
All clocks are deterministic fixture clocks, not elapsed market time. Freeze,
review and maturity each resume an interrupted exact phase idempotently;
after later phases are sealed the earlier phases refuse to reset history.
The explicit maturity command advances fictional observations, not time in
the real world. It is forbidden before a verified freeze and review seal.

## End-to-end linkage and denominators

- The actual existing universe fixture supplies NSE and BSE master and
  surveillance snapshots, six calendar months of completed calendar/liquidity
  rows, cross-venue restriction checks and renames/delistings. The first
  journal seal commits source/screen hashes, one unique listed ISIN per
  target, selected eligible venue/symbol/liquidity hash, exclusion reasons,
  historical-only delisting, four horizon interval plans, the entire
  five-profile × horizon × listed-ISIN grid and predeclared fold counts.
  Eight exchange rows resolve to four listed ISINs, one eligible; one
  historical-only delisting is retained but not treated as listed. No
  production top-N shortlist is introduced. The source is fictional,
  including its simplified market calendar.
- Each eligible horizon uses the same universe cutoff to generate the
  existing typed synthetic Snapshot and 18/12/12 disjoint fitting folds;
  all required interval/window and context evidence hashes, fold hashes, model
  version and holdout metrics are committed, not raw windows. Each
  active profile has its own independent fit; passive Vidura is the fixed
  **fictional** return comparator. There is no verified Nifty index here.
- Fault injection deliberately drops the eligible swing weekly-window
  component and submits an overlapping short-term Bheema label.
  Existing Snapshot and chronology checks reject them; attempted input
  fingerprints and exact missing/invalid cases remain explicit. Ineligible
  ISINs receive no fitted or passive predictions. Valid numerical rejects
  retain frozen forecasts, too; every active case, including blocked ones,
  binds to exactly one review case. Blocking does not fabricate missing
  context, primary results, model metrics or forecasts.
- The fitted seal contains the full case grid; an actual per-profile
  ForecastJournal freezes every available prediction and exact case
  fingerprint, including passive and numerical rejects. The global frozen
  seal requires all expected available forecasts, exact scope and no
  outcomes. An independent-role fixture review binds the same case
  fingerprints (including objective veto) and sealed policy; no blocked
  case can become reviewed candidate. Known universe exclusions are ordinary objective-rejection role doubles,
  sampled in independent reject pools (no fitted result or AI assertion).
  Missing primary for genuinely blocked/uncertain input or chronology
  remains visible in required/valid coverage. The review is completed in a
  separate stage before any outcome; the **numerical forecast** is frozen
  first, and is never an approved signal.
- All available predictions receive a fictional matured outcome only after
  the global frozen and reviewed seals. Outcome reference and identity are
  exact across profiles. Compare only five-way matched cohorts. The overall
  denominator and per-horizon coverage include ineligible/blocked/absent
  predictions; they are not scored as zero and cannot disappear from the
  registry or artificially improve matched metrics. Fault variant: 80 planned
  cases, 60 universe-ineligible, 5 missing interval, 1 invalid fold, 14 frozen
  forecasts; 16 planned cohorts, 2 matched matured, 14 unscored.
  The otherwise eligible short-term cohort has four forecasts, not five;
  it remains unscored in the matched benchmark. Complete variant: 20
  available forecasts, four matched cohorts, 12 unscored.
- A five-event hash-chained registry seals source manifest, fitted case list,
  actual forecast membership hashes, exact review transcript, and actual
  outcome membership hashes. Every re-open recomputes the deterministic
  fictional plan, verifies phase order/hash/semantic equality, actual
  per-profile journal contents and exact review roster/phase prefix. Partial
  unsealed writes resume without duplicate rows; missing records after
  seal, unexpected journals, changed variant, foreign forecast or review,
  early outcomes, and impossible but cryptographically valid phases fail
  closed. This is not a tamper-proof external anchor or a distributed atomic
  transaction. The deterministic fixture reconstruction is not a general
  production recovery method.

## Limits and next steps

The composed source screen uses real code but toy inputs. Model features
are still synthetic 21-close windows per interval, not generated from
the native candle parser or complete historical aggregation. Full point-in-time
candle/context and corporate action integration, actual non-price source
quality, authorized raw price access, exact historical source lookbacks,
real risk/plan/leg/regime and independent AI checks, useful calibrated
probabilities, measured workflow cost/latency and secure deployment remain
gated. Risk flags in the review roster are fictional only. The review
engine's correction cases and wider sampling are tested separately;
the composed fixture intentionally uses deterministic agreement on available
records and no invented corrected model. No approval, actual signal,
portfolio P&L, or profitability claim may result from this experiment.
