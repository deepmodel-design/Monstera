# Module 3: point-in-time filings, finance, macro and news

Version 2.3.0. This is a **fixture-only evidence layer**, not live data retrieval or a trained model. From the repository root:

```powershell
py -3.13 -m monstera.cli evidence-demo
py -3.13 -m unittest discover -s tests -v
```

On Linux/macOS replace `py -3.13` with `python3`.

## Raw evidence and clocks

A normalized JSON manifest contains independent source and rights registries plus typed financial, macro, official filing and news records. Exact schema, finite decimal strings, timezone-aware event/publication/receipt timestamps, immutable records, body SHA-256 integrity, full-record hashes and source IDs. No raw external text executes or issues instructions; the example deliberately includes hostile text as an inert string. All records explicitly synthetic. A manifest claiming real-source rights is still blocked at this stage. Do not put actual downloaded publications or personal data in this public repo.

Two explicit clocks:
- **LIVE_RECEIPT**: the earliest usable timestamp is receipt, never merely the announced publication time.
- **VERIFIED_ARCHIVAL_RELEASE**: independently verified original release publication time may be used for historical replay, otherwise receipt remains the availability date. This cannot make an unverified revision visible early. Fixture metadata demonstrates the contract, not actual timestamp verification for any real data.

Shares the immutable *raw* store only. Each profile will independently calculate its own features and model state in later modules. Document text is untrusted data; consumers must treat it as quoted evidence, never a directive. The UI must escape HTML and must not expose personal or licensed content. Strict registry, source kind and research/storage/paper permissions validated before ingestion. No network adapter, secret, scraping or LLM.

Revision chains scoped to source and document family, exact next revision, previous full-record hash, unchanged observation identity, monotonic release/receipt. Duplicate identical content is idempotent; same source/observation must revise within the same family, not silently fork. As-of views keep the latest available revision only; older releases remain in raw history; withdrawals hide the observation only after their own availability. Missing values remain unavailable. This is an immutable in-memory fixture snapshot and loadable manifest; durable licensed ingestion and operational storage are future integration work.

## Financial statements
- Exact ISIN, consolidated/standalone, standard quarter/half-year/year or balance-sheet point. Flow and stock metrics must use their respective periods. INR rupees/lakhs/crores normalized, ratios and bps kept explicit, EPS not confused with profit or share count. Capex recorded as positive cash outflow. Nonstandard reporting periods must be mapped explicitly by a future audited adapter, not assumed quarterly.
- Historical comparative releases must share exact observation identity; separate sources that disagree on a reported number fail closed. Do not silently carry removed metrics from previous revisions. No summing cumulative and quarterly flows, crossing scopes, filling missing values, or treating losses as percentage growth from a positive base.
- Deterministic revenue/PAT/EPS YoY growth only with matching periods and positive base; cash conversion CFO/PAT only with positive profit; free cash flow CFO less capex. Return data-source record IDs, unit and missing-data reason. These are building blocks, not valuation/forecast recommendations.
- Financial metric types include debt, cash, equity, shares, receivables, and lender GNPA, NNPA, NIM and capital adequacy. Sector-appropriate scoring, dilution and audited action adjustments are future stages.

## Macro and news
- Domestic and global macro observations with series ID, region, frequency, seasonal adjustment, correct unit (incl. percent, index, INR/USD, crude oil USD/barrel), observation period and independent release/revision clocks. No mixing level vs growth rate, units or different seasonal adjustments. A new revision never rewrites an earlier backtest.
- Filings/news store issuer IDs, category and supplied event identity, source/title/raw text and publication/availability. Group related source-supplied events without interpreting their importance; distinct source records retained. No automatic sentiment, fabricated probabilities or unverified causal impact. Withdrawals and corrections become effective at their own availability time.

## Proposed production data-source adapters (not connected)
- Exchange corporate disclosures/results, corporate actions and shareholding: [NSE](https://www.nseindia.com/companies-listing/corporate-filings-announcements), [BSE](https://www.bseindia.com/corporates/ann.html), issuer investor-relations releases; [SEBI](https://www.sebi.gov.in/) regulatory releases. Use original publication timestamp and exact filings; prefer audited/primary releases, maintain citation URL and content hash. Obtain allowed machine-readable feed/filing ingestion terms before enabling.
- India macro: [RBI DBIE](https://data.rbi.org.in/), [MoSPI](https://www.mospi.gov.in/) official data/releases. Date GDP/CPI/IIP release vintages, policy rates, liquidity, INR exchange rates separately; do not scrape prohibited endpoints.
- Global macro: [Federal Reserve](https://www.federalreserve.gov/), [ECB](https://www.ecb.europa.eu/), [BLS](https://www.bls.gov/) and other official national statistical release calendars. Maintain units, region, publication clock, methodology and historical vintage. For commodities/index data and news use licensed sources only; record applicable distribution terms. Media reporting cannot override verified financial disclosures and source conflicts need review.
- Real integrations, automated processing/retention and private derived display require explicit rights and owner authorization. A public repository is not a public dashboard or signal service. No live data assumed or uploaded.

## Verified example
Fictional quarter revenue growth is **25%** before the restatement and **15%** after it. Cash conversion 120% to 150%; FCF remains ₹11 crore. Domestic CPI earlier release 4.2%, revised 4.5%. These are made-up numbers specifically to test look-ahead and revisions. The original releases remain recorded. There are 10 distinct raw records and eight effective records before the later two revisions. Three retained sources group under one fictional event. All strategies NOT READY.

Next phase after explicit approval: per-profile agents and quantitative baselines/regime classification. No actual model training, real quotes or alert delivery in this phase.
