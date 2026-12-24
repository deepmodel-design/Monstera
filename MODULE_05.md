# Module 5: Validation engine (2.5.0)

**Offline foundation only. All strategies remain NOT READY.** No real account,
market data, provider credentials, external delivery, or order API. The public
repository contains fictional price series and illustrative costs only.

## Run

From the repository folder:
```powershell
py -3.13 -m monstera.cli validation-demo
py -3.13 -m unittest discover -s tests -v
```

The demo generates deterministic fictitious weekday/session histories (not an
NSE trading calendar), 4 independent active profiles × 4 horizons × 2 forward
folds. Each fold starts at ₹10 lakh virtual capital and resets separately. The
long-horizon fixture covers over ten calendar years in the two forward spans
combined. No actual Nifty 500 or real stock prices are used. The same synthetic
total-return proxy supplies Vidura's comparison in each evaluation. The
included JSON is actual output of the offline run, not performance evidence.

## Design and controls

- `replay.py`: typed raw-bar tapes; explicit expected-time coverage and no
  duplicate/misaligned bars. Separate profile/horizon virtual sleeves, no
  cross-profile signal. Multiple securities supported; no new entry on
  existing holdings, no leverage, no orders. Missing terminal data fails;
  historical delisting uses an explicit terminal payoff (including zero).
- Signal evidence cannot be future-dated. Entry only at an eligible open
  strictly after signal time + delay, before expiry and within entry band.
  Use the open before close/high/low. Gap losses use the actual open; if both
  stop and target touched, the adverse stop is assumed first. Favorable target
  gap uses the target. Unknown execution data/zero-volume halts reject the
  dataset pending a dedicated halt adapter. Intraday closes at session end.
- Checks cash, position count, sector/single-name caps, per-trade and aggregate
  risk with stop-gap stress, median liquidity floor, strictly below 1% ADV.
  Day/week and peak drawdown locks block new entries, not exits; max fall
  remains a loss threshold, **not** protection against actual gaps. Equity is
  marked at bar open and close, not a claim about worst tick-level drawdown.
- Raw split/bonus factors transform share quantities and existing stop/target
  levels; reject unverified fractional entitlement treatment. Dividends and
  terminal payouts require dated records; no fabricated recovery. Price-model
  training currently refuses corporate-action tapes until a verified
  point-in-time adjusted-price adapter is integrated.
- Date-bounded charge schedules require an explicit value for brokerage,
  statutory buy/sell levies, exchange service charges, GST, stamp, demat,
  slippage, spread and three illustrative gain-tax rates plus dividend tax.
  Slippage and spread worsen fill prices; fees/taxes are separate cash debits.
  This is **not** India's actual tax schedule, nor a personal tax calculation.
  Positive realized gains taxed individually, without loss offsets,
  exemptions, surcharge, cess, tax-year netting or advance-tax timing.
  Real schedules must distinguish product/venue/date, tax treatment and
  taxpayer circumstances before use. No assumption that inflation is 4% in
  actual testing: synthetic demo uses a stated illustrative 4% annual factor.
- Vidura is a synthetic buy-and-hold total-return NAV-like proxy, fractional
  units, dated gain tax and stated illustrative annual tracking/expense load,
  same start/end/capital; real authorized fund NAV, tracking costs and
  fund-specific taxes must replace the proxy. Metrics include return, excess,
  real annualized return for ≥1 year only, marked max drawdown, win/loss,
  zero-risk-free Sharpe proxy when ≥20 session marks. No ranking based on
  fictional returns.
- `validation.py`: fixed walk-forward folds, fit only matured non-overlapping
  training labels, cutoff before test start, no label look-ahead; frozen
  price-only baseline per profile. Each fold resets capital; no claiming
  compounded league results. `signal_from_agent_run` bridges Module 4's
  approved research envelope and sizing cap into replay without bypassing risk
  or committee. Full nine-agent historical simulation needs verified
  chronological financial, news, macro, eligibility and adjusted price data.
- Calibration uses strictly nonoverlapping resolved events; prior folds only,
  fixed bins with Beta(1,1) smoothing; missing/small bins return no probability.
  Timeout counts no target; administrative final liquidation is censored.
  Brier score against prior-only base rate, ECE/reliability on subsequent
  unseen outcomes. Real calibration needs enough independent observations in
  each profile/horizon/regime; no number is issued to a live alert.
- Paired model replacement and agent ablation comparison contracts require
  matching frozen unseen test-set identity, capital, dates, profile and
  horizon. No replacement or removal authorized by fixture output; mandatory
  data/risk/committee controls cannot be ablated. Real ablation runs pending.
- Readiness gate reports all blockers: real data rights/completeness,
  delistings, costs, chronological holdout, 10 years for long-term, benchmark
  outperformance, drawdown, calibration, at least 92 days prospective paper
  and owner-approved criteria. Final activation is deliberately disabled by
  design even when other fields pass.

## Remaining integration

Actual authorized NSE/BSE history and delist/corporate-action/adjusted-price
data, complete historic fundamental/news/macro coverage, index-fund NAV
and point-in-time exchange calendar, product/date-specific cost and tax
schedules. Full nine-agent walk-forward/ablation and independently frozen
multisecurity holdout, verified real inflation, approved risk and calibration
thresholds, then prospective paper trading for at least three months (long
horizon may need longer). No real return assertion or automated execution.

Next module, after approval: separate manual holdings ledger, paper
portfolio scoreboard, private dashboard and genuine live agent workflow
events, plus private Telegram outbox and follow-ups.
