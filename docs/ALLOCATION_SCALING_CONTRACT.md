# Deterministic fictional allocation and position scaling (proposal)

Run independently with a fresh fixture directory:

```text
python -m monstera.cli allocation-fixture --state-dir <private-fixture-dir>
python -m monstera.cli scaling-fixture --state-dir <different-private-fixture-dir>
```

Neither command creates a real allocation, recommendation, trade, fill,
strategy approval or order. Both use two registered non-executable fictional
strategy identities from the central-risk rehearsal. Actual Lab strategy
eligibility remains empty. There are no external services or paid dependencies.

## Allocation comparison

The selected version-one fixture policy is digest-bound. Four comparison
methods use equal strategy weights (dividing within each strategy by number
of unique candidate symbols), inverse risk fraction (bounded), a fictional
opportunity score, or opportunity multiplied by fictional regime fit. These
numbers are illustrative, not validated measures of expected return.
The same independent central veto initially checks the entire batch. Only
capacity-related rejections may be downsized; stale, unapproved, crisis,
wrong identity or protective conflicts cannot be rescued by smaller size.

- Budget is the lesser of available designated cash after cash floor and
  gross reduction cost reserve, and a 10% fictional cycle limit. A restricted
  crisis phase halves the budget. No credit for sale proceeds or expected
  reduction in exposure or risk.
- Weighted targets cap each request, rounded down to cents. A bounded
  proportional shrink search uses the full joint central risk and conflict
  verifier at every probe; the final candidate set is checked again. There
  is no iterative residual redistribution or claim of global optimum.
  Cash may remain unallocated. Risk is rounded up, never understated by
  rounding; no negative cash, leverage, or shorting.
- Gross fee reserve uses a fictional 0.2% rate including requested reductions.
  The conservative post-fee portfolio is checked again for every limit before
  final selection, including trade risk compared with post-fee NAV. These are
  fixture costs, not actual Indian taxes, fees, or slippage.
- Duplicate sleeve/version/horizon/symbol candidates are rejected to avoid
  multiplying weights. Immutable inputs and deterministic ordering make the
  result repeatable. Every candidate records requested, weighted cap,
  allocated, unallocated, risk, rejection/constraint reason and exact
  attributed strategy. Central report retains conflict offsets. No transfer,
  actual allocation or fill is inferred from an offset.

## Scaling

Six fixed fictional templates: single entry, fixed two tranches,
conditional three tranches (last requires rising price), staged exits,
partial profit booking and trailing protective exit. Each plan binds
strategy/version/horizon digest, selected profile reference, symbol,
total marked-value cap, template and lot for reductions. Rounding leaves
the exact remaining cents on the final tranche. A fresh complete reconciled
observation and explicit condition evidence are required. Additional entries
require a designated exactly attributed existing holding, valid thesis,
market and trigger, and no recovery-of-loss motivation; falling-price adds
are disallowed because no validated averaging-down rule exists. A first
entry cannot duplicate an existing attributed holding. A profit booking
requires an explicit profit flag; a trailing exit requires a protective
intent. These conditions are fictional inputs, not independently validated
market evidence. Actual thresholds, trailing prices, quantities, strategy
specific templates, and order execution are not implemented.

The preview itself never consumes a tranche. Only explicit fictional
confirmation of a matching fresh centrally accepted **unmatched** amount
can advance it. Partial confirmation retains the unconsumed amount;
replay of the same receipt or observation, stale state, mismatched plan,
over-consumption and netted amounts are rejected. A distinct new
observation is needed for the next step, including a partial remainder.
No actual fill is created; the synthetic caller must supply the changed
pool separately. Durable append-only confirmation, cross-plan duplicate
prevention, authenticated approvals, and reliable restart recovery are
future ledger work. This is a pure contract, not a trust/security boundary.

## Remaining gates

Neither these fixture policies nor the earlier two-entry manifest is
approved for any actual strategy. Real financial records, actual shares,
execution, market data, realistic tax/slippage/turnover validation,
allocation-policy comparison on valid held-out samples, durable
reconciliation, real Windows testing and true owner authorization remain
unavailable. No claims of financial performance or cost savings from
synthetic test results.
