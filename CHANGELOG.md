## Proposed: fictional quote-aware exit capacity (26 Dec 2026)

- Fix: derive reduction capacity from confirmed designated holding quantity times the explicit fixture execution quote, not the obsolete purchase mark. Persist and revalidate the quote/quantity binding during journal replay; retain legacy notional-only previews and old journal compatibility.
- Preserve: independent attribution, duplicate/import rules, cash and market/crisis vetoes, no overselling or real execution. Allocation carries the same bound; existing fail-closed backup validation includes this narrow field.
- Test: profitable full/partial, loss-making full, protective crash exit, allocation, oversell, wrong lot, forged capacity, and read-only Trader view. Full regression pending before review.
- Known limits: 100,000-event/64 MiB journal cutoffs and UI history latency remain separate scale work. Synthetic QA only; no production readiness.

# Monstera project progress and changelog

> **Current production-scope amendment (24 Dec 2026):** [Forecast-only data-purpose boundary](docs/FORECAST_BOUNDARY.md) supersedes earlier real-market paper competition, virtual capital/returns and alternate-feed assumptions. All paper artifacts below are historical or fictional software QA only. No real Kite data may enter a paper ledger. The production Lab remains blocked pending data rights, exact source quality and real workflow timing; no strategy promotion is authorized.

This is the plain-language team record. Source commit history is authoritative for code. Each future accepted change should list date, author/PR, added/changed/removed/fixed, tests, limitations and next step. Proposed work is never marked complete.

## 2026-12-24 — validated offline baseline
**Completed:** Seven software modules; four independent active profiles plus Vidura; fictional universe, data contracts, agent emissions, backtesting, local dashboard, paper league, persistent recovery and safeguards. 326 automated tests; 60 fictional sessions, 960 research runs, 16,032 events. [Baseline QA](docs/EXTENDED_QA.md), [commit](https://github.com/deepmodel-design/Monstera/commit/dee2723d2a41fce6bab97935b44704618a8b4a9c).
**Not completed:** real market data access/licensing, actual 10-year validation, prospective three-month paper trading, cloud service and Windows installer. Fixture tests are not evidence of financial profitability.

## 2026-12-24 — requirements and collaboration
**Added:** [Next-generation specification](docs/NEXT_GENERATION_SPEC.md) and [contribution guide](CONTRIBUTING.md). Includes cloud-first paper research, configurable equal virtual portfolio capital, independent strategy discovery, immutable failed-experiment history, market regime testing, workflow/MIS views and safe Windows upgrade design. These are approved development requirements, not completed software.
**Added:** Cross-AI project protocol, plain-language team guide and progress record.
**Next:** implement league configuration/profit ranking, then strategy labs and selection validation, real workflow funnels/reporting, private backend/viewer, installer/updater, data audit and authorized historical validation. See [open issues](https://github.com/deepmodel-design/Monstera/issues) and [proposed PRs](https://github.com/deepmodel-design/Monstera/pulls). No real trading or per-paper-trade notifications.

## Next-generation milestone 1 — configurable fictional league
**Added:** New paper leagues start with equal INR 50,000,000 virtual capital; optional whole-INR opening capital; existing sealed capital inferred from its original journal. Different capital requires a new experiment.
**Changed:** Paper scoreboard displays net profit, active profit rank, and drawdown eligibility alongside risk-adjusted rank; passive Vidura is a comparison, not an active winner. Historical fixtures and risk constraints remain intact.
**Tests:** 332 unit tests, archived 60-session journal verification and new 12-session recovery/accounting audit. [QA report](docs/MILESTONE_01_LEAGUE_QA.md). General software QA only; no real price history or new strategy profitability established.
**Next:** isolated strategy-card registry, candidate comparison and rejection archive.

## Next-generation milestone 2 — strategy research lab (proposal)
**Added:** independent, versioned strategy cards and regime blends, bounded proposal/refinement grammar, price-only chronological replays, stressed costs, probability calibration, immutable failures, disjoint holdout reservations and recoverable batches. New local strategy lab tab displays actual test jobs, detailed cards, fold results and graveyard; bounded background CLI cycles advance each profile independently.
**Changed:** dashboard development version 2.8.0-dev. No change to deployed profile decisions or active risk limits. No synthetic candidate can replace a portfolio model.
**Verified:** 347 offline tests and 20 fictional lab batches; 60 candidate evaluations, 120 ordinary and 120 stressed replay folds. All 40 challengers rejected on test gates; zero operational promotions. [Lab documentation and QA](docs/STRATEGY_LAB.md).
**Next:** deeper stock-funnel and MIS reporting, private cloud job deployment/viewer, data coverage and licensing audit, installer/updater tests. This is proposed on a review branch; not installed or real-market validated.

## Next-generation milestone 3 — live workflow funnels and MIS (proposal)
**Added:** per-competitor event-driven stock funnels with actual candidate counts, status and drill-down; daily and filtered paper-portfolio MIS, trade blotter, positions and CSV export. The local dashboard reports committed data and labels in-progress/interrupted work separately.
**Verified:** 359 offline tests, Chromium reporting QA, CLI smoke, 300 existing fictional daily rows and 15 fills reconciled without changing old journals. [Workflow/MIS QA](docs/WORKFLOW_MIS.md). Four fictional securities only; no actual market scan or profitability claim.
**Next:** private cloud job transport and viewer, data audit, Windows packaging. This branch is a proposal, not a production deployment.

## Expanded Lab + Trader design (proposal, 2026-12-24)
**Proposed requirements:** [Separate Research Lab and local Trader specification](docs/LAB_TRADER_SPEC.md), including catalog and explicit approval, risk profiles, allocation, scaling, crisis protection, feedback, delayed reconciliation and separate future compliance gates. No new implementation, real market testing, or order functionality. Existing Lab work remains intact; private personal settings are excluded.

## Next-generation milestone 4 — private Lab worker / read-only viewer proof (proposal)
**Added:** Bounded fictional paper and independent strategy research worker, portable exclusive lease, durable job state/recovery, atomic allow-listed snapshots of committed fictional outcomes and workflow counts, bearer-authenticated loopback read-only HTTP transport, independent local viewer with session, stale/offline labels and no broker/actual ledger access. [Instructions](docs/PRIVATE_WORKER_VIEWER.md).
**Verified:** 370 offline automated tests, real CLI runs for fictional paper and research batches, authenticated Chromium viewer on desktop/mobile, and offline fail-closed behavior.
**Limitations:** No deployed cloud service, no real market data, no external worker commands over HTTP, no Windows installer verification, no real orders. Existing rich local dashboard remains unchanged; fixture output is not investment performance.
**Next:** review and harden deployment/transport, verify Windows packaging and authorized market-data rights.

## Proposed next milestone — forecast-only safety boundary (24 Dec)
- Added purpose-specific deny rules, a separate immutable fictional forecast/outcome journal, fixed-window scoring, and strict completed-session candle aggregation with a reconnect/coverage gate.
- Changed real Kite HTTP into a disabled stub; even a claimed grant cannot enable it. Existing legacy paper fixtures are preserved as test evidence, with non-fictional bar and quote paths rejected.
- Added offline CLI forecast fixture/status commands and regression tests. No broker credentials or external AI calls.
- Pending: independent prediction quality and real-index benchmarking, approved derived-data rights, exact stream quality and complete timing, private viewer integration, Windows packaging and acceptance. No strategy can be promoted from these tests.

## Proposed forecast-only private worker/viewer
- Separate staged fixture-only forecast job, four horizons, five profile journals, exact matched-cohort comparison, predictive error and sample counts; no portfolio accounting.
- Added a private read-only authenticated loopback snapshot and viewer with strict schema/cross-mode gates and stale/unavailable status. Archived paper viewer untouched.
- Added explicit closed-period daily/week/month aggregation using supplied fictional session calendar; no real source inference.
- Pending: actual Chromium/Windows acceptance, real passive benchmark, calibrated forecast models, full research integration, permitted source and latency gates. No real data or paid services.

## Proposed independent forecast research pipeline
- Added independent ridge calculation with separate training, calibration and untouched validation; explicit multi-interval fictional numerical inputs and fundamental/macro/news context.
- Added dynamic screening against a fixed fictional passive reference; preserve every prediction including rejects, freeze before outcome generation, and prohibit strategy promotion.
- Added CLI entry point and model/chronology/coverage/provenance regressions. Synthetic screen only; no full-market SLA or economically valid forecast-performance claim.

## Proposed private fitted-model research viewer
- Added a distinct authenticated read-only local research viewer and snapshot path; actual fictional screening, shortlist/rejection counts and per-case holdout/passive metrics, alongside matured matched-cohort losses.
- Sealed every active screening report's digest into its forecast journal before fictional outcomes. Read-only publication checks all rows, matching journal counts, fold chronology, evidence fingerprints, and fixed passive reference; malformed, partial or foreign experiments fail closed. No raw data or order routes.
- Existing static fixture viewer stays separate. New transport is loopback-only; offline/invalid results are visibly unavailable and old results stale. No actual market accuracy, production deployment, graphical browser or Windows acceptance claim.

**Verified locally:** 414 offline tests, CLI research/snapshot/viewer with authenticated HTTP, and maximum bounded 20-symbol fixture (320 active screens, 73 shortlisted, 80 matched matured cohorts). These timings and results are synthetic only.

## Proposed deterministic offline viewer package
- Added a source-only reproducible Python zipapp with exact module allowlist, internal manifest and independently approved SHA-256 gate; read-only fictional viewer entrypoint, isolated local self-test, no bundled keys, runtime data or general CLI.
- Added local install, explicit upgrade/rollback and non-destructive deactivation with atomic activation pointer and exclusive lock. Corruption, unknown hashes, failed self-test or concurrent updates block switching. Existing private data remains outside program files.
- Added Windows source wrappers and [packaging guide](docs/VIEWER_PACKAGING.md); no Setup.exe, code signing, actual Windows/browser acceptance, deployment or live-data claim.

## Proposed fixture-only strategy package/catalog boundary
- Added digest-bound versioned model/config/evidence package contract, explicit predecessor lineage, fictional four-horizon coverage and benchmark/quality/expiry/compatibility checks.
- Separate append-only catalog and version-specific denied approval rehearsal with immutable rejection history; default ready/approved lists empty. Positive-looking fictional metrics still cannot authorize a package.
- Added CLI register/status fixture and regressions for tampering, unknown scope, stale versions, duplicate references and forged approvals. Real validation, trusted executable model signatures, authenticated owner approval, allocation/Trader integration and deployment remain gated.

## Proposed fictional Trader risk profile and common-pool impact
- Added separate suitability questionnaire contract distinguishing risk appetite and capacity, seven profile options, unavailable Default without trusted validation and constrained custom/personal fixtures.
- Added digest-bound versioned local profile proposals and explicit fixture selection; no actual authorization or auto-switch. Aggregate designated-pool exposures by unique stock, sector/group, strategy/version and horizon, excluding unrelated holdings. Quantify concentration/liquidity/cash/open-risk/drawdown limit impacts without forced liquidation.
- Added CLI rehearsal and regression tests. All profiles, threshold values, lots and balances are fictional; no recommendations or orders. Central risk/crisis veto, allocation and scaling, private UI/actual suitability and deployment remain pending.

## 2026-12-25 — proposed candidate contract (review required)
**Added:** Separate forecast-only candidate contract, exact precommitted
profile/horizon/template alternatives, benchmark regime evidence, ordered
terminal scenarios, normalized gross multi-leg risk and review linkage.
**Changed:** No existing forecast journals or historical folds changed.
**Fixed:** Missing/late benchmarks and source context are explicitly vetoed;
late fixture reviews do not count as valid. No path probability inferred.
**Tests:** Focused contract, real CLI and full offline regression suite; see PR evidence.
**Limitations:** Fictional only. No causal scenario model, actual path probability,
trailing-exit validation, real capacity or promotion. **Next:** objective
out-of-sample calibration, uncertainty and path-evidence gates; actual source
rights, full-scale timing and Windows remain pending.

## 2026-12-25 — proposed held-out distribution scoring (review required)
**Added:** Separate fictional intraday precommit/freeze/observe/assess gate;
proper distribution and event scores versus two matched toy baselines, fixed
reliability bins, contiguous block sensitivity, explicit comparison family.
**Changed:** No prior journal or forecast model source changed.
**Fixed:** Missing, late or wrong held-out labels are censored without
replacement; no future labels needed to freeze fitted distributions.
**Tests:** Actual CLI, phase recovery, source mutation and full regression;
see PR evidence. **Limitations:** Twelve historical fixture cases only, no
validated statistical independence or real comparator; no inference or
promotion. **Next:** deterministic price-path evidence, then deterioration.

## 2026-12-25 — proposed native price-path stress (review required)
**Added:** Separate sealed historical fixture path roster and candidate issue
geometry, exact minute continuity and maturity-label match, conservative
barrier/gap/ambiguity observations; nine distinct stress-only edge paths.
**Changed:** No prior registry or calibration journal changed.
**Fixed:** No favorable ordering assumed on ambiguous OHLC, no missing
path substituted; other horizons explicitly blocked.
**Tests:** Actual CLI, source/recovery/geometry mutation and full offline
regression; see PR. **Limitations:** No calibrated path probability, actual
fill/profit, validated trailing/correlated capacity or real promotion.
**Next:** trailing and correlated capacity, deterioration and restart.

## 2026-12-25 — proposed integrated requirements audit (review required)
**Added:** Updated 24-family requirement matrix sourced to pending PR evidence,
static evidence hash/CLI inventory, dependency edges and drift tests.
**Changed:** README links to the current review; earlier audit preserved.
**Fixed:** Do not treat completed individual fixture commands as end-to-end candidate authorization.
**Tests:** Focused static inventory, source change/removal, command drift and path validation; actual CLI and full offline regression required on this proposal.
**Limitations:** All remain NOT_READY; this is not a new composed runtime,
market validation, installer or spending authorization.
**Next:** Bind forecast, plan, risk, deterioration, review and preview in one immutable fictional workflow.

## 2026-12-25 — proposed shared historical evidence chain (review required)
**Added:** One sealed native calibration, path and deterioration workflow
with exact candidate identity, coverage checks and explicit veto reasons.
**Changed:** No existing source modules or journals changed; previous
requirements inventory remains a dated snapshot.
**Fixed:** No separate mock candidate roster substituted for shared historical
evidence, no path proof accepted for foreign labels or geometry.
**Tests:** Focused identity, coverage, missing label and interruption regressions;
actual separate module entry point and full offline suite required.
**Limitations:** Historical fictional evidence only; all NOT_READY; risk,
independent review and any fresh preview/notice remain unbound and prohibited.
**Next:** Exact prospective risk/review identity contract and restart adapter.

## 2026-12-25 — proposed fresh fictional risk binding (review required)
**Added:** Fresh issue from the same sealed fit and new prefix, exact
historical/monitor version linkage, independently constructed risk snapshots,
risk and capacity proof per profile.
**Changed:** No existing source modules or journals altered.
**Fixed:** No reuse of a scored historical forecast as a current forecast;
missing, stale or foreign capacity and expired proposals remain vetoed.
**Tests:** Focused identity, sample-floor, expiry, data hold and recovery
checks; actual module CLI and clean full-suite verification required.
**Limitations:** Four synthetic intraday proposals only, other horizons
blocked; all NOT_READY, no independent AI review or preview.
**Next:** Mandatory same-candidate review, then restart/preview boundary.

## 2026-12-25 — proposed governed fixture recovery (review required)
**Added:** Separate encrypted rolling archive and exact restore of three sealed governed journals.
**Changed:** No earlier backup stream or active journal changed.
**Fixed:** Foreign scope, altered history, failed replacement or missing mandatory state cannot become a successful backup.
**Tests:** Exact journal history, restored report/viewer projection, daily catch-up, corrupted archive, wrong key, source links and failed replacement; full regression and actual CLI checks required.
**Limitations:** Fictional local-only state, no scheduled Drive or real data, native Windows acceptance pending.
**Next:** Verify remaining packaging and recovery boundaries.

## 2026-12-25 — proposed cumulative release-gate review (review required)
**Added:** Updated 24-requirement audit through the exact governed recovery proposal, previously reviewed inventory preserved; scoped standard public Windows fixture-only CI and real Edge layout smoke entrypoint.
**Changed:** Direct static import audit recognizes aliased relative imports; previous readiness and all bounded constraints retained.
**Fixed:** Prior separate-stage gap now accurately reflects the composed fictional journal chain rather than promising real evidence.
**Tests:** Current hash inventory and focused static audit; actual Windows workflow and full regression required before claiming their results.
**Limitations:** No native signed Setup.exe or user-device acceptance, actual market/model/data/cost/deployment, or real Drive/key activation.
**Next:** Check actual workflow permission/result; no paid runner or workaround if disallowed.

**Windows follow-up:** The first native CI run found a redirected NUL input timeout in the private viewer prompt. Add a genuine native console precondition before all existing private token/recovery prompts, keep no-echo behavior, and include actual redirected console/pipe regression. No false acceptance claims; independent full tests and Windows rerun required.

**Second Windows follow-up:** Actual native console correction, all Lab and Trader package tests passed; corrupted governed journal revealed a Windows file handle retention error. Close failed SQLite initialization immediately, keep original error/veto, verify no corrupted source change and no temporary handle leak. Subsequent native and full regression required.

**Third Windows follow-up:** All 30 targeted native Windows tests passed, including both earlier defects. The actual Edge desktop layout assertion failed; distinguish requested viewport from scrollbar-excluded content width and emit safe renderer metrics before assertion. Browser acceptance is not yet verified.

**Fourth Windows run verified:** Exact Windows Server 2025 job passed all 30 targeted tests and real installed Edge responsive smoke at 1280/390 CSS pixels with no horizontal overflow and expected 7/8 fixture content. Browser PNG hashes recorded without upload. No native signed installer, individual image review, actual owner machine, deployment or market validation claimed.

## 2026-12-25 — proposed native Windows Lab fixture installer (review required)
**Added:** Source-only unsigned native Setup.exe build recipe, pinned official embeddable runtime, noncommercial standard Windows acceptance workflow, foreign-root and active-lock refusal, temporary package preflight, one-click current-user shortcuts and uninstall/deactivation.
**Tests:** Three local staging guards; actual native compile, clean install, refused bad upgrade, verified update/rollback, uninstaller and preserved fixture state still require successful Windows run.
**Limitations:** Lab fixture viewer only; no executable uploaded, signing, actual owner laptop, production deployment or runtime fees.

**Native build follow-up:** Initial CI produced three genuine unsigned native PE Setup.exe files but the foreign-directory preservation assertion failed. Refuse the fixed unsafe root at the earliest initialization event before wizard processing; retain the later root check and independently verify the marker hash before/after refusal. Actual native lifecycle remains unaccepted pending retest.

**Native second run verified:** Real unsigned Lab fixture Setup.exe built and actual foreign/active/broken refusal, clean install with embedded Python, upgrade, rollback and Windows uninstall passed. Follow-up preserves the safe-root marker with retained approved package history and explicitly exercises native registration/reinstall plus second uninstall. No distribution or actual owner device claim.

**Native third run verified:** Actual Windows unsigned Lab fixture Setup.exe clean install, foreign/active/broken refusal, upgrade, rollback, real uninstall registration removal, clean reinstallation and second uninstall passed; official embedded Python checksum and actual PE digests recorded. Retained prior verified package history and separate fictional state unchanged. Requirements audit now distinguishes native Lab fixture acceptance from remaining native Trader, signing, physical owner device and all production gates.

## 2026-12-25 — proposed distinct native Trader fixture installer (review required)
**Added:** Separate native Trader current-user Setup.exe source, official pinned embedded runtime, explicit local fictional-state folder chooser and exact sibling installer import, native lifecycle and ten-tab private HTTP QA, independent Lab coexistence check.
**Tests:** Three offline package and safe command staging checks; actual Windows native build and lifecycle pending.
**Limitations:** Unsigned read-only fictional viewer; no real data, credentials, live execution, owner-device or public binary upload.

**Native Trader actual result verified:** Exact Windows run built independent unsigned native Trader Setup.exe, installed the independently accepted Lab fixture in the same VM, passed actual Trader bundled-runtime ten-tab read-only HTTP and full native refused/broken/upgrade/rollback/uninstall/reinstall checks, left Lab activation unchanged and still launchable. Update cumulative native evidence; interactive picker, signing/distribution, owner device and real production gates remain open.
