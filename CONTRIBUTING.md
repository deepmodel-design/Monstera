# Contributing to Monstera

> **Current production-scope amendment (24 Dec 2026):** [Forecast-only data-purpose boundary](docs/FORECAST_BOUNDARY.md) supersedes earlier real-market paper competition, virtual capital/returns and alternate-feed assumptions. All paper artifacts below are historical or fictional software QA only. No real Kite data may enter a paper ledger. The production Lab remains blocked pending data rights, exact source quality and real workflow timing; no strategy promotion is authorized.

Monstera is a public, research-only Indian equities project. The current baseline runs on fictional data, not live markets. Contributions are welcome, subject to review. Never add order placement, amendment, cancellation, credentials, proprietary datasets or public redistribution of licensed prices.

## Get oriented
- [README](README.md): current implemented features and local test instructions.
- [Extended QA](docs/EXTENDED_QA.md): verified fictional baseline and limitations.
- [Next-generation specification](docs/NEXT_GENERATION_SPEC.md): approved direction, not a claim of completion.
- [Commit history](https://github.com/deepmodel-design/Monstera/commits/main/), [Issues](https://github.com/deepmodel-design/Monstera/issues), and [Pull requests](https://github.com/deepmodel-design/Monstera/pulls): progress and proposed changes.

## Useful contributions
- Quantitative strategy cards and reproducible walk-forward tests, including unsuccessful ideas and bear cases.
- Data contracts, coverage audits, corporate actions, time-dependent universe and provenance, using synthetic fixtures or properly permitted test records.
- Statistical calibration, market-regime stress tests, transaction cost and liquidity modeling.
- Research GUI, accessibility, workflow drill-down, reporting, installer and safe upgrades.
- Test cases, documentation, risk isolation and resilience.

## How
1. Open an issue describing a proposal, bug or question; check existing issues first.
2. Fork the public repository and create a branch for your change. Keep your contribution focused.
3. Run Python 3.12 or 3.13: `python -m unittest discover -s tests -v`. Add tests that demonstrate the changed behavior. If you change the GUI, test the actual entry point. Report any platform or data limitations.
4. Open a pull request to the main repository, with a brief rationale, changed behavior, test outputs, and any remaining risks. Do not claim a profitable strategy from a fictional fixture or in-sample score.
5. Maintainers review the tests, licensing/data safety and architecture before merging. Public contributors do not need direct write access.

## Data, security, and licensing
Do not commit any broker tokens, passwords, account IDs, holdings, real trade history, or licensed raw data. Keep personal research reports out of public issue attachments. If a vulnerability may expose credentials or private records, report it privately to the repository owner, not in a public issue. Do not add external dependency telemetry, paid services or credential-requiring tests without review. Public visibility and GitHub contribution mechanics do not grant a general software reuse license; confirm license terms with the maintainer before reuse or redistribution. Submit only material you have rights to contribute.

Our goal is evidence-backed research, not guaranteed returns.
