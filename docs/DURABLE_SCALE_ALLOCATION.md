# Durable allocation, scaling and reconciliation integration (offline proposal)

```text
python -m monstera.cli integrated-fixture --state-dir <new-private-fixture-dir>
python -m monstera.cli reconciliation-status --state-dir <same-fixture-dir>
```

The integration uses the existing separate fictional reconciliation journal,
not a parallel fill store and never the actual ledger or Research Lab. The
demo compares two non-executable fictional strategy plans, uses an
opportunity-weighted candidate allocator, then recomputes the independent
central veto and converts only the surviving unmatched values into whole
fictional units. It imports explicit synthetic evidence and repeats those
imports to show idempotency. Reopening is read-only; no orders, real data,
real fills, approval, actual accounts, or paid service.

## Plan and source integrity

- Register the exact fixture plan digest against the selected fixture
  profile. Overlapping same strategy/version/horizon/symbol/direction/lot
  plans and reused references are rejected. A registered sleeve cannot
  be bypassed by an ordinary unlinked batch. Retired plan identity remains
  reserved; successor-plan approval is deliberately deferred.
- Preview using current reconciled pool, fresh observation, bound strategy
  and profile, stage and remaining capacity. Store the original intent,
  conditions and preview digest in the same journal event as the central
  source, allocation, priced whole-unit action and prior crisis state.
  Replaying a batch reconstructs the preview and checks the exact link.
  A no-action preview does not consume capacity or assume a fill.
- Three fixture admission paths: an individually scaled plan, independent
  allocation, or a joint scaled allocation batch with multiple increase
  plan previews plus optional ordinary reductions. Each recomputes the
  central veto against the latest replayed pool and crisis state. The
  allocation report stores policy, candidates, deterministic sized inputs,
  source hashes and gross/remaining values. The journal validates allocated
  amounts and exact inputs against central results, captures even unallocated
  original references, and refuses duplicate or stale references. Only the
  combined approved fixture capacity is reserved; there is no credit for
  tentative sells or conflict offsets.
- The plan stage is consumed **only** by explicit imported/review-matched
  fixture fills that were admitted to the exact linked action. The first
  source and allocation reports never themselves count as execution.
  Each fill identity is globally unique across plans. Split fills of the
  same action/observation can accumulate without falsely requiring a new
  quote mid-action, and cannot overrun reserved value or tranche cap.
  Fill application and scale-state derivation occur in a single append-only
  event, so interruption before commit changes neither accounting nor plan.

## Expiry, corrections and review

A link closes automatically when its entire priced quantity has been
confirmed; an expired/skipped/missed action with remainder needs explicit
review closure before the remaining tranche can be reconsidered. A fresh
observation and new intent are required. Late evidence on an explicitly
closed link is an unresolved exception, not silently allocated twice.
Late unlinked evidence from a historical action that affects a registered
sleeve records the fictional fill but pauses the plan for review.

A void retains original consumed history and marks the plan review required
instead of silently rewinding or recreating a stale signal. A reviewed
retirement preserves this record and never re-enables the retired plan.
Unclosed links, review-required plans, missing data, pending actions and
unresolved reconciliation block new fixture risk. Exact-quote matching,
quantity/time window and audit history remain the previous ledger rules.

## Limitations

Pure fixture templates and scores are not validated investing strategy
rules. Real-world slippage/different prices, holdings imports, successor
plan migration, actual data rights, real cost and tax calibration,
authenticated review, signed sources, verified encrypted backup and
Windows execution remain unresolved. Journal hash chain is tamper-evident,
not proof of authorization. This is not a real trading or investment tool.
