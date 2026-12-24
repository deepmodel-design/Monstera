# Monstera master roadmap and acceptance gates

> **Current production-scope amendment (24 Dec 2026):** [Forecast-only data-purpose boundary](FORECAST_BOUNDARY.md) supersedes earlier real-market paper competition, virtual capital/returns and alternate-feed assumptions. All paper artifacts below are historical or fictional software QA only. No real Kite data may enter a paper ledger. The production Lab remains blocked pending data rights, exact source quality and real workflow timing; no strategy promotion is authorized.

Planning baseline: 2026-12-24. Owner-approved design direction, proposed timetable, not a committed deadline, investment promise, production deployment, or authorization to trade. See [expanded design specification](LAB_TRADER_SPEC.md). Cash equities only in V1. New implementation remains reviewable on proposal branches and PRs.

## Governance

Research Lab invents and validates strategies with four independent active virtual competitors and a passive benchmark. The separate local Trader provides personal portfolio decision support using explicitly approved, frozen strategy versions. Each phase has measurable entry dependencies and acceptance evidence; follow the critical path rather than forcing a calendar deadline. No synthetic results constitute real-data evidence. Never publish private configuration, account records, credentials, or raw licensed market data. Public changes require reproducible tests, changelog and review; main changes require explicit maintainer approval.

## I. Software implementation

| Phase | Tentative window | Responsibility | Dependencies | Deliverables and acceptance gate |
|---|---|---|---|---|
| 1. Lab foundation | Dec 2026 | Engineering and Lab research framework | Approved charter, fictional fixture, independent profiles | Four independent competitors with equal starting virtual capital; Vidura passive reference, versioned strategies, simulation, MIS, risk limits and dual scoreboards. Reconcile virtual P&L/cash and verify all offline tests. **Current status:** offline prototype and PRs #1–4 proposed, not merged; no live broker activation. |
| 2. Private cloud backend and Windows Lab Viewer | Late Dec–mid Jan | Engineering | Phase 1, authorized runtime and secure transport, Windows verification environment | Authenticated read-only viewer; actual events, outcome and health reporting; bounded jobs with durable interruptions and recovery; one-click Windows installer and updates. Verify integration, authorization, absence of leaks, clean install/upgrade/rollback. No public listener or unapproved resource purchase. |
| 3. Historical data and research | Jan–Feb | Lab competitors, data quality and independent validator | Phase 2 runtime, permitted data, point-in-time records and appropriate costs | Independently discover and backtest intraday, swing, short and long-term cash-equity strategies. Audit coverage, identifiers, corporate actions, delistings, timestamp availability, liquidity, execution costs/taxes. Freeze holdout and criteria, track all attempts, test across regimes. Reproduce independent results; no look-ahead or survivorship contamination; no qualified strategy without sufficient evidence. |
| 4. Separate Trader application | Jan–Mar, parallel with Phases 2–3 and later validation | Trader engineering | Approved UX/profile/risk design; strategy-package contract; lawful data access prior to actual integration | Local Windows app independent of external AI API; approved package import; cash-equity common pool, allocation, risk/crisis veto, conflict resolution and scaling; signals, actual-fill reconciliation, alert history, attribution, MIS, encrypted daily rolling backup/restore. Verify end-to-end offline simulator, identity/approval checks, resource and privacy constraints, installation/recovery and no real order routes. |

## II. Prospective paper-trading stages

| Phase | Tentative window | Responsibility | Dependencies | Deliverables and acceptance gate |
|---|---|---|---|---|
| 5. Paper competition setup | Feb earliest | Lab operations and independent validator | Phases 2–3, authorized market-data input, fixed version and predeclared evaluation | Open reproducible virtual books with equal initial capital and separate risk profiles; freeze benchmark, costs/taxes, fill and liquidity assumptions and strategy versions. Show workflow, simulated trades/holdings, P&L and costs in Lab Viewer. Verify paper-only accounting and no real orders. Prospective validation starts only when data and runtime are ready. |
| 6. Forward paper competition | At least 3 months, tentative Feb–May | Independent competitor agents and validator | Phase 5, uninterrupted/appropriately recovered operation, adequate independent observations | Daily simulation using actual authorized market inputs and realistic assumptions; weekly review, benchmark comparisons, stress and regime evidence. Gate: positive net return after modeled costs/taxes, materially superior comparable risk-adjusted benchmark performance, consistent acceptable unseen-regime outcomes, risk compliance and sufficient sample size. Three calendar months alone do not qualify. New versions compete separately, never rewrite history; no forced winner. |
| 7. Independent strategy selection and approval | May–Jun earliest | Independent Strategy Selection Committee; final owner approval | Sufficient Phase 6 evidence and separate risk-profile-specific allocation blend validation | Ranked shortlist, versioned package/card, evidence, costs, risk, limitations, comparison to champion and transition cost where applicable. Verify reproducibility, integrity, compatibility, portfolio suitability and explicit version-specific approval. All candidates may be rejected or deferred. |

## III. Pre-production, pilot, and production

| Phase | Tentative window | Responsibility | Dependencies | Deliverables and acceptance gate |
|---|---|---|---|---|
| 8. Trader UAT / dry run | Jun tentative | QA and individual account owner | Phases 4 and 7; Windows environment; authorized read-only integration if applicable; regulatory/broker/employer checks | Import and verify approved packages; end-to-end virtual dry run with actual logic, reconciliation, alerts, outages, stale data, risk limits, delayed confirmation, backup/restore and upgrade. Zero unresolved material safety or reconciliation defects; explicit user sign-off. No real orders by Trader. |
| 9. Controlled manual production pilot | Jun–Jul earliest, conditional | Account owner personally executes any orders; Trader decision support | Phase 8, approved capital/profile, current broker and applicable clearances | Start with limited approved capital; log actual fills, costs, risk and realized vs modeled behavior, operational incidents, pause/reduce risk as required. Sufficient satisfactory actual-use evidence, no unresolved material operational failure, risk limits respected, accurate ledger. Scale only with explicit owner review; no guaranteed return or fixed pilot completion date. |
| 10. Regular production and continuous improvement | After successful pilot | Owner and maintainers | Successful Phase 9; separate review for expansion | Gradual approved capital/strategy scale-up, ongoing failure review, champion/challenger evidence, version-specific approvals, secure verified releases and recovery. No automated propagation from Lab. Optional automated broker order execution is a separate regulated feasibility, compliance and safety review, not part of initial manual release or authorized by this document. Account owner retains control. |

## Critical path and reporting

- Data readiness → frozen validated historical strategies → minimum three months prospective paper trading with adequate independent evidence → committee recommendation and explicit approval → UAT → limited manual pilot → production scale-up.
- Software and historical validation planning: Dec 2026–Mar 2027. Earliest conditional manual pilot: Jun–Jul 2027, not a promise. If data, sample size, compliance or safety gates fail, adjust schedule; never lower the bar.
- Trader build can overlap Lab development and validation; research continues after production.
- Each checkpoint reports verified changes/tests/limitations, current milestone, blockers and next step. New GitHub proposals link to the acceptance evidence. Maintainers should check this roadmap and the actual PR/branch status, not infer shipped features from proposed dates.

## Sources and reference

- [Current expanded Lab/Trader design proposal](https://github.com/deepmodel-design/Monstera/pull/4)
- [Research Lab foundation PR #1](https://github.com/deepmodel-design/Monstera/pull/1), [strategy research PR #2](https://github.com/deepmodel-design/Monstera/pull/2), [workflow/MIS PR #3](https://github.com/deepmodel-design/Monstera/pull/3)
