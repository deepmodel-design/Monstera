# Extended runtime verification — 24 December 2026

This is an **operational fixture test**, not a real-market backtest or
prospective paper-trading result. The test used the published v2.7.0 source
at commit `b01b98e8908660f34b4b731f752e5b63f7953ebd`. No engine code was
modified for this QA update. No real market feeds, broker account,
credentials, transaction endpoints or Telegram delivery were used.

## What actually ran

- 60 accelerated fictional trading sessions in one persistent five-profile
  league, across multiple deterministic fixture trends. Real elapsed
  observation time was only a few minutes; no three-month validation claim.
- 960 independent active-profile/timeframe workflow runs and 16,032 actual
  recorded agent workflow events, including 661 risk veto events.
- 11 fictional entries, 4 fictional exits and 7 open fictional positions.
  All four active profiles closed their first short-term position at its
  duration limit in cycle 43. Vidura remained the passive proxy.
- Interrupted cycle 12 after two durable profile commits, restarted and
  completed only remaining profiles. Verified no duplicate execution or
  altered completed profile event. Paused/resumed after cycle 20.
- Independent 60-session audit checked all raw-frame hashes across the five
  profiles, all five journal chains, entry delay/expiry/band/quantity,
  unique entry and exit IDs, horizon identity, cash debits/credits, fees,
  modeled realized taxes and realized P/L. Reconciled cash and NAV exactly
  at every completed cycle; re-opening restored the same state.
- 326 unit tests passed (315 existing + 11 new adversarial operational
  execution tests). Extra tests cover opening gaps through stops/targets,
  stop-first ambiguity, duration exits, end-of-day intraday closure,
  expired and delayed entries, sizing, duplicate-exit protection and loss lock.
- Desktop/mobile Chromium displayed all five curves/cards for the 60-session
  league, actual cycle-43 exit audit and no page errors or mobile horizontal
  page overflow. No unexpected runtime exception (one deliberate
  interruption was injected and recovered).

| Profile | Workflow runs | Fictional entries | Fictional exits | Open positions |
|---|---:|---:|---:|---:|
| Bheema | 240 | 2 | 1 | 1 |
| Arjuna | 240 | 3 | 1 | 2 |
| Bhisma | 240 | 3 | 1 | 2 |
| Yudhishtir | 240 | 3 | 1 | 2 |
| Vidura | 0 | 0 | 0 | 0 |
| Total | 960 | 11 | 4 | 7 |

No profitability conclusion is warranted. Even in this synthetic example,
the passive proxy outperformed the active profiles. The 100% displayed
win rates refer to just one fictional closed position per active profile
and are not estimates of future win probability. **NOT READY** remains
the correct real-market status.

## Evidence and reproduction

- [Machine-readable run/audit summary](../evidence/extended_runtime.json)
- [Full 326-test output](../evidence/extended_test_results.txt)
- [Chromium check output](../evidence/extended_browser.txt)
- [Actual 60-session dashboard capture](screenshots/extended-league-desktop.png)

Run the normal suite: `py -3.13 -m unittest discover -s tests -v`.

For a fresh accelerated fixture test in PowerShell (create an empty new
directory; do not reuse/delete a private existing league):
```powershell
$env:PYTHONPATH='.'
py -3.13 tests/extended_runtime.py --state-dir runtime/extended-new --sessions 60
```
This includes deliberate internal interruption and pause/resume checks.
To independently audit an existing completed 60-session fixture league,
use the same command with `--audit-only`. The optional browser script
`tests/browser_extended_runtime.py` expects an isolated dashboard state
root with the fixture league in a `league/` child, Chromium/Playwright
installed for development QA. The normal app requires no extra pip packages.

This QA does not activate a data adapter, certify real investment
performance, or satisfy licensing, real data coverage, employer clearance,
user risk approvals, real cost/tax validation or prospective real-market
paper-trading requirements.
