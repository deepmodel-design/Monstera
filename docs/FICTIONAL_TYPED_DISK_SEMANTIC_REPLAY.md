# Review-only disk-backed cold semantic replay proposal

This is a separate offline verifier, not a replacement for the operational Ledger,
a durable checkpoint authority, indexed installed viewer, or production path.
No real market data, broker connectivity, actual orders or spending are required.

## What changed

- The original typed journal and this verifier share a single exact chain replay
  routine: mode/identity, append trigger definitions, sequence, canonical event
  body, hash link, segment anchors, exact independently retained count/head and
  all reference reconciliation event semantics. The source receipt DB must contain
  the caller's exact receipt and no pending write. A stale or foreign source fails.
- The verifier acquires authority then journal reserved writer locks, opens the
  existing source journal without create permission, and checks source path
  fingerprints before and after. Neither source file is modified. No automatic
  recovery or adoption occurs.
- Historical actions, dispositions, imports, confirmed references, reconciliation
  exceptions, deduplication keys and review references are stored in a private
  temporary SQLite database with an 8 MiB page cache target. Its transaction and
  all derived data are discarded on close. It is not a durable source of truth.
- Derived quantity counts and open-action index are disk-backed. Backdated
  additions and explicit voids now rebuild through the same AccountingBook
  semantics, using SQL chronological order (time, increase/reduce, fill ref)
  and a single extra-row merge rather than an in-memory full correction tuple.
- The independent result includes final source receipt, exact final accounting
  snapshot, collection counts and deterministic streaming semantic SHA-256 over
  sorted historical maps/sets and the core state. The digest is a comparison
  artifact, not permission to skip full cold verification.

## Deliberate restrictions

The scope is ordinary non-integrated fictional reconciliation, including
admission, disposition, delayed and backdated import, conflicts, reviewed
matches/dismissals and voids. Integrated scale/allocation events fail closed.
More than 1,000 concurrent live lots, open action references or accumulated
crisis review references fails closed; active accounting stays in memory. The
bound is a prototype resource boundary, not a new business limit. Input events
retain the original size bound. Corrections still require a complete
chronological accounting rebuild; repeated historical corrections may be slow.

No persistent checkpoint adoption, warm mutation path, installed HTTP viewer
integration, native owner-device acceptance or multi-million changing-fill
validation is claimed. The original source path and all legacy limits remain
unchanged.

## Verification

Run focused tests:
```
PYTHONPATH=. python -m unittest discover -s tests -p test_typed_disk_semantic_replay.py -v
```
Run reference-versus-disk cold benchmark using actual admitted overlapping
positions and partial exits:
```
PYTHONPATH=. python benchmarks/typed_disk_semantic_replay_scale.py 5000 evidence/typed-disk-semantic-25000-fills.json
```
The benchmark verifies independently computed cash/NAV, exact source count and
head, collection counts, final snapshot and semantic digest. Reference and disk
cold runs occur in separate processes. Resource measurements are process RSS
observations, not proof of a fixed physical-memory bound.


### Observed 25,000 changing fills (26 December 2026)

The full reference-versus-disk run completed 5,000 mixed cycles, 25,000 confirmed
fills, 40,001 typed events, 15,000 admission batches, and 5,000 partial closes.
Independent cash/NAV arithmetic, exact source receipt and head, collection counts,
accounting snapshot and streaming semantic SHA-256 all matched. See the linked
`FICTIONAL_TYPED_DISK_SEMANTIC_25K_SCALE.json` for reproducible evidence and code
hashes.

| Cold metric | Reference | Disk |
|---|---:|---:|
| Linux process-local VmHWM | 93,152 KiB | 32,340 KiB |
| Wall seconds | 12.900 | 22.302 |
| Scratch allocated page bytes | n/a | 39,542,784 |

The local Linux process high-water memory was 65.28% lower. Cold wall latency
was 72.88% higher. The recorded rusage maximum includes possible inherited
pre-exec high-water memory and is not the basis of the process-local comparison.
The 105,918,464-byte source journal was replayed fully, not replaced by clocks or
a precomputed checkpoint. This is one shared-host result, not an SLA or a claim
of fixed memory use for arbitrary inputs.

Next steps: move actual warm mutation/reconciliation into disk-backed
transactional state; integrate and test scaling/allocation history, then
verify a persistent checkpoint design against independent receipts and exact
source suffixes. Only after that, exercise million-scale changing fills using
the actual installed viewer and native owner-device acceptance.
