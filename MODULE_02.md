# Module 2: verified instrument universe and fixture feed

This module preserves all of Module 1. All examples are synthetic. Run `python -m monstera.cli universe-demo` and `python -m unittest discover -s tests -v`.

## Universe
- NSE and BSE security identity as-of effective time **and** source availability. ISIN identity is stable across the sample rename, and the delisting record remains queryable historically. No future token mapping, guesses from tickers, or survivor-only filter.
- Dated complete master membership and surveillance snapshots, exact series/group, token conflicts, duplicate symbol and ISIN checks. Fail closed if requested exchange snapshots or calendar coverage incomplete. Exclusions from one venue block the same ISIN on the other. Best eligible venue chosen by median completed-session turnover.
- Six **calendar** months from local date minus six calendar months (month-end clamped), through last completed session at decision time. Verified calendar records for every date, including weekends/holidays/special-session times. No zero-filled data. A new listing with insufficient history is excluded.
- ₹5 crore median turnover proposed floor inclusive. Mean daily turnover kept separately; proposed quantity must satisfy strictly less than 1% of ADV in Module 1 sizing. Every expected session needs a verified record. Past revisions are used only if known by cutoff; conflicts and gaps block the affected listing. The output includes window dates, session counts, median and mean, diagnostic issues, and a source-record digest. The eligible row converts into the liquidity gate contract. Actual settings remain unconfirmed for real alerts.
- Synthetic example: 8 currently listed venue rows, 4 distinct securities, 1 eligible ISIN; 131 completed sessions on the synthetic calendar and ₹7 crore median / mean on the selected exchange. Delisted historical security preserved. The calendar is a fixture, not actual NSE holidays or coverage.
- Liquidity is an entry eligibility test, not guaranteed executable capacity; future realistic slippage and participation models, gaps, intraday depth and fill delay will be validated separately.

## Read-only feed
- Offline fixture transport only; no actual credentials, session, socket or HTTP client. Deep copies isolate fixture payloads. Exact GET allowlist and explicit research rights.
- Parse instrument dump, match exchange/symbol/token with known dated identity, cash EQ only and unit lot; no inferred ISIN. No derivatives.
- Match quote identities at quote observation, validate observed/last-traded/receipt times, session, positive bid/ask and depth. Retain actual last-trade time, rather than using quote refresh as freshness.
- Candle timestamps must resolve during verified historical session; completed OHLCV only at cutoff, invalid/duplicate bars rejected. Daily and intraday endpoints modeled separately.
- Subscription planner enforces maximum 3,000 per socket and three sockets, flags overflow rather than pretending whole-market coverage. No live WebSocket implementation yet.

Module 2 tests synthetic data access and integrity, not predictive or actual coverage. See README for legal data-use limitations. Module 3 requires approval.
