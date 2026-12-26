# Derived fictional history index (proposal, NOT READY)

The durable confirmed-history cache is built only from an inspected, verified
fictional reconciliation Ledger. Original Fill.action_ref can be null after
a reviewed manual match; the effective action reference is retained separately.
Unmatched, rejected and voided fills do not enter the confirmed index. Rebuilding
an index never edits the source journal. Opening a cached index requires matching
source journal head/event count and an exact streaming comparison with the
authoritative state. Foreign paths, wrong filters/cursors, extra rows and corrupt
rows fail closed. The cache supports at most 100 records per page and explicit
source/filter-bound keysets.

This first step still replays the bounded legacy journal and materializes its
authoritative state to establish provenance. It neither removes its existing
safety cap nor establishes two-million-fill single-workspace acceptance.
The real authenticated Trader route, migration/restore and scalable authoritative
journal remain separate work. No actual data, broker, orders or new spend.

Focused test command:
`python -m unittest discover -s tests -p test_verified_history.py -v`

## Optional authenticated Trader view
The existing fictional Fill history tab links to `/fixture-index`. Build the
derived cache explicitly with the existing `build(Ledger(root), root /
"fixture-confirmed-history.sqlite3")` interface. GET does not create a cache.
The endpoint requires the same private loopback session as all Trader tabs,
verifies the complete workspace and derived history, and displays at most 100
rows with source-bound filtered keyset navigation. Missing, stale, corrupt or
foreign cache evidence fails closed. Original and effective action references
are rendered separately. The existing history table also uses bounded row
retention, although its source projection is still the full verified replay.
This does not remove the authoritative journal cap or establish end-to-end
million-event scalability.
