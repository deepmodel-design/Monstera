# Workflow and MIS reporting (milestone 3 proposal)

**Status:** fictional-data software QA only. This branch has no real market data, no order capability, and no hosted service or Windows installer. The software is NOT READY for real-money decisions.

## Stock funnel

The local dashboard's Stock funnel tab shows each active competitor separately. Counts are derived from the immutable input manifest and recorded agent events, not animations or invented stock counts. The fixture currently has four distinct fictional securities, each representing a time frame. Each gate displays the cumulative intersection of surviving candidates; parallel analysts may still evaluate a candidate rejected elsewhere. Counts distinguish unique securities from candidate paths. Pending, rejected, vetoed, skipped, paused, interrupted and stale states are explicit. Click a candidate to inspect the recorded stage decisions and evidence. The live view is updated by the runner as events arrive; only successfully committed runs enter historical statistics.

## MIS reports

Select a competitor and cycle/date range; filter by time frame, sector or model. The reports show marked daily equity, realized net exit P&L, changes in unrealized net P&L, fees, estimated simulated taxes, individual entry/exit fills and open positions. Net P&L reconciles to the change in portfolio NAV (realized lifetime net exit P&L plus the change in unrealized P&L, including entry expenses). Benchmark Vidura is passive NAV only; it has no fictitious active trade records. Filters produce attribution views, not a new standalone portfolio. Export daily, trades, breakdown or positions as CSV.

From the project root, with the appropriate fictional league state directory:

```sh
python -m monstera.cli funnel-status --profile bheema --cycle latest
python -m monstera.cli funnel-status --profile arjuna --cycle live
python -m monstera.cli mis --profile bheema --start 1 --end 2
python -m monstera.cli mis --profile bheema --from-date 2026-11-23 --to-date 2026-11-24 --csv trades
```

Optionally supply `--state-dir` to point to an existing league.

## Evidence

- 359 offline tests passed, including 11 new dedicated reporting tests and authenticated HTTP reporting tests.
- Real Chromium browser QA verified the committed fixture funnel, evidence drill-down, MIS blotter and reconciliation, passive benchmark, CSV download and responsive mobile layout.
- CLI smoke test exercised two actual fictional sessions, 11 funnel gates, two daily rows and two paper fills.
- Prior 60-session fixture: 300 daily rows across five profiles; 15 paper fills across the four active profiles; cash, positions and P&L reconciled with maximum absolute residual below INR 0.00000001. All original journal bytes remained unchanged.
- No real market validation, external notification, live data connection or financial profitability claim.

Next: authenticated private cloud job transport, a read-only viewer and secure data coverage/rights audit. Hosted availability and packaged Windows install/upgrade must be independently verified.

Actual synthetic-data dashboard captures: [stock funnel](screenshots/workflow-funnel.png) and [MIS report](screenshots/mis-report.png).
