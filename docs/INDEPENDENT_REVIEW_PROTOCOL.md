# Independent case review protocol — proposed fictional implementation

**Not Ready. No actual AI/model calls, real data, strategy approval, or live
signals.** This proposal verifies orchestration and durable evidence using
explicit Luna/Sol role doubles only. It does not establish actual reasoning
independence, diagnostic accuracy, model quality, or real-world latency.

## Run the proposed protocol
Use a fresh private test directory. A repeat with the identical fixture roster
resumes idempotently, while a changed roster is refused.

```sh
python -m monstera.cli review-fixture --state-dir runtime/review-demo --targets 3
python -m monstera.cli review-status --state-dir runtime/review-demo
```

The command computes the existing toy ridge fits for each independent active
profile × horizon × target; it precommits the report/forecast fingerprint,
model version and issue/deadline. Its objective quality flag is derived from
the predeclared holdout MAE/Brier comparator and positive expected-return gate; the candidate priority
from the numerical gate. It adds explicitly named QA-only cases for routine
success, uncertainty and potential false rejection. The source/chronology/risk
flags are fictional test assertions, not verified live-market or portfolio
checks. Vidura is passive and has no active review cases. The original
forecast-only journal and model pipeline are unchanged: this is a separate
executable adapter demonstrating binding to fitted outputs, not a new
operational qualification path.

## Precommit, accountability and selection

- A sealed roster has exactly one case per profile/target/horizon; includes
  evidence fingerprint, model version, issue/deadline, typed objective
  source/chronology/quality/risk checks, and independently set priority.
  Intraday deadline at most 10 minutes, others at most two hours, using the
  fictional case clocks. Policy version, check names, and seed sealed before
  first primary phase. No hard shortlist ceiling in the protocol; the demo's
  1–20 targets is a fixture bound only.
- The primary attempt carries the exact case fingerprint, role, time,
  disposition, and opaque artifact fingerprint. A hard objective veto
  remains a veto under every reviewer result.
- Every roster-mandatory case and any primary final, uncertain, or potential
  false-rejection case receives a required-review record. Missing primaries
  cannot erase roster-mandatory coverage. Select reproducibly by hash ranking
  using the sealed seed, separately per active profile/horizon and per
  **routine success / ordinary reject** pool; ceil(n/10) for each nonempty
  valid ordinary pool. An absent/invalid primary is not a routine success;
  that case is explicitly unqualified. No group shares numerical model state.
- Sol role evidence must bind the exact primary fingerprint, use a different
  artifact, and land within the fictional deadline after/on the primary time.
  No late, stale, peer, malformed, duplicate or foreign result can qualify.
  Invalid typed submissions remain in the recorded phase and are marked
  invalid; structurally malformed, duplicate, or foreign batch input is
  refused before commit (no untrusted payload stored). An omitted phase leaves
  the cycle pending; an omitted required case after phase closure is unresolved.
- A valid disagreement calls for one correction bound to the exact prior review
  digest. Different corrected artifact, later timestamp, mandatory exact
  re-review (even if correction changes disposition). Missing correction or
  review is unresolved, repeated disagreement is unresolved after two total
  primary attempts. Uncertainty is not approval even if the reviewer agrees.
  Required correction coverage stays visible when the correction is absent.
- Five append-only events (roster and four complete batch phases) seal sorted
  canonical typed records, including rejects, invalid typed results, sampled
  coverage and corrections. Missing results are reconstructible from the
  roster and phase. Replayed state verifies hash chain, exact policy/fields,
  immutable phase ordering and deterministic selection. Identical reruns
  are idempotent; foreign roster or phase, changed committed payload,
  out-of-order phase and invalid semantic replay are refused. Hash chaining
  is not protection against a user capable of replacing/rebuilding the
  whole database; an externally anchored authenticated journal remains needed.

The status output reports exact pool denominators, required vs valid reviews,
per-case objective vetoes, attempt/review counts, disposition, phase findings and exact missing/mismatch/deadline/reuse reasons.
Only after all four phases is any case labelled `fixture_candidate_reviewed`;
always `promotion_allowed=false`, `model_calls=0`, `real_approvals=0`.
A missing review never becomes agreement. There is no provider or portfolio
integration and no external communication or expenditure.

## Remaining gates
Actual complete universe/candle/context validation, risk checks independently
derived from validated data and scenario/leg plans, trusted objective priorities,
precommitted production sampling seed and independently qualified reviewer
identity/outputs, malformed-result accounting and metering across actual API
technical retries, real provider/data rights, budget/latency quality proof,
secure storage/retention, full forecast registry integration and prospective
validation remain unresolved. No missing evidence may be replaced by a
fictional assertion. The existing toy shortlist by itself remains a numerical
research screen, not a reviewed or deployable candidate catalog.
