# Experimental segmented fictional journal

A deliberately isolated storage experiment. It accepts a single explicitly
fictional scale-event type, not Ledger fills, orders, market data or actual
signals. Existing Journal, Ledger and backup caps are unchanged. SQLite
transactional append batches (maximum 4096) and segment heads every 4096
events. A cold open verifies all canonical payloads, sequence and hashes in
a streaming pass. A changed SQLite data_version forces verification while
holding the write transaction; the expected previous head rejects stale
writers. An invalid batch changes no state. The chain is tamper-evident,
not tamper-proof; hashes and checkpoints are not signatures or trust
anchors. Only the named fictional journal is accepted; explicit creation
refuses an existing file.

This prototype does not yet implement semantic checkpoint serialization,
authoritative Ledger operations, multi-journal coherent backup/restore or
full native application scale. Do not replace existing safety caps until
those transitions have independent regression evidence.

## Isolated local stress evidence, 26 December 2026

Linux cloud synthetic-only benchmark using
`PYTHONPATH=. python evidence/segmented_fixture_scale.py --state-dir <new-empty-dir>`:
2,000,000 persisted typed stress events in 488 complete segments (plus
the last partial segment), 40.381 s append/build, 18.203 s independent
full verification, 19.188 s cold verified reopen, 751,849,472-byte
database, 19,584 KiB process peak RSS, SQLite integrity check OK.
Four isolated tests passed (batch atomicity, restart, concurrent stale head,
tampering, foreign file). These are storage-scale results, not replay or
validated trades, and do not establish application-wide performance.
