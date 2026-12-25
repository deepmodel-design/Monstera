# Integrated requirements review — 25 December 2026

**Release decision: NOT_READY.** Canonical main remains
[123b642](https://github.com/deepmodel-design/Monstera/commit/123b642da2ff3e1dc306e6ff4af9399830b9a935).
This review examines the exact cumulative pending
[PR35 head 9d465ae](https://github.com/deepmodel-design/Monstera/pull/35)
(188 tracked files, 671 previously verified offline tests). It does not
merge proposals or validate actual market output. Earlier
[requirements challenge](REQUIREMENTS_CHALLENGE.md) is preserved as dated
evidence; its initial 566-test matrix is not the current coverage summary.

Precedence: [forecast boundary](FORECAST_BOUNDARY.md) and
[cost/data amendments](CLOUD_AI_DATA_COSTS.md) govern the older
[next-generation](NEXT_GENERATION_SPEC.md) and [Lab/Trader](LAB_TRADER_SPEC.md)
designs. In particular no alternative price source, F&O, real-data paper
execution, automated orders, real-money promotions or fee commitment.
Forecast evidence, historical fixture path observations and actual
manual ledger are distinct. No raw data retention/sharing or real data
processing is allowed without a verified applicable rights basis.

## Current map

F = implemented/tested for fictional or local QA only; P = partial;
M = missing; B = real-world/external gate. All categories remain NOT_READY.
The adjacent [machine-readable inventory at the end of PR43](requirements_inventory_PR43_before_review.json)
records exact code, tests, command names and reviewed hashes per row;
PR references are evidence for changes on pending branches, not approvals.

| Requirement | Status / evidence | Remaining acceptance gap |
|---|---|---|
| Source rights and hard-deny boundary | P/B; [PR7](https://github.com/deepmodel-design/Monstera/pull/7) | Real data access and authorized derivative retention must be verified; no permissions inferred from software. |
| Four active competitors, passive Vidura, fictional league capital | F/P/B; [PR1](https://github.com/deepmodel-design/Monstera/pull/1), [PR8](https://github.com/deepmodel-design/Monstera/pull/8), [PR9](https://github.com/deepmodel-design/Monstera/pull/9) | Separate strategy/fit state on actual deployment and real Nifty comparator remain unproved. |
| Point-in-time universe, restrictions, six-month turnover | F/P/B; [PR6](https://github.com/deepmodel-design/Monstera/pull/6), [PR25](https://github.com/deepmodel-design/Monstera/pull/25), [PR29](https://github.com/deepmodel-design/Monstera/pull/29) | One-symbol historical composition is not four thousand symbols; verify complete source roster, history, delistings and coverage. |
| Exact current candle matrices and closed-bar rules | F/P/B; [PR23](https://github.com/deepmodel-design/Monstera/pull/23), [PR26](https://github.com/deepmodel-design/Monstera/pull/26), [PR29](https://github.com/deepmodel-design/Monstera/pull/29) | Native fixture windows now include seven intervals; only intraday historical composition verified, full permitted live reference and longer-horizon data unproved. |
| Publication-time financial, macro and news evidence | F/P/B; [PR27](https://github.com/deepmodel-design/Monstera/pull/27), [PR29](https://github.com/deepmodel-design/Monstera/pull/29) | Typed fictional context joined to current and intraday histories; no official source completeness or actual language-model research. |
| Immutable cases, failures, lineage and strategy versions | F/P; [PR2](https://github.com/deepmodel-design/Monstera/pull/2), [PR25](https://github.com/deepmodel-design/Monstera/pull/25), [PR26](https://github.com/deepmodel-design/Monstera/pull/26), [PR27](https://github.com/deepmodel-design/Monstera/pull/27), [PR29](https://github.com/deepmodel-design/Monstera/pull/29) | Several fixture registries exist, but a single full-cycle immutable identity across all downstream gates is absent. |
| Chronological sample feasibility, embargo and actual lookbacks | F/P/B; [PR28](https://github.com/deepmodel-design/Monstera/pull/28), [PR29](https://github.com/deepmodel-design/Monstera/pull/29) | 12 intraday holdouts are not a sufficient prospective sample; longer horizons remain explicitly blocked without real history. |
| Luna primary, Sol mandatory/sampled independent review | F/P/B; [PR24](https://github.com/deepmodel-design/Monstera/pull/24), [PR25](https://github.com/deepmodel-design/Monstera/pull/25), [PR30](https://github.com/deepmodel-design/Monstera/pull/30) | Deterministic fixture role evidence is not actual independent AI; integrate final candidate and safe review identities, preserve every reject. |
| Distribution scoring, reliability, baseline and multiple testing | F/P/B; [PR31](https://github.com/deepmodel-design/Monstera/pull/31) | 12 matched intraday fixture labels, no significance inference or independence; 48 other horizon comparisons blocked; real Nifty and prospective quality gate absent. |
| Regime, scenarios and alternative candidate geometry | F/P; [PR30](https://github.com/deepmodel-design/Monstera/pull/30), [PR32](https://github.com/deepmodel-design/Monstera/pull/32) | Candidate contract and native path stress use distinct precommits; do not equate their calculated candidates without exact cross-run identity. |
| Trailing, aggregate and gap-risk limits | F/P; [PR33](https://github.com/deepmodel-design/Monstera/pull/33) | Constructed paths and correlated capacity alternatives, no fitted path likelihood, actual positions/fills or joined prospective plan-risk proof. |
| Persistent deterioration and evidence-hold latch | F/P/B; [PR34](https://github.com/deepmodel-design/Monstera/pull/34) | Same calibration source routines, separately replayed fixture; actual threshold validation and candidate-veto linkage missing. |
| Missed alerts, separate delivery evidence, no stale resend | F/P/B; [PR35](https://github.com/deepmodel-design/Monstera/pull/35) | Separate mock notice roster does not consume calibrated model/capacity/deterioration journal; real device health, route and owner consent blocked. |
| Independent version approval, expiry and rollback | F/P/B; [PR12](https://github.com/deepmodel-design/Monstera/pull/12) | No approved real strategies; final selection cannot infer performance from forecasts or toy QA. |
| Full unique-stock workflow and source-linked MIS | F/P; [PR3](https://github.com/deepmodel-design/Monstera/pull/3), [PR10](https://github.com/deepmodel-design/Monstera/pull/10), [PR19](https://github.com/deepmodel-design/Monstera/pull/19) | Historic paper MIS is synthetic; integrated forecast lineage and real portfolio UI remain missing. |
| Private Lab worker, read-only viewer, authenticated transport | F/P/B; [PR5](https://github.com/deepmodel-design/Monstera/pull/5), [PR8](https://github.com/deepmodel-design/Monstera/pull/8), [PR10](https://github.com/deepmodel-design/Monstera/pull/10) | Loopback only; TLS, India deployment, revocation, operational availability and platform acceptance unproved. |
| 10-minute intraday, two-hour longer horizons, protected discovery | P/B; [PR17](https://github.com/deepmodel-design/Monstera/pull/17), [PR22](https://github.com/deepmodel-design/Monstera/pull/22) | Full actual universe, broker requests, CPU, evidence, independent reviews and queues need timed coverage; no production SLA demonstrated. |
| Cost telemetry, mandatory coverage, budget enforcement | P/M/B; [PR22](https://github.com/deepmodel-design/Monstera/pull/22) | No real token meter or runtime budget governor; conditional cost model is a planning estimate only. |
| Seven suitability profiles and separate actual account constraints | F/P/B; [PR13](https://github.com/deepmodel-design/Monstera/pull/13) | Fixture-only decisions; actual suitability, capital and owner-approved release remain separate. |
| Common pool, risk veto, scaling and leg attribution | F/P; [PR14](https://github.com/deepmodel-design/Monstera/pull/14), [PR15](https://github.com/deepmodel-design/Monstera/pull/15), [PR17](https://github.com/deepmodel-design/Monstera/pull/17) | Only fictional arithmetic/risk; real holdings and approved prices/costs absent, no risk transfer or averaging down. |
| Explicit actual fills, conflicts and immutable corrections | F/P/B; [PR16](https://github.com/deepmodel-design/Monstera/pull/16), [PR17](https://github.com/deepmodel-design/Monstera/pull/17) | Fictional ledger only; actual read-only import, owner controls and broker match not built. |
| Daily encrypted rolling archive and clean replacement recovery | F/P/B; [PR18](https://github.com/deepmodel-design/Monstera/pull/18), [PR20](https://github.com/deepmodel-design/Monstera/pull/20) | Only allowlisted fixture streams; full-state inventory, private Drive overwrite, migration and Windows restore remain open. |
| Independent install/update/rollback/uninstall and GUI | F/P/B; [PR11](https://github.com/deepmodel-design/Monstera/pull/11), [PR21](https://github.com/deepmodel-design/Monstera/pull/21) | Portable .pyz and .cmd verified in Linux; no signed native Setup.exe or actual Windows acceptance. |
| Real prospective forecast accuracy and exceptional net return ambition | M/B; [PR7](https://github.com/deepmodel-design/Monstera/pull/7), [PR28](https://github.com/deepmodel-design/Monstera/pull/28), [PR31](https://github.com/deepmodel-design/Monstera/pull/31), [PR32](https://github.com/deepmodel-design/Monstera/pull/32) | No real-money signals, simulated real-data trades, empirical barrier probabilities or return proof. Risk-adjusted and cost/tax return validation requires lawful separate design. |

## Integrated path challenge

The source inventory shows real fixture composition, but also an important
interface break. Historical intraday composition joins universe, native
candle windows and typed context. Calibration imports the composition's
source functions, path stress imports calibration and candidate geometry,
trailing capacity imports path stress and candidate risk primitives, and
deterioration imports calibration scoring. These are direct source
dependencies, not a single durable run. In particular, each command
constructs its own phase roster and journal; matching names and fixture
inputs do not prove a common candidate or review record. The local
missed-alert fixture constructs its own notice IDs and does not directly
consume the deterioration, capacity, or calibration journal. It currently
cannot demonstrate that a frozen or rejected candidate from those prior
gates is unable to reach a fresh preview in a genuine composed workflow.

A distinct end-to-end gate is the highest priority offline integration:
1. Precommit every candidate identity, including declared blocked scopes;
   exact profile/target/horizon/model/issue/maturity and immutable evidence.
2. Bind frozen calibration forecasts and genuine observed path rows to the
   same plan, not an independently rebuilt template. No expected-profit
   claim, fill, or target-before-stop probability from terminal scores.
3. Bind exact risk snapshot/plan and deterioration latch, review windows,
   mandatory Sol outcome and independent identity to that candidate;
   stale, absent, declined, foreign or version-mismatched evidence vetoes.
4. Construct at most a non-actionable post-restart local preview to prove
   the final boundary. No transport or real permission. Retain every veto
   and censored row; the 60-outcome provisional sample floor is not relaxed.
5. Check isolated profiles and all four horizon states, including explicit
   longer-horizon block reasons. Resume immutable phases without changing
   prior journals, tamper each identity/cutoff, and compare exact replay.

Additional P0 items: a full native historical fold per longer horizon with
sufficient legitimate independent history; real comparator and actual
prospective evaluation; full-universe case coverage with per-horizon
deadline instrumentation; token and compute budgets that cannot silently
drop mandatory reviews. The real gates cannot be solved by fixture code.

P1 offline: unified private report/viewer consuming that composed journal,
complete allowlisted backup state inventory and migration with tested
rollback, durable Trader owner review/import controls on fixtures, and
native Windows installer/clean-device acceptance. Verify any real source
and deployment explicitly before activating; conditional monthly
₹17,777.55 is not a bill or authorization. No forced strategy winner or
inferred return objective.

## Reproducible static evidence check

From the repository checkout:

    python -m monstera.requirements_audit
    python -m unittest discover -s tests -p test_requirements_audit.py -v

The read-only inventory verifies evidence-file hashes and literal CLI
subcommand definitions. It reports direct AST import edges among seven
selected modules; neither presence of an import nor a matching hash
establishes integration or actual runtime quality. Any changed or missing
listed source/test/document or missing declared command requires human
review; common-scope document drift invalidates all rows. The manifest is
a reviewed snapshot, not signed attestation. It does not execute model
fitting, access data, or certify deployment. Explicitly NOT_READY even when
all listed evidence matches. Future proposals should update the audit
deliberately, not regenerate hashes to conceal unreviewed changes.
