# Central risk veto and conflict rehearsal (offline proposal)

Run `python -m monstera.cli central-risk-fixture --state-dir <new-private-fixture-directory>`.
No dependency, credentials, external API, real data, trade placement, actual
strategy approval or private user values. All identifiers are fictional.
This is a contract test, not a portfolio construction policy or recommendation.

- The selected fictional profile comes from the existing local registry. Each
  intent carries that exact digest, strategy/version/horizon and digest of a
  two-entry non-executable fictional manifest (not Lab approval), observation
  digest and expiry. An observation must match the designated pool hash, be
  complete, reconciled, fresh and not replayed. These are illustrative
  60-second fixture bounds, not a measured SLA. The same observation cannot
  advance crisis recovery twice.
- Independent broad-loss, volatility, liquidity and profile drawdown gates
  pause new risk. Crisis recovery needs two distinct fresh calm observations,
  then a distinct observation and explicit fictional review to enter the
  restricted budget phase; a later calm observation and different explicit
  review return to normal. Stress, missing data or deterioration re-pause.
  Thresholds are illustrative; actual calibration, durable state, authenticated
  owner reviews and signed strategy eligibility are not implemented.
- Existing hard breaches block new risk. Evaluate gross increases jointly on
  shared cash, stock, group, sector, strategy, horizon, liquidity, positions
  and aggregate risk, before considering netting. Split proposals from one
  strategy/version/horizon/symbol also share trade-risk limit. No assumed
  sale proceeds or reduction in risk; reject the whole surviving increase
  batch if projected limits fail. Defining a better feasible subset and
  scaling is a separate allocation milestone.
- Reductions must exactly match a designated lot, strategy/version/horizon and
  sum to no more than held marked value. This is a monetary rehearsal;
  quantity, lot/price precision and confirmed fills belong to reconciliation.
  No invented exit; existing protective policies remain in place. An intended
  protective reduction takes priority over all opposing increases.
- Match eligible opposing intents on the same symbol deterministically by
  reference. Retain both gross attributions, each matched pair and unmatched
  values. Offsets do not modify holdings, credit proceeds, transfer ownership
  or produce orders; later allocation/reconciliation must preserve attribution.
  Separate reasons cover rejected candidates. No real strategy is approved.

Example: fictional gross increase 30, reduction 20; conflict offset 20,
unmatched increase 10. In the shock scenario the increase is vetoed and
the original reduction remains unmatched at 20. The result is a fixture
report, not a recommendation or implied trade.

Limitations: no signed data, validated crisis thresholds, broker state,
actual price/quantity information, full live recovery journal, actual
execution, Windows acceptance, real-market backtest, production readiness
or assurance of returns. The caller must persist and validate the previous
state in a future private ledger; the pure transition is not a security
boundary and cannot establish owner authorization.
