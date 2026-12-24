# Proposed offline viewer packaging and safe release switching

**Status: source-only portable preview. Not a Windows Setup.exe, signed release,
deployed cloud service, or Windows acceptance.** Uses existing Python 3.12/3.13
and the standard library; the Windows convenience scripts use the installed
3.13 interpreter. No administrator access, subscription or network install.

## Maintainer: create a deterministic candidate

Use the exact reviewed source checkout. Review the installer source separately;
it is not downloaded or executed by the viewer. From the repository root:

```
python packaging/viewer_package.py build --source . --output MonsteraViewer.pyz
```

The output is a deterministic, uncompressed Python zipapp; its printed SHA-256
must be recorded and approved through an independently trusted maintainer
channel. A matching hash checks integrity against that approval, not identity
or publisher signing. The package has a strict source allowlist and an internal
per-file manifest. The build excludes raw data, credentials, private state,
config files, runtime journals, test evidence and the general CLI entrypoint.
Some internal legacy modules remain transitive imports; only the private
fictional read-only research viewer is exposed. Do not distribute a release
as production or obtain real data until the separate permissions gates pass.

## Windows preview installation (source, not executable installer)

Keep these four reviewed .cmd wrappers and viewer_package.py together in the
trusted source directory. Python must already be installed. For example:

```
packaging\Setup.cmd C:\Downloads\MonsteraViewer.pyz APPROVED_SHA256
packaging\Viewer.cmd
```

Use the full independently approved 64-character hexadecimal digest, not the
hash provided by an unknown download. The installer does not use auto-update,
download software, register a service, change PATH, or create system-wide
settings. It installs an inactive candidate in a dedicated local program
directory, validates the exact approved package and its members, and runs a
bounded isolated synthetic viewer self-test before switching the activation
pointer atomically. Existing private state must reside outside that directory.
A failed candidate remains inert; previous activation remains unchanged. No
copy or migration of a user's private data is performed.

The viewer asks for the private loopback viewer token without echo unless it
already exists in the process environment. It does not persist it. The default
origin is http://127.0.0.1:8786; a separately running allowed snapshot endpoint
or approved secure tunnel is still required. In the cloud-free offline demo,
run forecast-research and research-snapshot as documented in FORECAST_BOUNDARY.
The viewer cannot create a public listener, expose private records, run a live
market job, or place an order.

## Upgrade, rollback, deactivate

Close the viewer and its terminal before any update. Repeat Setup.cmd with a
newly reviewed independently approved package and digest. No automatic update;
the old verified package and activation pointer are kept. Rollback.cmd switches
to the previous release only after its approved hash, manifest and local
self-test pass. Deactivate.cmd switches off launch without deleting packages or
private data; an explicit rollback can reactivate the last known approved
release. This is deliberately not a destructive uninstall. Remove the dedicated
program folder only after separately confirming what it contains and preserving
private data elsewhere. The updater never prunes data or release history.

The activation lock prevents concurrent launch/switch. If a crash leaves the
lock directory behind, verify all viewer/installer processes are closed before
manually removing only the empty activation.lock directory. A corrupted or
malformed activation record blocks launching instead of guessing a release.
The trusted local owner and OS permissions protect the activation record and
approved hash; this does not defend against malware already controlling that
account. Do not run an unreviewed package even with its own matching hash.

## Verification gates

Linux: reproducibility, independent package approval, strict manifest/members,
isolated self-test before activation, atomic pointer switch, rollback, corruption
and concurrent lock rejection, deactivation retaining data, and actual installed
zipapp authenticated HTTP access to a synthetic snapshot.

Still required: actual Windows clean install/launch, upgrade, rollback,
uninstallation, interruption handling, no-admin behaviour, high-DPI desktop and
browser QA; native Setup.exe production build, publisher signing and verification;
secure actual cloud deployment and authorized data access. No paid build or
signing service is enabled. No external network is used by the installer.
