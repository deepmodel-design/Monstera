# Point-in-time current context composition (fictional proposal)

**Not ready. No factual news, actual AI calls, real market data or strategy
promotion.** The versioned `fixture-current-context-v3` experiment now
composes existing current native-shaped candle features with actual typed
fixture financial, macro, filing and deduplicated news evidence. Previous
v1 and native-v2 variants keep their replay semantics.

## Run

Use a new private directory for each variant:

```sh
python -m monstera.cli experiment-fixture --state-dir runtime/context-demo --variant context-complete --phase freeze
python -m monstera.cli experiment-fixture --state-dir runtime/context-demo --variant context-complete --phase review
python -m monstera.cli experiment-fixture --state-dir runtime/context-demo --variant context-complete --phase mature
python -m monstera.cli experiment-fixture --state-dir runtime/context-demo --variant context-complete --phase status
```

`context-empty` has complete explicit no-document coverage.
`context-missing` omits a news source coverage report;
`context-conflict` has conflicting financial copies;
`context-late` receives required monthly macro data after cutoff;
`context-withdrawn` withdraws the required current-quarter issuer release.
All use the same independently selected native-complete candle source.
No fault is replaced by a neutral feature.

## Feature and provenance path

- Precommit the source registry (financial issuer and comparable independent
  copy, domestic/global macro, filing exchange and two news sources),
  synthetic usage rights, explicit coverage from 1 Jan 2025 to exact
  current cutoff/receipt, complete flag and exact visible record IDs
  for every source. Compare these IDs to the typed visible records; missing
  or incomplete/late coverage, foreign registry/rights or conflicting
  revision chain fails closed. Coverage reports are deterministic fixture
  assertions, not actual publisher completeness attestations.
- Use `EvidenceStore` and `ResearchView` on only LIVE-visible receipts and
  events at/before cutoff; exact repeat records deduplicate idempotently,
  latest visible revision selected and withdrawals respected. The fixture
  vault contains a policy-rate revision and separate news story published
  before cutoff but received afterward. Their IDs/content are excluded
  from the live source fingerprint, feature proof and model input. Removing
  or modifying those future/late records does not change earlier live output.
  Archive-publication logic remains separate and is never substituted.
- Require comparable consolidated July–September 2026 and prior-year
  quarter, both independent source copies, current revenue/PAT/CFO/capex
  and prior revenue with appropriate units. Use existing exact normalized
  financial queries and YoY, cash conversion, free cash flow derivation;
  conflicting figures or withdrawn required source do not fall back to
  another available source. Current explicit period freshness at most
  100 days; require dated November CPI (at most 45 days) and 23 Dec global
  rate (at most seven days), exact series/region/frequency/unit. Do not
  fall back to an older available macro period.
- `ResearchView.events` groups explicit event key plus complete sorted
  entity identity, not title similarity. Filter by 60-day event time within
  cutoff, preserve distinct events and different entity groups. Retain
  source IDs, record IDs, category, event/publication/receipt timestamps
  and revisions. The example four news copies are two unique events,
  with one filing corroboration. Do not count corroborating filing as a
  third news event. A completely covered window with zero events has
  explicit no-events evidence; missing source cannot mean zero. Raw body
  and title stay inert and are not copied to the feature proof.
- Predeclared toy numerical scaling (not investment advice or calibrated
  economic mapping): bounded ±0.02 financial feature from (revenue YoY in
  percent + cash conversion percent minus 100)/10,000; bounded ±0.01
  macro feature from minus (CPI percent + policy rate percent)/1,000;
  unsigned **activity count**, unique news events/1,000 capped at 0.01,
  not sentiment. FCF is a required comparable evidence check, not direct
  score input. For complete fixture values 15%, 150%, 4.1%, 3.25% and two
  events give 0.0065, -0.00735, 0.002. No-news complete returns 0 activity
  with explicit coverage. The old toy fitted model's positive weight on
  activity does not establish predictive meaning.
- Bind exact selected record IDs, feature proof and source hash, policy,
  cutoff/receipt, and numerical feature digest in the sealed case.
  Replace the current Snapshot's toy fundamental/macro/news inputs with
  these numbers before fitting. Existing source/candle/holdout/veto/review
  and frozen forecast linkage remains active. Blocked context produces no
  context hash, no numerical forecast and no qualified review; all planned
  horizon/profile cases still accounted for, including passive and
  ineligible targets. No prospective outcome generated before complete
  freeze and review seals.

## Limits

All source content, identities, releases, dates and coverage in this
experiment are fictional. The 18/12/12 historical fitting folds remain
toy snapshots, not composed native historical candles/context. Current
21-bar windows do not prove planning lookbacks. No actual publisher
access/rights, causal financial/news signals, AI text analysis, predictive
calibration, production data coverage, API cost or throughput, real trading
or portfolio results are established. Review role doubles and comparator
remain fictional only. No permission to transmit or retain licensed raw
material is inferred.
