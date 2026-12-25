# Proposed offline Lab-to-Trader catalog contract

This is an isolated **fictional contract rehearsal**, not a validated strategy,
real-money approval authority, candidate transfer or Trader execution engine.
The existing forecast-only production boundary overrides older paper-league
requirements. Nothing from this catalog becomes an actionable recommendation.

## Package identity and compatibility

A strict versioned JSON envelope binds profile, horizon, strategy identifier,
version, explicit predecessor digest, validity window, contract implementation
SHA-256, bounded non-executable model descriptor, cash-equity configuration and
evidence summary. Each component has its own canonical digest; the package
digest binds all components and the lineage. A different model, config or
evidence requires a new package/version; an existing version cannot be changed.
Four active profiles and their exact candle intervals are checked; Vidura is
a separate passive comparator. No F&O, leverage, shorting, external AI, order
execution or veto bypass is supported. No raw market data, arbitrary code,
credentials, personal risk profile or portfolio information is stored.

The recorded implementation digest references this particular contract source,
not certified executable model code. Only matching local contract revisions
can register new packages. Historical versions and their rejection records
remain readable and are not overwritten. Hashes verify identity/integrity,
not real data rights, model correctness or publisher/owner authorization.

## Evidence and committee rehearsal

The evidence schema has separately ordered training, calibration, holdout and
prospective dates/counts; horizon-specific fictional benchmark and costs;
predeclared plan/evaluator hashes; net after costs/taxes, benchmark excess,
risk-adjusted excess, stressed result and risk breaches; challenger/rejection
counts, holdout/evaluator and multiple-testing controls, and allocation-blend
validation flags. A three-calendar-month minimum prospective window and
horizon-specific **example** independent observation thresholds are checked.
Thresholds and all values here are fictional test inputs, not empirically
validated production gates. A long-horizon candidate may require much longer
than three months to obtain sufficient independent matured observations.

Every request is an explicitly named fictional approval rehearsal tied to the
exact digest and version. No assertion, favorable synthetic metrics or
fictional owner consent can grant approval. All such reviews record DENIED
with reasons; an attempt to append an actual approval event is rejected on
journal replay. An old version is marked superseded in new reviews; prior
review results remain immutable. Repeated identical requests are idempotent.
The default catalog view exposes empty ready/approved lists, with research
details only by explicit request.

## Reproduce offline

```
python -m monstera.cli strategy-catalog-fixture --state-dir runtime/catalog-demo
python -m monstera.cli strategy-catalog-status --state-dir runtime/catalog-demo
python -m monstera.cli strategy-catalog-status --state-dir runtime/catalog-demo --details
```

The fixture registers four active profiles x four horizons = 16 distinct
packages, and 16 denied version-specific review records. Repeating the same
fixture does not add records or erase rejection history. Default views do not
write to an absent/existing catalog. Tests cover exact digests, changed model,
unauthorized scope, missing/overlapping evidence, expiry, insufficient samples,
a good-looking fictional candidate still failing, duplicate references,
superseded versions and forged approval records.

## Remaining gates

Real forecast validation and provenance require authorized, rights-compliant
market inputs, independent evidence and measured sample adequacy, source
completeness, robust holdouts and real cost/quality/SLA checks. Production
package transfer must separately verify actual executable/model/config hashes,
trusted signing, exact compatibility, independent selection/validation including
allocation blends, consent and approval authentication; no production
authorization or real acceptance path exists yet. The public repo contains
only this offline synthetic contract and test evidence. Future Trader
allocation, crisis veto, signals, fill reconciliation, attribution, encrypted
backup/restore and Windows UAT remain separate. No order route is added.
