# Proposed local Trader suitability and portfolio-impact rehearsal

**Fictional offline software only.** No actual user questionnaire, balances,
positions, personal label, recommendations, order handling or allocation
execution. Thresholds below are illustrative software-fixture values, *not*
validated investment suitability or personal financial advice. The existing
Lab catalog authorizes no real strategy.

## Guided questionnaire contract

The future local interface will ask eight questions. For the fixture, each is
an explicit integer 0 (no tolerance/capacity) to 4 (highest hypothetical
tolerance/capacity). Missing or ambiguous answers block selection.

| Question | 0 endpoint | 4 endpoint |
|---|---|---|
| Investment horizon | Funds needed immediately | Long flexibility before funds needed |
| Liquidity capacity | Cannot tolerate illiquidity | Large liquidity flexibility |
| Loss tolerance | Cannot tolerate principal losses | High hypothetical tolerated loss |
| Financial capacity | Loss would impair essential spending | Hypothetical large capacity without essential spending impact |
| Income stability | Unstable or unavailable income | Stable hypothetical income |
| Defensive allocation | No separate reserves/defensive assets | Hypothetical substantial reserves |
| Objective | Capital preservation only | High-risk growth aspiration |
| Constraints | No equity risk permissible | Hypothetical fewer external constraints |

The software first computes appetite from the tighter of loss tolerance and
objective; financial capacity from the tightest of the remaining six inputs.
It uses the tighter of both as a ceiling. One zero input can block any equity
risk selection in this example. A return aspiration cannot override a
capacity constraint. Levels 1–4 map to Low, Moderate, High, Very High. These
are not approved production questionnaire rules; validate them independently
before any actual use.

Seven options: Default, Low, Moderate, High, Very High, Custom, and Personal.
Default requires a genuinely validated Lab recommendation and is unavailable
today. A requested preset exceeding the ceiling is rejected rather than
silently changed. Custom/Personal require a complete explicit limit set, no
looser than the ceiling, including cash floor, concentration, position count,
trade and aggregate open risk, liquidity and drawdown thresholds. Only a
fictional identifier is accepted for the private personal option; the actual
private name and preferences must never appear in public repository data.

## Version-specific selection and simulation

Proposals are immutable and digest-bound to answers, assessment, exact
constraints, predecessor and version. Separate append-only fictional selection
events reference the exact latest digest/version. A new proposal does not
silently change the previously selected fixture. Duplicate exact references
are idempotent; stale or conflicting selections and forged live authorization
events fail closed. Every selection is explicitly NOT LIVE, and there is no
actual approval or activation authority.

A designated common pool is represented by fictional cash and marked-value
lots; unrelated holdings are reported separately and never contribute to the
designated NAV or cash. Unique lot IDs and consistent stock classifications
prevent duplicate fixture contributions. The aggregate exposures reconcile
by stock, sector, correlated group, strategy, strategy/version and horizon.
Multiple sleeves in a stock share the same stock and liquidity cap. Report
cash-floor gap, aggregate open risk, unique-stock count, drawdown band and
position size versus a fractional illustrative ADV bound. Per-trade risk
is a constraint for the later central veto; no trade proposal is generated.

Profile-change impact compares the previous and explicit successor using the
identical pool. It calculates overlapping excesses; do not sum them as a sale
amount. Existing holdings remain unchanged, with reviewed protective exit
rules retained. Fixture risk-increasing decisions are blocked on relevant
breaches or drawdown reduction/pause. Actual risk increases are always blocked.
No automatic forced sale, orders or unvalidated allocation. The proposed
rebalance is a quantified review of excess exposure, not an execution plan;
conflict netting, order-size simulation, central risk/crisis veto and
deterministic allocation/scaling remain separate tested milestones.

## Run locally

```
python -m monstera.cli trader-risk-fixture --state-dir runtime/trader-risk-demo
python -m monstera.cli trader-risk-status --state-dir runtime/trader-risk-demo
```

The synthetic demo uses abstract units, not actual money or holdings: designated
NAV 1000, external unrelated value 900, three unique designated stocks across
four lots. Two sleeves overlap one symbol. The current fixture selection
remains Very High; a newer Moderate proposal is visible but not silently
selected. The impact report uses the same pool, shows overlapping constraint
excesses, and contains no orders. Repeat runs are idempotent.

## Still gated

Separate local private UI and genuine suitability evaluation/authentication;
validated Lab strategies and allocation blends, risk veto/crisis/recovery,
per-trade size and conflict netting, confirmed fill reconciliation, backup and
restore, Windows installer and deployment tests. All actual broker and data
rights checks, owner decisions and account access are outside this proposal.
