# Governed fixture recovery (proposed)
The governed read-only report has three sealed journals. This recovery stream is separate from the existing fictional catalog, profile, and reconciliation backup. It does not cover real trading records, market feeds, credentials, model keys, or a complete deployed service.

Use the same four variant flags that were used to create the state. The defaults are complete, agree, complete, restart-before-issue. Example, from an environment with the existing optional cryptography dependency:

```text
python -m monstera.governed_report --state-dir fixture_state
python -m monstera.governed_backup create --state-dir fixture_state --destination recovery --fixture-id FIXTURE_GOVERNED
python -m monstera.governed_backup daily --state-dir fixture_state --destination recovery --fixture-id FIXTURE_GOVERNED
python -m monstera.governed_backup preview --backup recovery/monstera-governed-latest.mgb --fixture-id FIXTURE_GOVERNED
python -m monstera.governed_backup restore --backup recovery/monstera-governed-latest.mgb --destination restored_state --fixture-id FIXTURE_GOVERNED
python -m monstera.governed_report --state-dir restored_state --phase status
```

Choose and enter the recovery secret privately in an interactive terminal; at least 16 bytes are required. No secret is supplied on the command-line, stored, logged, uploaded or generated for an actual account. Without it recovery is not possible. Encryption uses the existing scrypt-derived AES-GCM key and a distinct authenticated format.

Only canonical journal event rows, exact variant/fixture identity, event-chain manifests and the actual report digest enter the encrypted archive. Source bytes are checked before/after capture, status replay happens on isolated copies, schema and chain validation are mandatory, and reconstruction verifies the full same governed report and safe viewer projection. No actual data or notices; every profile remains NOT_READY. Restoration requires a clean nonexistent destination, retains exact historical journal timestamps and hashes, and makes the same read-only viewer available after the normal private launch. It does not activate anything.

One local rolling file per dedicated destination/fixture, with a process-exclusive OS lock. The daily command is one explicit check using the India-time day boundary; on the same day it returns the existing verified archive without replacement. A new day replaces only after an independent successful restore check, authenticated write, and source hash recheck. The old sealed event history must exactly match; a new fixture run needs a separate destination. A failed write/decryption or a mismatched/foreign archive is not silently overwritten. Process death releases the OS lock; an interrupted encrypted temporary file or empty reserved restore directory may require operator cleanup. No automatic scheduler, Drive upload or active user data backup is included. Use local filesystem permissions and backup secret protection. No native Windows acceptance claimed. Existing backup stream stays unchanged.
