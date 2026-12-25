# Encrypted rolling fictional backup and clean restore (proposal)

This is an offline fixture rehearsal. It does not connect to Google Drive,
Zerodha, external services, personal user records or actual trading. There
is no automatically scheduled backup or real owner credential handling.

```text
python -m monstera.cli fixture-backup-demo --state-dir <private-demo-parent>
```

The demo creates disposable synthetic catalog/profile/reconciliation journals,
uses an ephemeral random recovery secret, encrypts, previews, restores and
compares the three actual read-only status projections. It deletes its
temporary fixture artifacts after completion; it does not report the secret.

For a deliberately constructed fictional source with all three journals
present, the separate interactive commands are:

```text
python -m monstera.cli fixture-backup-create --state-dir <fixture-root> --destination <separate-local-folder> --fixture-id FIXTURE_EXAMPLE
python -m monstera.cli fixture-backup-preview --backup <folder>/monstera-fixture-latest.mfb --fixture-id FIXTURE_EXAMPLE
python -m monstera.cli fixture-backup-restore --backup <folder>/monstera-fixture-latest.mfb --destination <new-nonexistent-local-folder> --fixture-id FIXTURE_EXAMPLE
```

The first prompts twice for a recovery secret in a private interactive
terminal without echo. No secrets accepted via command-line arguments,
environment variables or piped input. Use a high-entropy independent
recovery secret retained privately by the owner; the 16-byte lower bound
alone does not guarantee entropy. Losing the secret means the encrypted
file cannot be recovered. The fixture identity is not a person/account ID.
Restore requires both the correct secret and exact fictional identity.

## Contents and exclusion

Only the three known synthetic journal event streams under these exact
relative paths are included:

- `profiles/fictional-trader-profile.sqlite3`
- `catalog/fixture-strategy-catalog.sqlite3`
- `fixture-reconciliation.sqlite3` (including scale and allocation history)

This captures their full immutable logical history, not raw SQLite pages,
deleted pages, other tables, WAL files, arbitrary paths, attachments or
directories. It does not capture real accounts, holdings, raw market data,
API credentials or OAuth tokens. Read-only schema, integrity, hash-chain,
bounded schema and semantic replay validations fail closed on unsupported
records; the reconciliation nested reports reject unknown keys and
unsupported string values. This is a known-fixture allowlist, **not** a
generic secret detector: never encode sensitive values into fixture fields.
No future preference or feedback types that have not been implemented are
invented. Profile references from reconciliation must exist in the
preserved profile history. App and backup contract versions are explicit;
unsupported versions are refused until a reviewed migration exists.

## Encryption and rolling replacement

The existing optional **cryptography** library is required; no insecure
fallback. Verified in development with version 50.0.0. Uses AES-256-GCM,
fresh random 16-byte salt and 12-byte nonce, Scrypt (N=2^17, r=8, p=1) and
an authenticated magic/version/salt/nonce header. KDF parameters are fixed
by the format version, preventing attacker-selected unbounded work.
References: [cryptography authenticated encryption](https://cryptography.io/en/stable/hazmat/primitives/aead/)
and [OWASP password KDF guidance](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html).
The complete manifest, fixture identity and journal records are encrypted.
No keys are stored with the archive. Size and per-journal event bounds
are explicit (64 MiB plaintext, 100,000 events per journal; over-limit
fails without truncation or silently pruning history).

Capture checks the three verified journal heads after snapshot collection;
an intervening append rejects the backup and requires a fresh attempt.
Each journal is read under a separate read-only SQLite transaction. The
monotonic histories and post-capture checks give a common consistent
snapshot interval for cooperating append-only fixture writers. They are
not a multi-account or distributed transactional guarantee.

The single latest logical archive is `monstera-fixture-latest.mfb`. A
replacement must preserve the previous archive's entire exact journal
prefix. Bad key, wrong identity, corruption, rollback, divergence,
concurrent writer or bad input prevents overwriting. Before publishing,
decrypt and semantically replay, create a separate private temporary test
restore outside the destination folder and verify all three journals,
then write/fsync and reopen/decrypt the candidate encrypted file. Atomic
replacement on the same filesystem follows; no previous file is touched
before that commit. A cooperating-process exclusive lock prevents competing
backup writers. A crash can leave a lock or temporary artifact; do not
automatically remove a potentially live lock. No plaintext test restore
is staged in the encrypted destination folder.

Preview is read-only. Restore stages all verified journals in a private
sibling directory, preserves original event timestamp/hash sequences and
writes a verified completion marker, then publishes into a previously
nonexistent directory. POSIX reserves an empty target and atomically
replaces only that reservation; Windows rename path refuses overwrite.
An interrupted publication may leave an empty reserved directory without
a verified marker; no existing user state is changed or automatically
activated. No automatic application start or risk authorization.

## Limits and remaining acceptance

Only fictional Linux fixture data and current installed cryptography
dependency have been tested; Windows/NTFS/ACL and power-loss behavior,
packaged dependency distribution, migration, actual 5-year scale,
automatic daily scheduling/catch-up, secure owner-controlled recovery and
a separately authorized encrypted Google Drive destination remain
unverified. Local access permissions and OS memory/disk handling matter;
Python/temp deletion is not guaranteed secure erasure. The event history
is tamper-evident, not a signed data-provenance or owner-authentication
boundary. No real data or backup transfer is approved. No financial
performance or real trading readiness is implied.

## Daily local fixture catch-up (proposal)

The explicit daily command uses the same authenticated writer and lock:

```text
python -m monstera.cli fixture-backup-daily --state-dir <fixture-root> --destination <separate-local-folder> --fixture-id FIXTURE_EXAMPLE
```

The encrypted archive's authenticated creation timestamp (India time day
boundary, UTC+05:30) and full verified journal history are the only source
of completion. On the first run or after days offline, it writes exactly
one current snapshot, not one file per missed date. A verified same-day
archive with identical history is left byte-for-byte untouched. If history
has advanced during the day, report that the snapshot is stale against
the captured head; use the explicit `--refresh-changed` flag to replace it.
Corrupt archives, wrong fixture identity/secret, rewritten history,
clock rollback before the archive and held writer locks fail closed.
The same single encrypted archive preserves all earlier history.

An optional explicit foreground `--watch` session checks on startup and
at the next local calendar day while running, retrying failed attempts
every 60 seconds. Identical failures are reported once per day per
session; no false success marker exists. Exit using Ctrl-C. The process
holds the interactive fixture secret in memory only. Watch does not
automatically refresh intra-day changes; the explicit one-shot refresh
is separate. It does not install a scheduled OS task, launch on login,
upload to Drive, acquire actual owner secrets, or require connectivity.
Viewer health reports the verified archive time, matching current heads
and IST freshness; a changed archive requires a new explicit verification.
These are fixture-only building blocks, not an unattended production
backup or Windows recovery validation.
