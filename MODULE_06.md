# Module 6 — Private research control room (v2.6.0)

A responsive local browser dashboard, independent synthetic paper archives and
user-recorded manual portfolio. **No broker connection, order code, real price
feed, executable alerts, or Telegram delivery.** Everything in the public
repository is source code and fictional example evidence.

## Open Monstera (Windows 11/10)

1. Open the repository folder in File Explorer. Click the address bar, enter
   `powershell`, press Enter.
2. If you cloned earlier, run `git pull --ff-only`. Otherwise use GitHub's
   Code → Download ZIP, extract to a new folder first.
3. Run:
   ```powershell
   py -3.13 -m monstera.cli dashboard --open
   ```
   No pip dependencies are required. The terminal prints a private local URL
   and opens it in your default browser. Keep PowerShell open. If the port is
   busy, add `--port 8766`. Use Ctrl+C to stop the server.
4. On Linux/macOS substitute `python3` for `py -3.13`.
5. Choose Agent workflow → Bheema → Short term → Run fixture agents.
   The actual engine records every event; the UI streams the genuine records
   over SSE and allows replay by selecting an archived run. Fast fixture
   processing may complete in less than a second, so all events may appear
   at once. **No fabricated pacing or live price simulation.**
6. Competitor arena: switch horizon/fold. The historical chart and table
   come from synthetic walk-forward accounting, not an estimated live NAV.
   The "Archive fixture backtest" control runs all four active profiles for
   the selected horizon (selected profile is ignored for this replay),
   saves each full result to a separate profile-local archive and refreshes
   same-window scores. Long term can take longer. These are not prospective
   paper trades or evidence of a profitable strategy.
7. Actual portfolio: enter only your own already completed cash-equity
   trades, with ISIN, symbol, unique contract-note/local reference, horizon,
   execution date/time, quantity, price and fees. Record original purchases
   before sales. Exact historical FIFO cost basis including fees; no implied
   cash or live price. Correction appends a void record, without erasing
   original history; unsafe corrections which cause an oversold position
   or change an open holding's horizon are refused.

## Interface

- **Competitor arena:** five profiles, matched capital/dates within each
  horizon/fold, equity curves sampled from real fixture-accounting marks,
  net and real annualized return where valid, drawdown, win rate/win/loss,
  Sharpe-based rank only where session count supports it, and open count.
  Vidura is a synthetic fund proxy, not actual Nifty 500. Each fold and
  horizon is a standalone sleeve, no fictitious combined NAV. A combined
  profile/timeframe allocation and live scores require Module 7.
- **Workflow**: nine explicitly ordered agent nodes connected in a pipeline.
  Queued means no event yet; running/completed/rejected/veto/skipped/error
  come only from actual journaled engine execution. Engine time and historic
  evidence cutoff are displayed separately, with reasons and evidence hashes.
  Expand event provenance, replay any archived run, or inspect the immutable
  chronological log. Network stream is local, authenticated, reconnectable
  from a sequence cursor. Interrupted jobs stay in the history.
- **Ideas:** profile, symbol, timeframe, band, stop, target, expected
  sessions, size, unavailable probability, supporting and opposing reasons,
  dated synthetic sources, expiry, follow-ups, and a Telegram **text preview
  only**. Expiry is recorded once; verified fixture quote follow-up can record
  stop or target touch (not evidence of a fill); data-invalidated and review
  follow-ups require typed dated fixture evidence. Cannot send anything.
- **Actual portfolio:** separate append-only audit database, explicit manual
  completed-fill confirmation, FIFO lots and cost-basis horizon split. No
  mark-to-market, balances, personalized taxes or portfolio performance
  calculation without verified inputs. Do not enter personal data into the
  public GitHub issues or commit runtime state.
- **Validation & controls:** fixture calibration counts, blockers, persistent
  demo pause and horizon switches, permanently engaged real signal kill
  switch. Pausing stops new fixture operations and stops further agent
  processing at event boundaries. A running historical calculation may
  finish and archive its evidence, but cannot update the scoreboard while
  paused. No actual horizon can be enabled in this module.

## Local security, storage and limitations

Loopback-only (127.0.0.1), random per-process private URL exchanged for
HttpOnly/SameSite cookie, exact Host/Origin checks, CSRF token for mutations,
no CORS, restrictive CSP, no logs of bootstrap secret, no external resources.
Do not expose the HTTP service to the network, run one dashboard process per
state directory, and do not share the printed private URL. A full authenticated
remote service, TLS, device/OS isolation, backups and production operational
security are future deployment decisions.

State defaults to `runtime/dashboard` (gitignored): independent profile
SQLite audit/outbox/paper files, per-job agent journals, and separate private
actual records. Do not edit or delete journals. The hash chain detects common
tampering but is not an external cryptographic attestation. Keep secure local
backups. No plaintext API keys are needed. Actual and paper records never
write into repository source. Only synthetic public fixtures are checked in.

Real data, Telegram transport/recipient authorization, combined league NAV,
real holdout validation, employer rules and owner risk settings, prospective
paper observation and production infrastructure are still pending.
All actual strategies stay **NOT READY**.

## Tests

```powershell
py -3.13 -m unittest discover -s tests -v
```
Optional visual QA (development only): install Playwright and its Chromium
browser, then from the repo root use
`PYTHONPATH=. python tests/browser_smoke.py` (PowerShell:
`$env:PYTHONPATH='.'; py -3.13 tests/browser_smoke.py`).
`MONSTERA_TEST_CHROMIUM` can specify an existing Chromium executable.
The QA suite tests browser rendering, workflow stream, manual fixture fill,
pause and mobile layout. No dependency on a browser library at runtime.

Next module requires owner approval: integrated prospective fixture runner,
monitoring/health, operational recovery and production-readiness gates.
