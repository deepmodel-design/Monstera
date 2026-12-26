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
