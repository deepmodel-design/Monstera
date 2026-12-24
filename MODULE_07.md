# Module 7 — Integrated operational release (v2.7.0)

All seven **offline software modules** are now integrated. Monstera is
signals-only. There is no execution, modification or cancellation of orders,
automatic brokerage authentication, F&O or leverage, and no actual account
or paid service is connected. All active strategies remain **NOT READY**.
This is not production acceptance or a validated strategy. No return promise.

## Install and use (Windows, baby steps)

1. Install Git for Windows and Python 3.13 (3.12 also tested). If already
   installed, open a fresh PowerShell and type `git --version` and
   `py -3.13 --version`.
2. New installation (no existing folder):
   ```powershell
   cd $HOME
   git clone https://github.com/deepmodel-design/Monstera.git
   cd Monstera
   ```
   If you earlier cloned Monstera, use `cd $HOME\Monstera`, then
   `git pull --ff-only`. If you downloaded ZIP, download the current archive
   from GitHub and extract separately. Do not overwrite private runtime data.
3. Verify that Python can import the project:
   ```powershell
   py -3.13 -m monstera.cli doctor
   py -3.13 -m unittest discover -s tests -v
   ```
   No additional runtime pip package is needed. Doctor shows real readiness
   blockers by design, not an installation fault.
4. Open the interface:
   ```powershell
   py -3.13 -m monstera.cli dashboard --open
   ```
   Keep this window open. A private link opens on the same computer. If the
   port is occupied use `--port 8766`. Never share the private URL. Pages:
   Competitor arena, Agent workflow, Research ideas, Actual portfolio,
   Validation & controls, and **Paper operations**.
5. In Paper operations click **Advance one fixture session**. Inspect 5
   independent virtual portfolios, current fixture-marked cash/value,
   drawdown, realized gains, open positions, exposure by horizon, pending
   ideas, and per-cycle audit (actual processing time separate from fictional
   market dates). Two sessions typically create held fictional positions.
   Real market data and Telegram are deliberately disconnected.
6. To run the rehearsal automatically, open a second PowerShell in the same
   repository and type:
   ```powershell
   py -3.13 -m monstera.cli paper-runner
   ```
   Default: one fictional session then one every 30 minutes while this
   process is running; fixed delay, no missed-session catch-up. Do not run
   two processes on the same league. Stop with Ctrl+C. The demo stops after
   120 fictional sessions to bound the exercise. It is **not** 120 actual
   trading sessions or evidence of real returns; real wall-clock receipts
   are recorded independently. To do one cycle without the GUI:
   ```powershell
   py -3.13 -m monstera.cli paper-runner --once
   py -3.13 -m monstera.cli paper-status
   ```
7. If paused, use the UI or `py -3.13 -m monstera.cli paper-control resume`.
   Disable a fictional horizon with `paper-control disable --horizon intraday`;
   restore with `paper-control enable --horizon intraday`. Changes take
   effect on the next cycle. Existing positions can still reduce risk.
   A drawdown lock requires an explicit synthetic review below its threshold;
   `paper-control review --profile bheema --reference "reviewed fixture"`.
   This does not authorize actual capital or lift the real kill switch.
8. Troubleshooting: stop extra processes; inspect the status/heartbeat and
   last complete cycle. If interrupted, restart the same runner in the same
   state folder; it verifies and finishes the missing profile-cycle commits,
   without replaying completed profile fills. If the journal is corrupted,
   stop and restore a verified backup; don't delete state or force a restart
   of a mismatched configuration. Use a separate `--state-dir` for new
   experiments. Actual manual ledger is separate. On Linux/macOS use
   `python3` instead of `py -3.13`.
9. Uninstalling the development software: stop both terminals. Keep a secure
   backup of `runtime/dashboard` if you want your private history. Delete the
   extracted/cloned Monstera program folder only once you are sure you have
   the backup. Never delete runtime data you intend to retain.

## Integration design

- One shared immutable fictional raw frame per session, 4 active competitors'
  independent agents/models/position accounting and one passive Vidura
  total-return proxy. Each profile starts with equal ₹10 lakh virtual capital
  and a provisional 25% sleeve per horizon. These are sandbox settings, not
  owner-approved real capital. Each horizon operates a distinct fictional
  security, retaining immutable raw histories and dated financial/news/macro
  vintages; future releases are not offered to agent features before cutoff.
  Fixture liquidity is explicit and fictional, not exchange-wide coverage.
- Full nine-agent research workflow at a 10:30 synthetic intraday cutoff and
  daily close for other horizons. Research band and expiry allow a later
  eligible virtual entry; 30-second delay strictly before next bar open;
  no same-bar fill. Open positions share one cash ledger per profile; risk
  limits include across-sleeve/cash/max position/sector/stock/aggregate risks
  and strict <1% illustrative ADV. Existing positions managed at stop/target,
  gap and duration, stop-first if both intrabar; no holding migration or
  averaging down, no real money or actual order controls. Averaging-up and fundamental exits on real user holdings are intentionally not activated; their complete historical validation and authorized position/mark data remain pending.
- Daily opening information processed before intraday bars. Daily bar
  high/low/close only processed at its close, not before intraday scan.
  This intentionally coarse fictional timing is not tick-resolution exposure
  or execution verification. Risk locks update with all observable marks and
  persist; synthetic drawdown review is required after recovery.
- Profile-specific append-only hash-chain journals store each cycle atomically,
  its independent actual engine events, evidence/digests, entry/exit and
  expiry records, complete book state and modeled fees/taxes. A separate
  raw-cycle coordinator commits only once all five profiles have durable
  results; interrupted partial cycle resumes remaining profiles without
  duplicating earlier fills. Frozen raw frame digest and configuration must
  match on recovery. Only completed equal-date cycles appear in scoreboard.
  OS process lock prevents duplicate runners. Heartbeat/stale status,
  synthetic pause and horizon controls are kept locally. No catch-up cycles.
- Combined profile standings are marked NAV after modeled fees/realized
  taxes, with open positions, pending ideas, horizon exposure, drawdown,
  win rate and average wins/losses. Vidura buys a fictional proxy once and
  marks it with a fixture tracking expense. No artificial liquidation of
  unrealized positions; marked unrealized taxes not claimed. Risk-adjusted
  rank requires at least 20 daily marks and uses a zero-risk-free proxy.
  Realized/live paper results and historical backtest evidence remain distinct.
- Data-source protocol and exact GET-only Kite read-plan adapter include
  cash-equity market quote, instrument master and candle paths; *real HTTP*
  transport is deliberately not wired into CLI, runner or dashboard. It
  requires a separately verified dated provider grant and explicit opt-in,
  externally provided credentials, TLS, no redirects, conservative throttle,
  missing-key rejection, timeout/no tight retry and token-invalidated halt.
  No secrets in repo/logs, no session exchange, user-account read or order
  routes. Current code accepts only synthetic evidence into strategies;
  real source normalization/coverage/rights acceptance and live stream
  integration remain pending. REST snapshots are not WebSocket ticks.
- Private delivery boundary is implemented and fail-closed: no Telegram
  bot, secret or recipient configured, no outbound communication. A future
  authorized transport requires owner-reviewed recipient/data rights,
  calibrated real-market validation, kill-switch state and final activation.
  Local preview and expiry/follow-ups work already.

## Provider/legal limits (verified at build)

[Kite API market quotes](https://kite.trade/docs/connect/v3/market-quotes/)
documents instrument/quote GET paths, quote batches up to 500 and partial
responses. [Kite limits](https://kite.trade/docs/connect/v3/exceptions/)
document one quote request/sec and three history requests/sec. The adapter
uses a conservative global 1 req/sec; live stream transport is a separate
future integration. [Kite WebSocket](https://kite.trade/docs/connect/v3/websocket/)
documents subscription capacity. [Zerodha data policy](https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/can-i-use-historical-and-live-data-taken-from-kite-connect-api-on-other-platforms)
prohibits displaying its API market data on other platforms; an authorized
vendor/explicit data rights for the proposed private dashboard and alerts
are necessary. [NSE non-display policy](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/Non_Display_Policy.pdf)
covers automated use/decision support. [SEBI research analyst information](https://investor.sebi.gov.in/research_analyst.html)
and [SEBI retail algo framework](https://www.sebi.gov.in/legal/circulars/feb-2025/safer-participation-of-retail-investors-in-algorithmic-trading_91614.html)
must be reviewed for intended deployment. This project offers private,
signals-only research, no public specific recommendations or execution.
No live connection until rights and employer compliance confirmed.

## Review before enabling real operation

| Area | Offline build | Remaining before real use |
|---|---|---|
| Risk/competitors | Profile isolation, locks, sizing, ledger | Owner capital, sleeve allocation, limits, liquidity and time-frame/employer decisions |
| Universe/feed | Fixtures and read-only contracts | Licensed actual master/calendar/ASM/GSM/TT/SME, delisted and historical data, real-time feed |
| Data/agents | PIT fixture revisions, numeric agent models | Real dated financials, macro, sector/news and verified provenance |
| Research validation | Chronological replay, cost/tax fixtures, calibration, paired model checks | Actual 10+ year licensed history, full-agent unseen tests, real costs/taxes/inflation, benchmark and ablation evidence |
| Dashboard & alerts | Desktop/mobile private app, genuine event stream, previews/manual records | Authorized current marks/private source display, real hosting/TLS, Telegram recipient and external transport |
| Paper league | Automated fictional session engine, locks and recovery | Unaccelerated prospective **real-market** paper trading ≥3 months and enough mature observations, independent validation; cannot backdate |
| Deployment | Local stdlib, swappable contracts, no paid dependency | Owner chooses on-prem/cloud, data provider/plan, operational security and authenticated activation |

A successful software test does not authorize real-market operation. In
particular there is no valid return forecast yet. The next action is owner
review and separate approval of data rights/provider, employer permissions,
capital and limits, validation criteria and deployment choices. Do not ask
for API secrets in public GitHub or chat; secure local settings are required
only after those decisions.
