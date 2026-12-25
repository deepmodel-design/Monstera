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
