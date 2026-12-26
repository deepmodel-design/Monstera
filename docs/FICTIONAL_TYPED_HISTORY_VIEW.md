# Typed risk history — explicit authenticated portable fixture preview
Review-only. Existing approved-only default displays no fictional data and serves no typed route unless explicitly configured. Typed history accepts only the named fictional journal and independent authority pair plus a distinct caller-retained exact receipt. Every HTTP request verifies the store against that pinned receipt, then returns only eligible confirmed fills from current semantic state. Effective action and original raw action reference are kept separate; no rewriting evidence. A cursor binds receipt and filters and must name an existing eligible confirmed fill, timestamp and ref. Max 100 rows, bounded heap selection of limit+1 keys; no unbounded response; exact matching count. Current implementation scans verified in-memory state and cold-replays journal for each request; this is not yet the durable indexed high-volume UI and no performance claim for 2M changing fills.
Actual /fixture-typed-history read-only route in existing TraderHandler uses the established loopback, origin, session cookie, security headers, output escaping and mutation refusal. Default route 404 when not explicitly configured. Missing/stale/corrupt/invalid source or cursor shows no evidence. Existing approved home links only to explicitly configured fictional view. No real data, forecast orders, broker integrations or live strategy promotion. Explicit optional portable flags typed-journal, typed-authority, typed-receipt all required together (small caller receipt); installed program path disjointness checked. Package static module closure includes typed receipt/journal and checkpoint modules. Windows native setup UI is not claimed to expose typed flags or accepted on device.
Actual verified tests: 8 typed-risk focused tests (multi-position, concurrency and bounded keyset, stale/malformed cursor, independent counts, detached rows); 10 existing actual authenticated viewer tests; 2 new actual installed portable HTTP typed-route tests (real authenticated loopback requests, five successive pages totaling nine filtered records with no duplicates, unauthenticated 401, POST 405, default route 404, stale receipt refuses evidence, invalid limit fails closed, exact source journal/authority/caller receipt SHA unchanged, nonexistent legacy root not created); 7 existing Trader portable tests incl dependency closure and all ten installed fixture tabs; 3 native setup tests. Total 30 relevant local tests passed. No full-suite or remote CI claim for this branch yet. Next improve single verified indexed history across semantic source without rescanning; native UI and large confirmed fill integration need full acceptance.

## Session-index proposal (stacked, review-only)
The preceding description is the exact original scan-path baseline. This
proposal replaces per-HTTP-request cold replay on the explicit typed route
with one lazily initialized, serialized session worker. The independent pinned
receipt and the two named authoritative files remain the source of truth. A
private SQLite temporary derived database is rebuilt only from the locked,
verified semantic state, not persisted or loaded from an untrusted external
file. It spills to disk as needed and is closed on shutdown; restart performs a
new cold verification and build. It is not a durable third authority, not
shared between sessions, and not a new public/live data path.

- Source checks on each request: exact caller-pinned receipt, independent
  authority with no prepared intent, existing journal lock and SQLite
  data-version/tail verification, unchanged source path/file identity and
  size/mtime/ctime before/after the read. A changed or replaced source refuses
  further access in the old session rather than automatically adopting a new
  receipt. Source or query failures discard the derived cache. A same-user
  attacker capable of manipulating both authorities/process memory or file
  metadata is not covered by a tamper-proof security claim.
- The worker owns its SQLite connections for their full lifetime. Concurrent
  HTTP requests are serialized before worker submission, avoiding cross-thread
  connection use or an unbounded queue of submitted index operations. Only the
  explicit loopback, authenticated GET route is available; no writes to
  source databases are performed by successful reads. Default route remains
  absent. A new explicit launch and independently retained receipt are
  required after a genuine source advance.
- All eight exact symbol/strategy/horizon filter masks have composite keyset
  indexes and materialized group counts. Each page uses indexed cursor
  eligibility and at most limit+1 rows; counts need not scan confirmed fills.
  Projection retains immutable original raw action references separately
  from effective reviewed action references, excludes voids/exceptions, and
  orders same-tick fills deterministically by reference. The original
  direct history scan remains an independent reference implementation.
- Local tests cover exact equality across all eight masks, query plan without
  a temporary sort, detached results, original/effective refs, manual match,
  void and same-tick order, cold/warm distinction (one cold replay for 12
  concurrent warm reads), forged/foreign cursor, source replacement,
  stale/tampered source, pending receipt, closed viewer, and real installed
  HTTP refusal after a genuine later fixture append. The actual installed
  5,000-fill/80-page benchmark is documented separately in
  FICTIONAL_TYPED_HISTORY_INDEX_SCALE.json. On the exact installed package, 50 all-history pages took 2.8797 s (including 2.7039 s cold first request; warm median 2.8 ms, max 11.4 ms) and 30 filtered pages took 0.0922 s (warm median 2.7 ms, max 5.5 ms). All 5,000/3,000 refs matched independently with no duplicates; journal/authority/caller receipt SHA unchanged. Local focused suite: 28 tests passed, including 6 new index tests and 3 installed typed-route tests.

Remaining: the cold semantic replay still keeps actual state in memory and
must be validated at multi-million **changing** fill scale; the index itself
is session-local, not a durable reusable cache. This is synthetic portable
application evidence only, not owner-device/native Windows acceptance,
production readiness, a financial strategy result, or real market data.
