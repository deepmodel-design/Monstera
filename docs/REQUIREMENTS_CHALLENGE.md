# Fresh-eyes requirements and release challenge — 25 December 2026

**Decision: NOT READY for real-market operation, real strategy approval or
production cost commitment.** Reviewed exact stacked proposal 21
(`12947a0e8a20397eb69d662bc53b5c97c4cdcb37`), not accepted main.
566 automated offline tests passed on that proposal. Test count is not
implementation percentage, nor evidence of attainable returns.

Scope precedence: [FORECAST_BOUNDARY](FORECAST_BOUNDARY.md) and the latest
[CLOUD_AI_DATA_COSTS](CLOUD_AI_DATA_COSTS.md) amend the older
[NEXT_GENERATION_SPEC](NEXT_GENERATION_SPEC.md),
[LAB_TRADER_SPEC](LAB_TRADER_SPEC.md) and [GUI_ROADMAP](GUI_ROADMAP.md).
The private cost workbook's Requirements, Review, Checks, Inputs, AI Workload,
Candle Load, Schedule Options, Monthly Cost and Runway sheets were cross-read.
The workbook is not a license or a purchase authorization. Legacy simulated
portfolios are historical and synthetic-only; a prospective frozen price
forecast is not an executed strategy, simulated portfolio, profit or tax result.
No alternative trading-data source, derivative sleeve, order API or automatic
promotion. One private user, separate local Trader and cloud-first Lab;
collaborators contribute public code and fictional fixtures only.

## Evidence matrix

Status codes: **F** verified fixture or local implementation, **P** partial
prototype (not sufficient to satisfy requirement), **M** missing executable
workflow, **B** externally blocked. All F statuses are offline unless stated.
Multiple codes are deliberate: e.g., verified arithmetic and an unresolved
data input are different requirements. Test names below are evidence, not
promises. “Next” is the specific acceptance condition.

| Requirement (spec section / workbook) | Status and actual evidence | Challenge / required acceptance |
|---|---|---|
| Data boundary, cash equities, no orders or real paper trading (Forecast Boundary) | F: `access.Rights.allows`, `provider.KiteRawHTTP` hard-deny even claimed permission; `test_forecast.test_scope_denies_claimed_kite_permissions`, `test_runner_execution.test_real_candle_rejected_before_paper_mutation` | Maintain deny by default; no flag alone may enable real data. Verify scope-specific legitimate rights and independent real deployment review before relaxing any gate. |
| One private owner, approved Zerodha only prices; public code/fixtures only | P/B: `provider.KiteReadAdapter` fixture GET whitelist; no actual access. | Instrument source rights, personal automated use, cloud processing, permitted retained derived forecasts and outcomes, no raw external AI/storage, account rights. No unapproved source/provider substitution. |
| ~4,000 eligible shares, six calendar months median turnover, liquidity and order cap, historical membership/delistings and surveillance | F/P: `universe.screen`, `feed.reconcile_dump`, `test_universe` six-month, missing old session, historical rename/delisting, cross-venue and restriction tests. `forecast_research.run_fixture` uses different 1–20 toy targets and does not consume the universe output. | Real point-in-time calendar, master, ASM/GSM/other restrictions, identifiers, corporate actions, delisting coverage and eligible denominator; integrate accepted universe into research screening, reconcile every missing/ineligible symbol. No dynamic shortlist cap. |
| Full candle matrix (intraday 1/5/15/60m; swing 15/60m/day/week; short 60m/day/week; long day/week/month) | F/P: `forecast_research.INTERVALS`, Snapshot exact set/order, `test_forecast_research.test_four_horizon_matrix`; `candle_quality.aggregate_session` / calendar arithmetic, `test_candle_quality`. | **Concrete mismatch:** baseline `provider.history` only 5m/day, not planned native 1m/15m; `parse_candles` accepts off-grid intraday starts and rejects the valid 15-minute last hourly bar; full-session aggregator cannot emit any closed candles before session end. First offline correction below. Complete real reference and live packet coverage still blocked. |
| Full history/quality (20 sessions 1m, 125 sessions 15m, 10y daily shared candidate), intraday exact full-window correctness | P/B: closure/gap/future timestamp arithmetic, synthetic 21-close independent interval windows, not source windows. | Replace toy windows with typed, per-symbol session-aware candles and lookback sufficiency; no truncating to 21 closes to claim coverage. Verify historical request caps, native history and corporate-action basis, compare live aggregate to independently permitted finalized reference. Stream packets are not complete ticks. |
| Fundamentals, filings, corporate/macro/news vintages, dedup | F/P/B: `evidence.EvidenceStore`, `ingest.load_manifest`, `tests/test_evidence.py`; current fitted forecast uses three synthetic scalar inputs, not those records. | Verify rights and coverage of permitted context, exact original publication clocks and revision policy; dedup by event/source, explicit unavailable rather than zero. No real news crawler or AI summarizer yet. Integrate typed compact context before claiming all departments researched each share. |
| Four independent research profiles plus passive Vidura | F/P: separate `ForecastJournal`, deterministic profile scores/fits, exact five-way matched cohorts `forecast_worker.comparison`; `test_forecast.test_independent_profile`, `test_forecast_worker.test_only_matched_cohorts`. | Small shared toy dataset with same ridge family/different weights is not four validated independent strategy programs. OS/service isolation, independently sealed experiment identities, actual authorized Nifty benchmark and horizon-appropriate comparators pending. |
| Full-stock genuine funnel/drilldown and no fixed top-N | F/P: legacy `runner`/reporting actual synthetic event chain, `forecast_research.run_fixture` screens every toy case, `research_viewer` validates sealed report against journals. | Separate fitted workflow lacks integrated universe coverage, departmental event history and per-cycle candidate lineage; 20 fixture max is not production truncation permission. At full scale reconcile counts for unique stock/profile/horizon, all failures and source time. |
| Three scenarios, multiple strategy plans and legs, regime/stress | P/M: `forecast.Scenario` strict, `forecast_research._distribution` empirical 3 groups, `strategy_lab` synthetic rule/blend/regime replay; Trader `scaling` separate synthetic. | Actual forecast path only one ridge prediction per target/horizon, no independent bull/base/bear condition model or stress regime context; no candidate-plan/leg workload and combined-risk review links in production Lab. No paper fills on real data; plan/leg risk tests only hypothetical or authorized private Trader. |
| Independent Luna primary, Sol final/uncertain/potential false-fail, 10% routine success sample, corrections max two | M: `agents.run_profile` deterministic legacy workflow and prior separate known-answer model benchmark do not implement auditable review in fitted pipeline. `fit_and_forecast` qualifies from MAE/Brier and expected sign only. | Implement complete digest-bound case roster, deterministic objective veto and independently derived mandatory reasons, precommitted reproducible per-pool sample, exact review/result matching, correction and re-review, two attempts then unresolved fail closed; no false pass due to missing review or cost cap. Fixture-only until legitimate inputs and real model access established. |
| Full experiment registry, independent hidden holdout, champion/challenger, strategy cards/graveyard and ablation | F/P: `strategy_lab.ProfileLab` immutable retained cards/failed trials; `test_strategy_lab.test_reused_holdout_blocked`, `test_second_generation_is_new_and_keeps_archive`; `validation.ablation` utility. New fitted research freezes all completed screens, but exception interrupts run and registry lacks every attempted case and cross-run control. | Forecast-only independent attempt registry, failed attempts and rejected forecasts, separate evaluator and untouched chronological holdout, multiple-testing control, ablation and challenger comparison with exact matched forecasts; no reused holdout or forced champion. |
| Forecast calibration, mature prospective observations, benchmark, performance target | F/P/B: `ForecastJournal.freeze/observe` immutable timing and exact cohort; `forecast_research` 18 train/12 calibration/12 holdout nonoverlapping toy labels and MAE/Brier. `test_forecast_research.test_holdout_does_not_change_model_or_scenarios`; `test_forecast_worker.test_conflicting_reference`. | Score whole distributions and calibration uncertainty per horizon/regime, suitable baselines, sufficient independent matured samples; 3 months minimum not sufficient for all horizons. Legacy profit/tax/inflation metrics are fictional only. Target real net annual return is aspiration, not established or inferable from forecast loss. |
| Separate strategy selection committee, package version, approval, expiry, successor and rollback | F/P/B: `strategy_catalog.validate/evaluate/Catalog` fixture digests, chronology and deny even good-looking evidence, `test_strategy_catalog` tamper, version, owner approval forgery; no allowed release. | Actual independent selection evidence, verified package source/code/model/validation and explicit release-specific owner permission; no real readiness or portfolio execution claim based on forecast-only cohorts. No silent replacement; existing lot transition not implemented. |
| Schedule, full coverage and deadlines (10m intraday, 2h others; 45m protected discovery) | P/B: offline profiled array arithmetic, legacy bounded worker, cost-model plan. No full-source/agent/review cycle SLA, no runtime scheduler. | Timed full workflow **per horizon** including exact fetch, aggregation, evidence, AI review, retry, committee, writing and stale expiry. Measure peak p95, queue and resource contention. If peak/delayed source cannot meet deadline or lead to quality compromise, stop or explicitly redesign with owner. |
| Cost/quality control and telemetry | P/M/B: private workbook formula reconciles total and exact candle/case/leg/review budgets, no measured bill or code-level budget monitor. | Meter input/output/reasoning, actual review coverage, compute, retries/duplicates, unpriced services; 80% warning and hard stop before unapproved spend, never omit mandatory cases to satisfy cap. |
| Separate private cloud Lab and local Trader, access/health/restart | F/P/B: loopback authenticated forecast/research and Trader HTTP, stale/incomplete data refused; Lab fixture worker recoverable static forecasts; separate archives/install registries. | No actual India cloud service, TLS/auth/revocation/owner setup, real session health/reconnect or secure data sharing implemented. Research only while authorized capacity available. No claim continuous service. |
| Seven profiles/suitability financial capacity vs appetite, real version approval | F/P/B: `trader_risk.ProfileRegistry`, seven options, eight schema questionnaire, fixture selection; `test_trader_risk`. | Local owner inputs, no storage of personal identity in public fixture, authorized approval and compatibility, profile switch holdings impact UI/review; no real activation. |
| Common designated pool, unrelated positions, aggregation/correlated concentration, risk, no sell credit | F/P: `trader_risk.exposure`, `central_risk.evaluate`, `allocation`; `test_central_risk` gross cash/concentration, protective netting and attribution. | Actual reconciled holdings, market prices, bid/ask, fees, sector/group mapping and owner constraints; no real exposure values or unapproved rebalance. |
| Allocation equal/risk/opportunity/regime, scaling, partial profit, no loss recovery/averaging down | F/P: `allocation.allocation` / `scaling` / `scale_book` deterministic fixture policies and exact durable linked quantities; `test_allocation_scaling`, `test_durable_scale_allocation` split/void/crisis. | Four illustrative policies are not validated optimal models, conditional scaling not live; no averaging down until independently proven and approved, no forced liquidation. Actual strategy-specific multi-leg/fee and different execution price evidence required. |
| Actual confirmed fills vs intended actions, accept/skip/expiry/late partial and reconciliation | F/P/B: `reconciliation.Ledger/State/accounting` fixture explicit fills and immutable actions, void/review, split/delayed idempotence, per-lot attributed cash/fees/NAV; `test_reconciliation`. | Actual secure tradebook/holdings import, read-only broker identity, actual fills incl different price/slippage/charges and corrections, no user-facing write/approval/reconciliation controls yet. Do not infer a real trade from model data. |
| Crisis protection, deterioration, failure-review agent, version isolation | F/P/M: `central_risk.advance_crisis` independent fictional stress, calm observation/review/restricted tranche, drawdown veto. `strategy_lab` archived research failures. | Distinct persistent strategy deterioration policy with preregistered expectancy/risk/calibration thresholds, enough samples, immutable failure review and successor proposals; validate stress/real quote gap and crisis scenarios. Trade loss alone not strategy failure. |
| Trader alerts/expiry and mobile only while local app on; missed-alert summary/reconnect | M/B: `delivery.authorize_private_delivery` hard-disabled, legacy outbox preview, local viewer action history only. `test_runner` delivery gates and reconciliation expiry. | Implement bounded fixture restart/outage summary from recorded events (mark gaps, no old actionable instructions or inferred fills), idempotent delivery, material changes only, explicit online/session freshness and post-restart reconciliation veto. Real mobile approval and authorized transport remain off. |
| Trader tabs/MIS/approval, accurate attribution, filters, exports | F/P: `trader_viewer.TraderServer` 10 read-only sections, verified coherent replay, no fabricated values; `test_trader_viewer` data filters/auth/source hashes. | Missing actual owner interactive risk/review/import, broker wizard, failure-review, all requested date/sector/actual/model filtering/export and graphical UAT. No mutating endpoint from unverified prototype. |
| Daily backup, 5y+ history, clean restore, private local + Drive | F/P/B: `fixture_backup` three exact streams, AES-GCM + scrypt, prefix-safe single archive atomic write, restore/preview, `DailySession` startup/daily catch-up, tests for wrong key/corruption/rollback/interruption; fixture history date preserved. | Real secure owner key handling, approved additional state types, durable OS/app scheduling, private authorized Drive encrypted rolling replacement and clean replacement-device Windows restore, migration and true 5y volume. Existing fixed bounds fail closed, not proven unlimited. |
| Separate portable viewers and one-click Windows installation, updates/uninstall | F/P/B: `packaging/viewer_package.py`, `trader_package.py`, deterministic separate .pyz and exact manifests, safe version activation/rollback/deactivation, actual Linux HTTP. `test_trader_package`, `test_viewer_package`. | Native Setup.exe bundled runtime, signed releases, Windows clean/no-admin install/launch/update/uninstall and DPI/GUI; no tested Windows connection. Deactivation is not uninstall. Isolated package crypto verification fails closed, source verification available. |

## Cost and quality challenge

The latest **conditional** 8.25-hour schedule is coherent as arithmetic:
181.5 modeled compute hours/month, 75 min premarket + 375 min market + 45 min
protected discovery. 8,000 requests / 2.4 per second = 55.56 min, leaving
only 19.44 min before open. The remaining 8,000 daily requests during session
have the same theoretical request floor, leaving 64.44 min of a 120-min
other-horizon window if they start immediately. This is neither an observed
wall-clock nor a full workflow timing guarantee. Request serialization,
provider delay/retries, daily authentication, corporate actions, calendar
closures, reference freshness, data decoding, live stream loss and AI/review
queues may consume that buffer. A single stream quote is not a complete
minute's trades. Verify the permitted historical requests, exact coverage and
calendar rather than expecting a faster server to eliminate provider limits.
No truncation of lookback, per-interval indicators, mandatory review
or universe coverage.

Workbook's modeled 52.5M raw rows (~6.3GB/day wire), 12.65GiB working-memory
estimate and 4vCPU/16GiB instance do not establish actual memory/IO headroom.
A simple clean-array aggregation benchmark is not 4,000-symbol live research.
The plan's 163,609,920 billed tokens/month and first-pass + reviewer TPM
floor of ~92,088 for intraday exclude real concurrent retries and varying
context. Average 20 shortlisted cases per competitor is a cost assumption,
not a cap. Dynamic worst-case bursts must be tested; measure actual tokens,
reasoning, dedup and mandatory Sol coverage without reducing quality.
The earlier 5-minute polling assumption is not 1-minute history completeness.

Conditional monthly plan ₹17,777.55 (AI ₹12,352.78; compute/storage/network
₹4,924.77; candidate Kite ₹500), three-month initial forecast period
₹53,332.65, seven-month conditional initial runway ₹109,697.83: workbook
cached results reconcile to the formulas. Not an operating quote, limit,
authorization or proof of sustainable accuracy. The previously proposed
₹8,000 ceiling is exceeded. Do not commit money; verify real prices and
scope-dependent unquoted fees, including security/signing, data rights,
private connection, mobile/backup, logging and any tool usage. Real vendor
charges, calendar days, FX/tax and selected region/sizing need verification
before any approval. **No cost compromise in quality**: select least-cost
measured compliant configuration; if unavailable, do not activate.

## Ranked remedies and launch decision

1. **P0 offline now:** align typed native 1m/15m fixture requests and session
   parser/closed-prefix aggregation to the actual candle contract. Test
   unfinished/incomplete/off-grid/gapped/reconnected and final partial hour;
   no claim of source completeness. Keep original full-session tests.
2. **P0 offline next:** independent review protocol, complete case roster and
   evidence coverage (primary + Sol review, exact deterministic gate and
   mandatory/sampled case selection; bounded correction/re-review; journal
   rejects and unresolved failures; verify version and horizon/deadline).
   No paid model use or model-simulated success represented as real.
3. **P0/P1:** integrate validated universe/candle/context inputs with a
   complete per-cycle forecast experiment registry and objective coverage,
   scenario/regime and plan-risk evidence. Predeclare calibration/benchmark/
   challenger criteria, preserve all attempts, no blind holdout reuse.
4. **P1 local:** separate restart/missed-alert summary/reconciliation gate
   and durable strategy-deterioration review; action UI only for safe
   fixture cases, exact provenance, never stale actionable or simulated
   real trade. Further offline testing of full authorized-state backup
   completeness, scale, and report exports.
5. **External gates:** permitted source and derived-output use plus exact
   reference validation first; no purchase, account connection, data
   upload or real API activation authorized. Once separately cleared,
   measured full workflow cost/latency and sufficiently long prospective
   forecast validation, actual benchmark, Windows setup/recovery/GUI,
   private security/alerting and explicit version-specific owner approval.
   A strategy requiring input disallowed by provider remains ineligible.

No code change in this audit is a real source license. The offline steps
are useful even if the real deployment remains blocked. Test and publish
each corrective proposal separately; do not mark main accepted, approve
strategies or publish private artifacts. Update this matrix after corrections
using exact observed tests and limitations.

### First correction proposed after this audit

The closed-candle-prefix proposal addresses remedy 1's verified code gap,
not the production live-source gate. See the correction in FORECAST_BOUNDARY
and tests/test_closed_candle_prefix.py. No real transport or eligibility
changes. Correctness on fixture prefixes still does not prove complete native
real-time candles. Remaining P0: per-case independent review coverage and
experiment/forecast-input integration.

### Second corrective proposal: case review protocol

See [Independent review protocol](INDEPENDENT_REVIEW_PROTOCOL.md).
`review_protocol.Cycle` seals a digest-bound roster and four exact typed phases,
with independently precommitted candidate/uncertainty priorities, hard objective
vetoes, separate reproducible per-profile/horizon 10% routine/ordinary-reject
pools, exact reviewer/correction linkage, a two-attempt maximum and explicit
unresolved/invalid/missing cases. The new fixture CLI consumes fingerprints of
the existing fitted model outputs and separate labelled QA cases. Role
identities are test doubles; no actual Luna/Sol invocation, actual reviewer
quality, production objective risk validation, full pipeline qualification,
real data or approval. This remedies the offline orchestration gap partially;
real integration, source permission, cost, throughput and quality remain gates.

### Third corrective proposal: integrated experiment registry

[Experiment registry](EXPERIMENT_REGISTRY.md) now composes the existing
fictional NSE/BSE eligibility screen with exact fitted profile/horizon
case identities, passive comparator, per-interval and fold fingerprints,
independent review roster and actual frozen/matured forecast journals.
Ineligible, missing-window, invalid-fold and numerical-reject cases remain
accounted for, with overall and per-horizon unscored cohort denominators.
Separate phase seals and deterministic fixture replay verify linkage and
partial restart; no qualification, actual AI, or actual data. This partially
addresses the universe integration and registry findings. Native candle
composition and real source lookbacks, non-price context, calibrated
regime/scenario/plan evidence, actual review quality, operational risk,
throughput and permissions remain open.

### Fourth corrective proposal: current candle evidence composition

[Native current windows](NATIVE_CURRENT_WINDOWS.md) links the existing
native-shaped fixture parser, explicit calendar, completed-prefix and
calendar aggregation directly to fitted current feature windows in the
new v2 registry. All seven intervals have 21 completed OHLCV bars and
source/aggregation/current-window fingerprints with exact selected venue,
token and cutoff. Missing minute, calendar gap, late receipt, reconnect,
foreign identity, duplicates/future bars and conflicting overlapping
daily/minute OHLCV fail closed, and blocked horizons remain visible.
Prior v1 registry output remains unchanged. Historical folds and
non-price context still toy; production lookback, source rights,
actual independent review and latency/cost remain unresolved.

### Fifth corrective proposal: point-in-time context composition

[Current context](CURRENT_CONTEXT.md) binds the existing EvidenceStore and
ResearchView to current native-shaped candle features under a versioned
v3 fixture manifest. Explicit exact source coverage, LIVE receipts,
comparable normalized financials, required dated domestic/global macro,
filing/news event identity deduplication and inert document text are
enforced. Future/late records cannot alter earlier source/feature hashes;
absent/withdrawn/conflicting/stale evidence is a blocked case, distinct
from completely observed no-news. Model actually consumes bounded toy
derived features, not random current context values. Earlier fixture
schemas remain unchanged. Native historical training folds, real publisher
rights/coverage, causal/calibrated features, actual independent AI, full
workflow cost and latency still gated.

### Sixth corrective proposal: historical source/label feasibility

[Historical feasibility audit](HISTORICAL_FEASIBILITY.md) precommits
the exact ten-year fictional calendar, horizon maturity/embargo, warm-up,
theoretical chronological folds and source limitations. The 42-row
nonoverlap toy minimum cannot fit a ten-year long-term horizon: at most
10 elapsed annual durations before warm-up, eight with the conservative
explicit calendar/gap/21-month toy warmup, shortfall 34. Grid opportunities
are not independent observations. Rolling operational candle retrieval
does not supply full historical shorter-horizon folds either. Three
historical intraday snapshots now actually use distinct exact native
prefix and LIVE context before issue, with exact matured price-derived
labels and no toy random label synthesis; only one disjoint under gap
and none fill the earlier precommitted folds. No fit, no promotion.
Full history/rights/calibration benchmarks and production-quality
long-horizon design are still blocked; no sample threshold reduced.

### Seventh corrective proposal: complete composed intraday toy fold

[Intraday composed fold](INTRADAY_COMPOSED_FOLD.md) uses a sealed 42-case
chronological fixture roster, actual parsed/aggregated native minute
windows at each issue, exact historical identity, dated non-price
receipt/coverage, and price-derived observed maturity labels. All four
independent numerical models fit only on the full disjoint 18/12/12
fixture roster, with the toy passive comparator and no actual AI or
approval. Missing minute/context retains blocked rows and prevents fit;
holdout mutation does not modify train/calibration model or forecast
scenarios. The four-session/21-close intraday toy is not production
lookback or statistical proof; actual historical eligibility, other
horizons/native source rights, predictive quality and real cost/latency
are still gated.

### Proposed candidate scenario, regime and plan evidence (25 Dec)

The separate `candidate-contract` command precommits the v3 current-context
fixture experiment and every active profile/target/horizon/template combination.
The sealed 192 alternatives include ineligible rows rather than hiding them
(4 listed fixture identities × 4 horizons × 4 active competitors × 3 templates).
The 16 eligible-profile/horizon forecasts, when available, carry exact source
case/model/forecast hashes, maturity and ordered bear/base/bull representative
returns and weights. These are empirical residual groups from the prior toy
historical calibration, not causal bull/bear conditions, validated regime
conditional probabilities, or target-before-stop estimates. The precommitted
21 completed fictional daily benchmark closes are separate raw context, not
the Nifty or a validated regime model. Missing/late/foreign/changed evidence
blocks; volatility takes priority over up/down/sideways under fixed disclosed
thresholds. All three alternative plans use normalized prices and illustrative
NAV fractions, separate entry expiry and forecast maturity; no portfolio
simulation or execution. Fixed staged favorable adds and partial profit exits
have typed weights, no averaging down, conditional entry/exit evidence, a stop
per entry leg, and conservative summed gross loss with a disclosed gap and
fee stress (not a maximum possible loss). Each alternative independently
checks cash, stock/sector, liquidity fraction, position count, per-trade/open
risk, drawdown, daily/weekly loss and expiry before any hypothetical further
review. No sale proceeds or offsetting exit gains assumed. No live capacity
or actual cost assertion. The existing fixture role protocol binds every
candidate bundle to the exact evidence digest; eligible uncertainty requires
review; ordinary ineligible rejects use predeclared sampling. Late reviewer
receipts are invalid. No actual independent reviewer, target-before-stop
probability, live eligibility, path-based backtest, production risk estimate,
or promotion. Every candidate remains NOT_READY, even where arithmetic passes.
No changes to existing registry or composed historical fold. Remaining:
longer-horizon causal data, horizon-specific regime features, path and gap
stress/calibration, trailing-exit validation and cross-plan correlated capacity;
actual AI/data/Windows/spend gates unchanged.

### Proposed distribution scoring and uncertainty gate (25 Dec)

`calibration-gate` is a separate append-only historical fixture experiment:
plan → frozen → observed → assessed. It reuses the composed intraday fixture
calendar and parsed, point-in-time issue features/price-derived labels. The
30 training/calibration observations and each held-out issue prefix are used
to fit the same four profile-isolated ridges and freeze all 12 historical
out-of-sample distributions plus the fixed toy Vidura and point-mass no-change
comparators. The held-out maturity-source function is not called until the
freeze phase has been sealed. This is not a genuinely prospective experiment:
the deterministic source is fictional and preexisting, no claims of live
prediction. Exact frozen forecast, issue and price-derived maturity provenance
and roster are replayed; missing context/minute, missing/late/wrong label or
missing comparator is censored and retained, not replaced with a good case.
Scores use matched observations only, and incomplete cohort sensitivity is
suppressed. CRPS scores the whole discrete return distribution; Brier scores
the strictly-positive terminal-return event; absolute error of the mean is
reported separately. Fixed five reliability bins report counts, mean implied
probability and actual positive frequency. Four precommitted chronological
blocks of three observations give leave-one-block-out paired score and
reliability frequency sensitivity, not statistical confidence intervals.
Predeclared family is four profiles × four horizons × two baselines × two
proper scores = 64 potential comparisons, alpha 0.05/64 only if valid tests
can later be defined; 16 intraday descriptive comparisons, 48 blocked without
causal folds. No p-values or significance claims; independent samples, power,
regime representation and real baselines are unverified. A provisional QA
floor of 60 matched observations is not a validated adequacy criterion and
cannot be inferred from correlated instruments or silently weakened.
This bounded 12-case holdout is too small; all models remain NOT_READY.
Actual price-derived terminal returns are not trade profits and cannot infer
target-before-stop probability. The existing v1-v3 registry and composed
intraday fold are unchanged; path-based proof, trailing/scale risk, deterioration,
full longer-horizon history, lawful use, real prospective evidence and
Windows deployment remain separate.

### Proposed exact intraday path and barrier stress evidence (25 Dec)

Separate `path-stress` plan/freeze/evaluated journal precommits 12 intraday
held-out cohorts × four active profiles × three existing normalized plan
templates = 144 alternatives and explicitly blocks 36 profile/template rows
across the other three horizons without causal paths. It reuses the frozen
calibration forecast keys and predeclared plan geometry (no retuning), issue
price, issue prefix and historical identity. All are sealed before deriving
post-issue observations. Exact 30 completed, parsed native fixture minute
bars per available cohort are required; the maturity prefix must match the
issue prefix, and the observed maturity price and source digest must match
the calibration label. One shared raw path, not 12 independent paths from
four profiles and three alternatives. This batch fixture proves neither
live-receipt latency nor real market coverage.

The deterministic observation engine detects entry-price touch before the
ten-minute deadline, highest active protective stop, ordered partial/final
target touches and favorable-add price touch only after a prior completed
entry bar. It never asserts an actual entry, add, exit, fill, profit or
position. No averaging down or widening a stop. Open gap across an already
active stop records the worse observed open; known opening target precedes
later low. Competing intraminute barriers, entry/other barriers and
add/new-protection ambiguity are not assigned hypothetical favorable order.
Historical outcomes include target first, stop first, neither, no entry,
ambiguous and censored; reported counts do not constitute probabilities.
No realized P&L, inferred proceeds, actual thesis confirmation or allocation.
Nine deliberately constructed stress cases (both barriers, open gaps, no
entry, favorable add and partial target behavior) are separate from the
historical denominator. The complete 12 narrow fictional paths touch entry
but neither final target nor stop by maturity for all 144 alternatives.
Other sources, thresholds, trailing-stop and correlated capacity validation,
adequate prospective samples and actual target-before-stop calibration
remain unavailable. No promotion, no real source or execution.

### Proposed trailing-protection and aggregate capacity stress (25 Dec)

The separate `trailing-capacity --state-dir ... --phase audit|status`
journal precommits ten deliberately constructed minute paths and fifteen
capacity challenges separately for each of the four independent profiles
(60 total). It contributes **zero** independent historical observations.
The predeclared +4% activation and 2% distance are illustrative, not
optimized. Only completed high-water may tighten the next bar's stop.
A range-touch entry's earlier high is unknown, so only the known close
qualifies on that bar. Highest active leg/trailing protection applies;
no loosening, no retroactive stop, exact opening-gap observation and
ambiguous intraminute ordering remain explicit. Existing path-stress
behavior is unchanged unless the typed trailing policy is supplied.

Capacity is a hypothetical dimensionless NAV snapshot, not an actual
portfolio. Each candidate must bind to the same fresh profile-local
snapshot, within one minute, with expiry and exact stock/sector identity.
One selected alternative per stock/horizon; no combining mutually
exclusive templates. Individual checks use the original snapshot; combined
cash including fee reserves, stock across horizons, sector, position count,
combined 1%-ADV, and gross stop loss are checked without assuming sale
proceeds, offsets, favorable adds or actual positions. A distinct +3% of
gross exposure synchronous gap scenario tests open risk and remaining
daily/weekly/drawdown limits conservatively without diversification credit.
This is not worst-case loss, a fitted correlation matrix, real liquidity,
or a proposed allocation. Foreign/stale/unbound or inconsistent evidence
vetoes the batch. Each profile is separate and Vidura is never active.
One small distinct batch passes the arithmetic checks per profile; all
other deliberately adversarial batches veto. All results remain
NOT_READY, with no scores, fills, P&L, empirical probabilities or
promotion. Realized-history trailing thresholds, projected liquidity,
actual holder state, independent prospective horizon cohorts, and
deterioration/failure review are still beyond this demonstration.

### Proposed independent deterioration and evidence-hold monitor (25 Dec)

The separate `deterioration --state-dir ... --phase audit|status` journal
precommits 12 native fictional calibration cohorts, seals forecasts before
observing their maturity outcomes, then evaluates and deterministically
replays the assessment. Three fixed sequential looks examine blocks of four
chronological outcomes against both unchanged comparators (Vidura toy
benchmark and no-change). Each profile has its own fixed model version and
score rows; no cross-profile P&L, risk transfer or adaptive fit.

A descriptive bad-block warning requires its mean CRPS and Brier score to
exceed both baseline scores by predeclared illustrative margins (0.001 and
0.025 respectively). Two consecutive such blocks latch an operational
deterioration freeze; a later good block cannot restart the model. Any
missing, late, premature or unmatched outcome latches a data hold. Foreign,
duplicate, reordered or changed score identity/version fails closed.
The native source retains calibration's common matched cohort requirement;
other horizons remain explicitly blocked. The provisional minimum of 60
matched outcomes is not met and dependence/power assumptions remain
unvalidated. This is a conservative fictional QA gate, not a statistical
deterioration finding. No candidate permission, model replacement, refit,
risk increase or promotion is authorized by any result.

Thirty-two separately constructed profile-local stress cases cover
persistent and intermittent deterioration, one-metric-only, recovery from
a warning, and missing/late/unmatched evidence. They contribute zero
historical observations. Final deterministic replay checks evidence
fingerprints, not independent AI judgment. All results remain NOT_READY;
prospective real evaluation, validated thresholds, independent challenge
and supervised restart remain unproved.

### Proposed local missed-alert and restart reconciliation (25 Dec)

A separate `missed-alerts --state-dir ... --phase audit|status` fixture
journal precommits 40 fictional notice identities (10 per active profile),
explicit event order and an offline/restart boundary; it persists each
event in order and verifies the hash-chained prefix on resume. The
constructed identity binds profile, horizon, frozen forecast, event kind,
fixture route and opaque recipient; issue, expiry and recent review are
immutable. No real symbol, recipient, token, order, trade or external
transport is present. Forecast-only local preview is the maximum capability.

After offline/restart, old notices remain historical or missed. A fresh
synthetic notice requires its own post-restart review and new forecast
identity; an old forecast repackaged as a different event cannot pass.
No attempt is permitted for expired, offline, stale-reviewed or pre-restart
notices. An uncertain attempt is never retried. Exact replay is idempotent;
changed, duplicate, reordered, premature and foreign evidence is rejected.

The summary distinguishes missing issue evidence, missed/suppressed,
uncertain attempt, accepted-but-delivery-unknown, delivered without
acknowledgment, acknowledged historical and fresh local preview only.
Receipt evidence is bound to the exact notice and transport ID with
separate observed versus received timestamps. Late delivery receipts
are historical; neither acceptance nor acknowledgment is a confirmed
trade. All 40 summary records are non-actionable; no real integration
or deployment is enabled. In the complete fixture, categories count
4/12/8/4/4/4/4; 32 rejected attempts, no old resend. Six variants and
a deliberate interrupted journal exercise unknown acceptance, delayed or
foreign receipt, stale review, and duplicate retry. All fixtures are
intraday, not evidence of live service or longer-horizon delivery,
and are NOT_READY. Real device health, transport authorization,
compliance, security, and prospective performance remain separately gated.
