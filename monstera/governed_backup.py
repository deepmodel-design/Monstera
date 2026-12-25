"""Encrypted rolling recovery of exactly one sealed governed fictional state.

The archive carries canonical journal events, not SQLite pages, keys, raw
licensed feeds, private actual ledgers, or newly generated substitutes.
No automatic uploads, scheduling infrastructure, or operational activation.
"""
from pathlib import Path
from datetime import datetime, timezone
import argparse, getpass, hashlib, os, secrets, shutil, sys, tempfile, warnings
from .terminal import private_console
from . import __version__, governed_report as governed, governed_snapshot as snap
from . import fixture_backup as fb
from .contracts import canonical
from .journal import Journal
from .runner import lease

MODE = "FICTIONAL_GOVERNED_RECOVERY"
MAGIC = b"MONSTERA-GOVERNED-RECOVERY\x01"
NAME = "monstera-governed-latest.mgb"
SCHEMA = 1
VKEYS = ("budget_variant", "review_variant", "upstream_variant", "restart_variant")
CHOICES = (governed.budget.VARIANTS, governed.bound.REVIEW_VARIANTS,
           governed.bound.UPSTREAM_VARIANTS, governed.restart.VARIANTS)
DEFAULTS = ("complete", "agree", "complete", "restart-before-issue")


def variant_config(variants):
    fb.exact(variants, VKEYS)
    for k, choices in zip(VKEYS, CHOICES):
        if type(variants[k]) is not str or variants[k] not in choices:
            raise ValueError("unknown governed fixture variant")
    return {k:variants[k] for k in VKEYS}


def checked_path(path, *, file=False):
    path = fb.no_symlink(path)
    for p in (path, *path.parents):
        if getattr(os, "isjunction", lambda _:False)(p):
            raise ValueError("junction path not permitted")
    if file and path.exists() and (not path.is_file() or path.stat().st_nlink != 1):
        raise ValueError("nonregular or multiply-linked archive/journal")
    return path


def inventory(root):
    root = checked_path(root)
    result = snap.inventory(root)
    if result is None:
        raise ValueError("no sealed governed fixture to back up")
    for rel in snap.FILES:
        checked_path(root/rel, file=True)
        checked_path((root/rel).with_suffix(".lock"), file=True)
    return result


def create_tree(bundle, root):
    # Only a newly allocated private staging root is permitted here.
    if any(root.iterdir()):
        raise ValueError("recovery stage must be empty")
    for rel in snap.FILES:
        path = root/rel
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        events = bundle["journals"][rel]["events"]
        fb.validate_entries(events, "governed")
        j = Journal(path)
        try:
            j.db.executemany("INSERT INTO journal VALUES(?,?,?,?,?,?)", events)
            j.db.commit()
            if not j.verify():
                raise ValueError("journal reconstruction integrity")
        finally:
            j.close()
        path.chmod(0o600)
        path.with_suffix(".lock").write_bytes(b"0")
        path.with_suffix(".lock").chmod(0o600)
    before = inventory(root)
    result = governed.run(root, "status", **bundle["variants"])
    projection = snap.project(result)
    if projection["report_digest"] != bundle["report_digest"]:
        raise ValueError("restored report identity mismatch")
    if inventory(root) != before:
        raise ValueError("status replay changed restored source")
    for rel in snap.FILES:
        if fb.capture_entries(root/rel) != bundle["journals"][rel]["events"]:
            raise ValueError("restored journal history mismatch")
    return projection


def check_bundle(bundle, fixture_id, variants):
    fb.ident(fixture_id)
    variants = variant_config(variants)
    fb.exact(bundle, ("schema", "app_version", "mode", "actual_data", "fixture_id",
                      "created_at", "variants", "report_digest", "journals"))
    if (type(bundle["schema"]) is not int or bundle["schema"] != SCHEMA
        or bundle["app_version"] != __version__ or bundle["mode"] != MODE
        or bundle["actual_data"] is not False or bundle["fixture_id"] != fixture_id
        or variant_config(bundle["variants"]) != variants
        or not isinstance(bundle["report_digest"], str)
        or not fb.HEX.fullmatch(bundle["report_digest"])):
        raise ValueError("foreign scope or unsupported archive")
    fb.utc_stamp(bundle["created_at"])
    fb.exact(bundle["journals"], snap.FILES)
    for manifest in bundle["journals"].values():
        fb.exact(manifest, ("event_count", "head", "events_sha256", "events"))
        if canonical(fb.entry_manifest(manifest["events"])) != canonical(manifest):
            raise ValueError("journal manifest mismatch")
        fb.validate_entries(manifest["events"], "governed")


def verify_bundle(bundle, fixture_id, variants):
    check_bundle(bundle, fixture_id, variants)
    with tempfile.TemporaryDirectory(prefix="monstera-governed-verify-") as tmp:
        return create_tree(bundle, Path(tmp))


def capture(root, fixture_id, variants):
    fb.ident(fixture_id)
    root = checked_path(root)
    variants = variant_config(variants)
    source = inventory(root)
    with tempfile.TemporaryDirectory(prefix="monstera-governed-capture-") as tmp:
        stage = Path(tmp)
        for rel in snap.FILES:
            dst = stage/rel
            dst.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            shutil.copyfile(root/rel, dst)
            if hashlib.sha256(dst.read_bytes()).hexdigest() != source[rel]:
                raise ValueError("source changed while capturing")
            dst.with_suffix(".lock").write_bytes(b"0")
        if inventory(root) != source:
            raise ValueError("source changed while capturing")
        entries = {rel:fb.capture_entries(stage/rel) for rel in snap.FILES}
        for ev in entries.values():fb.validate_entries(ev, "governed")
        # Same deterministic complete native status and projection as viewer;
        # no newly invented missing roles or upstream evidence.
        result = governed.run(stage, "status", **variants)
        projection = snap.project(result)
        for rel in snap.FILES:
            if fb.capture_entries(stage/rel) != entries[rel]:
                raise ValueError("source status replay mutated journal")
    if inventory(root) != source:
        raise ValueError("source changed after verification")
    bundle = {"schema":SCHEMA, "app_version":__version__, "mode":MODE,
              "actual_data":False, "fixture_id":fixture_id,
              "created_at":datetime.now(timezone.utc).isoformat(), "variants":variants,
              "report_digest":projection["report_digest"],
              "journals":{k:fb.entry_manifest(v) for k,v in entries.items()}}
    check_bundle(bundle, fixture_id, variants)
    return bundle, source


def encrypt(bundle, secret):
    plain = canonical(bundle).encode()
    if len(plain) > fb.MAX_BYTES:
        raise ValueError("archive payload exceeds limit")
    salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
    prefix = MAGIC + salt + nonce
    return prefix + fb.derive(secret, salt).encrypt(nonce, plain, prefix)


def decode(blob, secret, fixture_id, variants):
    overhead = len(MAGIC)+44
    if type(blob) is not bytes or not overhead < len(blob) <= fb.MAX_BYTES+overhead or not blob.startswith(MAGIC):
        raise ValueError("unsupported or damaged governed archive")
    at = len(MAGIC)
    salt, nonce, prefix = blob[at:at+16], blob[at+16:at+28], blob[:at+28]
    _, _, InvalidTag = fb.crypto()
    try:
        plain = fb.derive(secret, salt).decrypt(nonce, blob[at+28:], prefix)
    except InvalidTag:
        raise ValueError("wrong recovery secret or damaged governed archive") from None
    try:
        bundle = fb.strict_json(plain)
    except (UnicodeError, ValueError, RecursionError):
        raise ValueError("invalid governed archive payload") from None
    if canonical(bundle).encode() != plain:
        raise ValueError("noncanonical governed archive")
    check_bundle(bundle, fixture_id, variants)
    return bundle


def read_blob(path):
    path = checked_path(path, file=True)
    if not path.is_file() or path.stat().st_size > fb.MAX_BYTES+len(MAGIC)+44:
        raise ValueError("missing or oversized governed archive")
    return path.read_bytes()


def summary(bundle, projection, decision, blob):
    return {"mode":MODE, "actual_data":False, "fixture_id":bundle["fixture_id"],
            "variants":bundle["variants"], "verified":True, "decision":decision,
            "created_at":bundle["created_at"], "ciphertext_sha256":hashlib.sha256(blob).hexdigest(),
            "journal_counts":{k:v["event_count"] for k,v in bundle["journals"].items()},
            "projection":projection, "external_upload":False, "actual_trading_enabled":False}


def backup(root, destination, secret, fixture_id, variants, *, daily=False):
    if type(daily) is not bool:raise ValueError("invalid daily flag")
    root, dest = checked_path(root), checked_path(destination)
    fb.ensure_disjoint(root, dest)
    fb.crypto()
    if type(secret) is not bytes or not 16 <= len(secret) <= 1024:
        raise ValueError("invalid recovery secret")
    # Reject an incomplete or foreign source before creating destination.
    bundle, source = capture(root, fixture_id, variants)
    dest.mkdir(parents=True, exist_ok=True, mode=0o700)
    target = checked_path(dest/NAME, file=True)
    lock_path = checked_path(dest/".monstera-governed-backup.lock", file=True)
    with lease(lock_path):
        if inventory(root) != source:
            raise ValueError("source changed before archive publication")
        decision = "first_daily_backup" if daily else "manual"
        if target.exists():
            old_blob = read_blob(target)
            old = decode(old_blob, secret, fixture_id, variants)
            old_projection = verify_bundle(old, fixture_id, variants)
            # A sealed governed report is immutable. Never replace historical
            # evidence with a different run, even if its derived output agrees.
            for rel in snap.FILES:
                if old["journals"][rel] != bundle["journals"][rel]:
                    raise ValueError("rolling archive would rewrite sealed history")
            age = fb.freshness(old["created_at"], bundle["created_at"], True)
            if age == "clock_before_archive":
                raise ValueError("clock precedes verified archive")
            if daily and age == "today_current":
                return summary(old, old_projection, "already_current", old_blob)
            if daily:decision = "daily_catch_up"
        blob = encrypt(bundle, secret)
        fd, name = tempfile.mkstemp(prefix=".governed-encrypted-", dir=dest)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(blob);f.flush();os.fsync(f.fileno())
            disk = read_blob(Path(name))
            checked = decode(disk, secret, fixture_id, variants)
            if canonical(checked) != canonical(bundle):
                raise ValueError("written archive mismatch")
            projection = verify_bundle(checked, fixture_id, variants)
            if inventory(root) != source:
                raise ValueError("source changed during independent restore check")
            # Under the writer lease, only replace after verified decrypt and
            # independent complete reconstruction. Prior archive stays on error.
            os.replace(name, target)
            fb.fsync_dir(dest)
        finally:
            if os.path.exists(name):os.unlink(name)
        return summary(bundle, projection, decision, blob)


def preview(path, secret, fixture_id, variants):
    blob = read_blob(path)
    bundle = decode(blob, secret, fixture_id, variants)
    return summary(bundle, verify_bundle(bundle, fixture_id, variants), "preview", blob)


def restore(path, destination, secret, fixture_id, variants):
    path, dest = checked_path(path, file=True), checked_path(destination)
    fb.ensure_disjoint(path, dest)
    if dest.exists() or not dest.parent.is_dir():
        raise ValueError("restore requires a new destination under existing parent")
    blob = read_blob(path)
    bundle = decode(blob, secret, fixture_id, variants)
    lock_path = checked_path(dest.parent/("."+dest.name+".governed-restore.lock"), file=True)
    with lease(lock_path):
        if dest.exists() or dest.is_symlink():
            raise ValueError("restore destination already exists")
        with tempfile.TemporaryDirectory(prefix=".governed-restore-stage-", dir=dest.parent) as tmp:
            stage = Path(tmp)
            projection = create_tree(bundle, stage)
            for rel in snap.FILES:
                for p in (stage/rel, (stage/rel).with_suffix(".lock")):
                    with p.open("rb") as f:os.fsync(f.fileno())
            for directory in (stage/"budget/upstream", stage/"budget", stage):
                fb.fsync_dir(directory)
            if dest.exists() or dest.is_symlink():
                raise ValueError("restore destination already exists")
            if os.name == "posix":
                # Exclusive reservation: never replace an existing live root.
                dest.mkdir(mode=0o700)
                try:os.replace(stage, dest)
                except Exception:
                    if dest.is_dir() and not any(dest.iterdir()):dest.rmdir()
                    raise
            else:
                os.rename(stage, dest)
            fb.fsync_dir(dest.parent)
    return summary(bundle, projection, "restored_new_root", blob)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action", choices=("create","daily","preview","restore"))
    ap.add_argument("--state-dir")
    ap.add_argument("--destination")
    ap.add_argument("--backup")
    ap.add_argument("--fixture-id", required=True)
    for key, choices, default in zip(VKEYS, CHOICES, DEFAULTS):
        ap.add_argument("--"+key.replace("_","-"), choices=choices, default=default)
    a = ap.parse_args()
    variants = {key:getattr(a,key) for key in VKEYS}
    required = {"create":(True,True,False),"daily":(True,True,False),
                "preview":(False,False,True),"restore":(False,True,True)}
    if tuple(bool(x) for x in (a.state_dir,a.destination,a.backup)) != required[a.action]:
        ap.error("wrong source/destination arguments for action")
    if not private_console():
        ap.error("interactive private recovery secret required; no piped password")
    def prompt(label):
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            return getpass.getpass(label).encode()
    secret = prompt("Fictional governed recovery secret (at least 16 bytes): ")
    if a.action in ("create","daily"):
        if secret != prompt("Confirm recovery secret: "):
            ap.error("recovery secrets differ")
        result = backup(a.state_dir,a.destination,secret,a.fixture_id,variants,daily=a.action=="daily")
    elif a.action == "preview":result=preview(a.backup,secret,a.fixture_id,variants)
    else:result=restore(a.backup,a.destination,secret,a.fixture_id,variants)
    print(canonical(result))

if __name__ == "__main__":
    main()
