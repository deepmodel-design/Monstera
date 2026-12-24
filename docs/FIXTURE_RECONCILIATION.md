# Durable fictional reconciliation ledger (offline proposal)

Run both commands with the **same** new private fixture directory:

```text
python -m monstera.cli reconciliation-fixture --state-dir <fixture-dir>
python -m monstera.cli reconciliation-status --state-dir <fixture-dir>
```

The first creates a synthetic starting cash balance and rehearses a model
action, acknowledgment, delayed partial fictional fill and duplicate import.
The second opens the journal read-only and reconstructs the exact same
state. Reopening an existing populated demo does not fabricate more fills.
No real broker data, credentials, personal portfolio, actual strategy
approval, order, transaction or actionable investment recommendation.
Nothing is uploaded or written into the existing ActualLedger or Lab archive.

## Audit and gates

- Separate append-only SQLite journal and application-level hash chain.
  Every batch contains the prior crisis-state digest, exact pool and
  observation, strategy/version/horizon and selected profile references,
  complete fictional central risk report/digest, original intent digests
  and resulting whole-unit quantity from the unmatched value and explicit
  fictional quote. No netted quantity can become an action. Batch source
  references and intent IDs cannot be reused. Concurrent changes use a
  journal-head compare-and-append lease; unsafe commits fail.
- Central risk is independently evaluated from reconstructed fixture
  accounting and observation before any action is recorded. Crisis state
  survives restart, including an empty shock batch. Open actions or
  unresolved reconciliation exceptions prevent a new increase batch;
  reductions reserve only designated held units. A gross cash reservation
  conservatively includes fixture fees and no hypothetical sale proceeds.
  Expiry is tracked using an explicit monotonically advancing fixture clock.
  A stale observation or unresolved discrepancy is never a fresh risk
  authorization. No actual strategy is eligible.
- Pending, acknowledged, skipped, expired, missed, partial and filled
  statuses distinguish the model action from separately imported synthetic
  execution evidence. Accepting or viewing never implies a fill. Historical
  evidence may be imported days later only when execution occurred within the
  original action window. Old actions cannot be accepted after expiry.
  Unfilled/expired/voided quantities are not new actions.
- Exact fill identity with same economic content is idempotent even if
  imported later. A different payload with the same identity remains an
  explicit conflict; the first confirmed record is not silently overwritten.
  Unmatched or wrong-price/quantity/attribution records remain exceptions.
  An explicitly reviewed match or dismissal records reason/reference,
  never silently changes evidence. The exact-quote gate is an intentionally
  narrow fixture contract; real trade reconciliation must model slippage
  without discarding verified execution evidence.
- A void is an appended correction, not deletion. The original fill remains
  inspectable and cannot be re-imported; dependent accounting must still
  reconcile (void dependent reductions first). Read-only status includes
  counts, journal head and reviewed correction history. No raw data, secrets
  or third-party sharing.

## Accounting

Confirmed fictional fills alone affect cash, fees, designated lot quantity
and attribution by strategy, exact version and horizon. Reductions reference
a precise existing lot, not an unrelated asset. Rebuilding uses execution
clock order with deterministic fixture ties (increases before reductions,
then reference). No negative cash or selling more than held. Partial basis
allocation rounds down to cents, final sale consumes remaining exact basis.
Fees are embedded in opening basis or reduction proceeds. For this fixture
only, marks use the purchase price and remaining risk is an illustrative
fraction, not live prices. NAV must reconcile exactly to opening cash plus
realized and unrealized profit/loss; strategy breakdown and recorded fees
remain separately visible. No actual valuation, tax calculation or risk
calibration is implied.

## Remaining gates

This is a bounded synthetic local ledger with read-only reporting, not
production-ready. Persistent scaling-plan receipt deduplication across
plans, allocation report integration, version/profile migration and robust
late tradebook/holdings reconciliation including realistic differing
execution prices are future work. The fixture limits reserve all pending
actions before another increase batch; no optimal capital reuse.
Journal history is tamper-evident, not a signed security boundary. A
privileged actor could reconstruct it; actual owner authentication, signed
source validation, encrypted verified backup/restore and Windows acceptance
remain pending. Real data access, actual trading, market accuracy, paid
services and release readiness remain unauthorized/unverified.
