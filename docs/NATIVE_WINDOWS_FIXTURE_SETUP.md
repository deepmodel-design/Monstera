# Proposed unsigned native Lab viewer Setup.exe fixture acceptance

This is a local/offline noncommercial engineering rehearsal, not a
production release, executable to run on the owner's laptop, validated
research service or trading program. The Lab viewer remains private,
read-only, and NOT_READY. The separate Trader native installer, production
signing, migration and actual authorized backend/owner-device acceptance
remain separate work. The source distribution does not include any binary
artifact, model, user state or key.

A no-cost standard public repository GitHub Windows runner may use its
preinstalled Inno Setup 6.7.1 compiler ([image tool inventory](https://github.com/actions/runner-images/blob/main/images/windows/Windows2025-VS2026-Readme.md)).
[Inno Setup noncommercial use](https://jrsoftware.org/inno-setup/donate) is free.
This is explicitly noncommercial, fictional QA only; commercial/production
use needs a fresh license/provenance decision. No paid services, extra
installation or signing keys are used. The build downloads only the official
[CPython 3.14.11 Windows x64 embeddable distribution](https://www.python.org/downloads/release/python-31411/)
and verifies the pinned SHA-256
`52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964`.
The runtime contains its official license. Python 3.13.18 is a source-only
security release, so the last older 3.13 binary is not selected. This
does not establish 3.14 compatibility; the actual installed runtime must
prove the fixture package self-test and lifecycle.

The installer bundles a private application-local Python runtime and the
existing deterministic allowlisted Lab viewer. No Python setup, external
login, administrator elevation, automatic update, new service, network
download at runtime, actual market access or live execution. The wizard
uses a dedicated fixture-only per-user folder and rejects foreign roots,
linked paths or an active viewer lock. Before making installation writes,
the actual bundled runtime validates and launches the reviewed fixture
package in Inno's isolated temporary staging directory. A failed candidate
cannot replace an approved activation. The installed package activation
uses the existing verified digest/manifest/self-test and atomic release
pointer. Desktop/Start shortcuts open the governed viewer using its normal
private token prompt, not an embedded password. A local approved snapshot
endpoint is required; it is not deployed by Setup.

Native fixture CI builds separate A, B, and intentionally broken
acceptance packages. It verifies unsigned PE artifacts, refuses a foreign
directory and active lock, accepts A, refuses the broken candidate, updates
to B, rolls back A, launches the actual bundled runtime self-test, uninstalls
the shell/runtime/shortcuts and deactivates the previous package. Retain
verified release history under the separate program subdirectory and keep
fictional owner state outside installation; no arbitrary tree deletion.
All outputs and tests are in a short-lived authorized standard public
Windows VM. The workflow logs SHA-256 and size, not binaries, credentials,
actual data or external artifact storage. No native customer installation
is authorized. Exact successful observed build and native lifecycle result
are needed before describing the Setup.exe as built or tested. This
proposal is deliberately scoped to the Lab viewer, not the full real
Monstera application.

## Initial native build and further acceptance work

[Run 51795327146](https://github.com/deepmodel-design/Monstera/actions/runs/51795327146)
verified the official runtime checksum and built three real unsigned PE
Setup.exe files (A: 25,278,191 bytes SHA-256
`7da81ed838979097879220a78e77eaf80ccc888032da484d1ccdbaf9f596dd57`;
B and deliberately broken fixture compiled as well). The first lifecycle
test refused the foreign destination (exit 7), but the test's foreign
marker was then absent, so this is **not safe-install acceptance**.
Early fixed-directory refusal now runs at initialization before wizard
or normal setup processing, with the later actual destination check
unchanged. The next native run explicitly verifies foreign marker
creation and checksum before and after refusal, and includes bounded
installer diagnostics. No installer can be distributed or recommended
from the initial failing run.

## Second native run: actual installation lifecycle accepted

[Run 51795661778](https://github.com/deepmodel-design/Monstera/actions/runs/51795661778)
job 160126968837 passed the exact source head
`4405b75d75e0614406e1b4dce9c03b0ea6b4d3d6`, tree
`657fa4042cac364378b79c22fb12737875dd2c4f`. Real unsigned fixture
Setup.exe A was **25,278,267 bytes**, SHA-256
`914aed3eb54f4ef131a18fb4565e9b0a86764953fcadfa1fc8bf1be16d9af721`;
B was 25,280,901 bytes SHA-256
`9a9b01e4b6dc2585cca434f619632966fc7f6037a7a72b99c15760833039a132`.
The intentionally broken setup remained an acceptance test only.

The before/after foreign marker hash matched exactly and initialization
refused the foreign root. Actual clean A installed with exit 0, self-test
launched bundled Python 3.14.11 x64, desktop shortcut and per-user
uninstaller were present. The active-lock B attempt refused with exit 1,
broken revision refused in staging with exit 7 leaving A active, B
installed with exit 0, actual rollback reactivated A and the native
uninstaller removed runtime/tools/shortcut and deactivated the retained
approved history. Separate fictional owner state was unchanged.

A follow-up retains the small safe-root recognition marker with the
approved package history across uninstall, so a later clean reinstall
can be independently tested without manually deleting historical
releases. Verify actual registry removal and reinstallation, followed
by a second uninstall on the standard disposable Windows runner.
No artifacts uploaded, no signature, no owner-device install, no real
market data or activated backend.

## Third native run: actual clean reinstallation accepted

[Run 51795982665](https://github.com/deepmodel-design/Monstera/actions/runs/51795982665)
job 160128012610 passed on the exact source head
`58e1e07660f3fda2396213c9cfa6f143172b72c2`, tree
`0b523ddfa8a4a0b2155250993dec6d11d187ff9b`.
The official embeddable x64 runtime checksum was verified. Actual unsigned
PE artifacts were compiled and their hashes measured:

| Fixture | Bytes | SHA-256 |
|---|---:|---|
| A (initial install) | 25,278,276 | `3264982b2bafc4b0ec2752ca05fe2f3c239be5e8fc388293f3c0cc3cf462409c` |
| B (compatible upgrade) | 25,280,816 | `6ef0142f3a9aa53fda892e1dd0b8889234eaad20a13e8e84856a78b4ff3360d4` |
| Broken (negative QA only) | 25,276,962 | `8d437733717af04e80024cb82d813e9ef71a6f2c554ce96a6673d655bf97bbcc` |

Foreign marker hash equal before/after the refused setup; clean A install
exit 0; actual bundled self-test passed; active B refused; broken preflight
refused; compatible B update passed; exact A rollback passed; actual native
uninstall removed runtime, executable tools, shortcut and per-user
registration, deactivating but retaining approved fixture package history.
A clean reinstallation without deleting the retained directory and a second
uninstall passed, preserving separate fictional owner-state bytes. No user
laptop, external backend, order/market data, actual keys or costs were used.
This closes the narrow unsigned **Lab viewer fixture installer** lifecycle
gate on a standard Windows VM. The native Trader installer, signing,
authorization/distribution, owner-device acceptance and all production
gates remain separate. The artifact was not uploaded; do not provide a
download link or claim binary delivery from a checksum alone.

### Subsequent independent Trader coexistence

The separate [Trader native fixture review](NATIVE_WINDOWS_TRADER_FIXTURE.md)
records actual Windows independent Lab/Trader installation coexistence
and successful Trader lifecycle. The earlier Lab evidence above remains
dated and unchanged. Physical user device, signing/distribution and all
actual production gates still require acceptance.
