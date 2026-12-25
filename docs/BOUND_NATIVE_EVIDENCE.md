# Shared native evidence chain — offline only

A distinct journal composes the actual existing path freeze (including
calibration fit/distributions), path observation (including maturity labels),
calibration assessment and native deterioration monitor. It does not rerun a
different candidate roster to stand in for that evidence. All 144 historical
intraday plan alternatives and 36 explicitly blocked other-horizon rows
remain visible; 12 underlying holdout cohorts are not 144 independent samples.

Each bound historical candidate records profile, target, horizon, exact
issue/maturity, cohort, forecast/digest/version, issue source/prefix/snapshot,
template/geometry, label/path and the shared assessment and its own profile
monitor hashes. The path freeze and observation are sealed before scoring;
on resume the source is recomputed and the sealed phases must match exactly.
Missing/foreign/reordered rows or changed plan geometry cause failure; missing
maturity data retains the censored roster and the existing monitor data hold.
No late or historical observation becomes an actionable signal. All candidates
remain explicitly NOT_READY, with the 60-sample floor, fictional-only and
historical gates and missing risk/review binding as separate veto reasons.

Run the real entry point without credentials or external data:

    python -m monstera.bound_evidence --state-dir bound_fixture
    python -m monstera.bound_evidence --state-dir bound_fixture --phase status
    python -m unittest discover -s tests -p test_bound_evidence.py -v

Use a different directory for another variant. A hash is an identity check,
not third-party attestation; this command constructs its own synthetic
inputs and verifies their exact sealed replay, not arbitrary imported
reports. It makes no estimate of live performance, independently reviewed
quality, costs, fills, profits or path probabilities. This step deliberately
does not bind a current risk snapshot, final independent review, restart
or delivery adapter. Those require a separate composed contract;
no candidate, preview or real action is permitted here.
