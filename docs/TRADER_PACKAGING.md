# Independent private Trader portable preview (proposal)

Not a signed Windows Setup.exe. No network, paid build, actual broker data,
orders, credential handling, runtime data migration, or auto-update. Python
3.12/3.13 must already exist. A separate reviewed source installer reuses
the Lab installer integrity primitives without changing the Lab zipapp.

Build deterministically from the reviewed checkout:

```text
python packaging/trader_package.py build --source . --output MonsteraTrader.pyz
```

The printed digest needs independent maintainer approval. The exact
uncompressed archive contains only the explicitly allowlisted source
dependency closure and its distinct Trader product manifest (including
transitive legacy internal modules required by fixture semantic replay).
The only routed entrypoint is a private read-only Viewer; the general CLI,
real feeds, runtime data, tests and secrets are not included as entrypoints
or files. Source hash is integrity, not publisher signing or sandboxing.

Windows preview source wrappers, keeping all reviewed packaging scripts
and both installer Python files together:

```text
packaging\TraderSetup.cmd C:\Downloads\MonsteraTrader.pyz APPROVED_SHA256
packaging\TraderViewer.cmd C:\Private\MonsteraFictionalState
packaging\TraderRollback.cmd
packaging\TraderDeactivate.cmd
```

The folder must be a private synthetic fixture workspace, separately created
with the source CLI as described in PRIVATE_TRADER_VIEWER.md. Explicitly
select it; the viewer never initializes data. The program-only folder
%LOCALAPPDATA%\MonsteraTraderViewer is distinct from MonsteraLabViewer.
The two products reject one another's package even with a matching digest,
and refuse a root with the other product's install registry. Verified source
installer probes the exact approved candidate over authenticated localhost
HTTP, showing only the empty approved-only default and labelled missing
fixture state, before switching the active version atomically. Close the
viewer before switching. Previous approved versions remain available for
rollback; deactivate is non-destructive, not full OS uninstall. Do not
remove a lock unless all processes have been confirmed stopped.

Direct isolated launcher: `python -I -S MonsteraTrader.pyz --state-dir
<separate-fixture-root> --port 8790`. The local session is not shared;
all ten fixture tabs are read-only. The optional backup verification flags
require both local archive and fixture identity and a no-echo private
terminal. The isolated -S installed launcher intentionally excludes Python
site packages; cryptography unavailable means backup verification refuses
before asking for a secret. For this preview use previous **source**
CLI backup verification with an independently trusted installed dependency;
no weaker crypto fallback, installer download, or secret persistence.
Daily backup watcher and restore are not viewer entrypoints.

Linux verification covers byte reproduction, strict package/member/product
manifest, cross-product exclusion, independent digest approval, actual
bounded HTTP probe, startup of installed zipapp and all ten fixture tabs,
no journal changes, upgrade/rollback, corruption/lock rejection and
deactivation. The Windows wrappers are unexecuted source (no Windows
runtime available); actual native Setup.exe, signing, Windows no-admin
installation/uninstallation, backup dependency distribution, GUI/DPI,
security and actual deployment acceptance remain gated. No financial
readiness is implied.
