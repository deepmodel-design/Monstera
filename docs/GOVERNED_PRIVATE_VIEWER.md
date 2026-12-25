# Private governed report viewer
This is a local fictional research viewer, not a live feed or hosted service.
Generate a sealed fixture:
`python -m monstera.governed_report --state-dir runtime/governed`.
Set an independent >=32-character local token in the process environment
(`MONSTERA_VIEW_TOKEN`; never commit it or share it through an URL).
In one terminal run `python -m monstera.cli governed-snapshot --state-dir runtime/governed`
(loopback port 8796). In another run `python -m monstera.cli governed-viewer`
(loopback port 8797) and open its private session URL. Existing research-viewer
mode is unchanged. Package build remains deterministic source-only;
`--mode governed --origin http://127.0.0.1:8796 --port 8797` selects the
same viewer inside the installed read-only zipapp. Snapshot worker stays outside
the viewer package, which receives only allow-listed report fields.

For a constrained example, create a new root with `--budget-variant profile-review-cap
--restart-variant restart-after-issue` and pass those same variants to the
snapshot command. The server verifies the exact three journal files on an
isolated temporary copy and checks source hashes before and after; the original
fixture databases are not opened or changed. New/corrupt/foreign/incomplete
state does not produce invented data. Source hash change invalidates the cache;
the next read must reverify. The browser view preserves the NOT_READY and
fictional banners, shows per-profile resource commitments and required role
work, explicit missing reviews/quality/risk/restart vetoes, zero native notices,
twelve blocked scopes, actual expenditure unknown. It exports no strategies,
weights, raw price data, case identities, private holdings or credentials.
Private cookie, bearer-token snapshot, loopback Host checks, read-only methods,
no-store and CSP remain; no external/public deployment. This does not validate
provider usage, real model accuracy, licensed data, Windows native install,
latency, readiness or trading.
