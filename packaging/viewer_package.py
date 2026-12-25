"""Deterministic, source-only zipapp and explicit local release switcher.

No network, elevated privileges, runtime data migration, or automatic updates.
Trust the separately reviewed installer script and independently approved hash;
a digest is integrity, not a publisher signature. Keep private state elsewhere.
"""
import argparse
from contextlib import contextmanager
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import zipfile

# Static source allowlist; no recursive walk, local config, cache, data, tests,
# credential files, CLI entry point, external downloads or generated journals.
MODULES = (
    "__init__", "access", "agents", "agents_demo", "alerts", "candle_quality",
    "contracts", "dashboard", "decision", "delivery", "evidence", "evidence_demo",
    "feed", "forecast", "forecast_research", "forecast_worker", "fundamentals", "governed_view",
    "ingest", "journal", "ledger", "models", "private_worker", "profiles",
    "provider", "replay", "reporting", "research_viewer", "runner", "scenario",
    "state", "strategy_lab", "terminal","universe", "universe_demo", "validation",
    "validation_demo",
)
FILES = tuple(sorted(("__main__.py", *(f"monstera/{m}.py" for m in MODULES))))
MANIFEST = "release-manifest.json"
PRODUCT = "Monstera fictional read-only viewer"
MAX_PACKAGE = 8 * 1024 * 1024
DIGEST = re.compile(r"[0-9a-f]{64}")
EMPTY = {"schema": 1, "active": None, "previous": None}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encoded(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n").encode()


def plain(path, directory=False):
    # Junctions/reparse-point symlinks are not permitted within managed state.
    path = Path(path)
    if path.is_symlink() or getattr(os.path, "isjunction", lambda x: False)(path):
        raise ValueError("linked installation or source path refused")
    if path.exists() and not (path.is_dir() if directory else path.is_file()):
        raise ValueError("unexpected path type")
    return path


def file_bytes(path, limit=MAX_PACKAGE):
    p = plain(path)
    if not p.is_file() or p.stat().st_size > limit:
        raise ValueError("missing or oversized file")
    with p.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("oversized file")
    return data


def build(source, *, files=FILES, entry="packaging/viewer_entry.py", product=PRODUCT):
    source = plain(source, True)
    plain(source / "packaging", True)
    plain(source / "monstera", True)
    contents = {name: file_bytes(source / (entry if name == "__main__.py" else name))
                for name in files}
    # Identifier is calculated from the exact approved code and entrypoint.
    manifest = {"schema": 1, "product": product,
                "files": {name: sha(data) for name, data in contents.items()}}
    contents[MANIFEST] = encoded(manifest)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as archive:
        for name, data in sorted(contents.items()):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            archive.writestr(info, data)
    result = buffer.getvalue()
    validate(result, sha(result), files=files, product=product)
    return result


def correct_digest(value):
    return isinstance(value, str) and DIGEST.fullmatch(value) is not None


def validate(data, approved, *, files=FILES, product=PRODUCT):
    if not correct_digest(approved) or len(data) > MAX_PACKAGE or sha(data) != approved:
        raise ValueError("package differs from explicitly approved SHA-256")
    # Never extract the archive. Exact names and sizes also exclude traversal,
    # duplicate/case-colliding names, links, nested archives and compression bombs.
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        infos = archive.infolist()
        expected = set(files) | {MANIFEST}
        if len(infos) != len(expected) or {i.filename for i in infos} != expected:
            raise ValueError("unapproved or missing package file")
        for info in infos:
            if (info.compress_type != zipfile.ZIP_STORED or info.flag_bits & 1
                or info.file_size != info.compress_size or info.file_size > MAX_PACKAGE
                or stat.S_IFMT(info.external_attr >> 16) != stat.S_IFREG):
                raise ValueError("invalid package member")
        if sum(i.file_size for i in infos) > MAX_PACKAGE:
            raise ValueError("oversized package contents")
        manifest = json.loads(archive.read(MANIFEST))
        actual = {"schema": 1, "product": product,
                  "files": {name: sha(archive.read(name)) for name in files}}
        if manifest != actual:
            raise ValueError("manifest does not match package contents")
    return approved


def atomic(path, data):
    path = plain(path)
    handle, temp = tempfile.mkstemp(prefix=".staging-", dir=path.parent)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


class Installation:
    """A dedicated program-only directory; state/credentials are never copied."""
    version_dir = "versions"
    pointer_name = "activation.json"
    lock_name = "activation.lock"
    other_product_paths = ("trader-versions", "trader-activation.json", "trader-activation.lock")
    self_test_output = b"Monstera fictional viewer self-test OK"
    validate_package = staticmethod(validate)

    def __init__(self, root):
        self.root = Path(root).absolute()
        if ".." in self.root.parts:raise ValueError("parent traversal in installation root")
        # Existing user-selected parent may not be a link/junction either.
        for item in (*reversed(self.root.parents), self.root):
            plain(item, True)
        self.versions = self.root / self.version_dir
        self.pointer = self.root / self.pointer_name

    def _layout(self, create=False):
        plain(self.root, True)
        for rel in self.other_product_paths:
            p=self.root/rel
            if p.exists() or p.is_symlink():raise ValueError("installation root belongs to a different product")
        plain(self.versions, True)
        plain(self.pointer)
        if create:
            self.root.mkdir(parents=True, exist_ok=True)
            self.versions.mkdir(exist_ok=True)

    def status(self):
        self._layout()
        if not self.pointer.exists():
            return dict(EMPTY)
        data = json.loads(file_bytes(self.pointer, 4096))
        if (not isinstance(data, dict) or set(data) != set(EMPTY)
            or type(data["schema"]) is not int or data["schema"] != 1
            or any(x is not None and not correct_digest(x) for x in (data["active"], data["previous"]))
            or (data["active"] is not None and data["active"] == data["previous"])):
            raise ValueError("invalid activation state")
        return data

    @contextmanager
    def _lock(self):
        self._layout(create=True)
        lock = self.root / self.lock_name
        # Exclusive directory creation is portable and fails closed after a crash.
        # Do not steal or automatically clear another process's lock.
        lock.mkdir()
        try:
            yield
        finally:
            lock.rmdir()

    def artifact(self, approved):
        if not correct_digest(approved):
            raise ValueError("invalid release digest")
        self._layout()
        path = self.versions / (approved + ".pyz")
        self.validate_package(file_bytes(path), approved)
        return path

    def _probe(self, path):
        # The owner-approved code may now run, but the pointer still refers to
        # the old release until this isolated, bounded import/listener test passes.
        env = {k: v for k, v in os.environ.items() if k != "MONSTERA_VIEW_TOKEN"}
        result = subprocess.run([sys.executable, "-I", "-S", str(path), "--self-test"],
                                cwd=self.root, env=env, capture_output=True,
                                timeout=20, check=False)
        if result.returncode != 0 or result.stdout.strip() != self.self_test_output:
            raise ValueError("approved viewer did not pass local self-test")

    def activate(self, package, approved):
        # Validate before any activation write. The approved hash must arrive
        # independently from maintainer review; never infer it from the file.
        data = file_bytes(package)
        self.validate_package(data, approved)
        with self._lock():
            current = self.status()
            target = plain(self.versions / (approved + ".pyz"))
            if target.exists():
                self.artifact(approved)
            else:
                atomic(target, data)
                self.artifact(approved)
            self._probe(self.artifact(approved))
            if current["active"] == approved:
                return current
            new = {"schema": 1, "active": approved,
                   "previous": current["active"] if current["active"] is not None else
                        (current["previous"] if current["previous"] != approved else None)}
            atomic(self.pointer, encoded(new))
            return new

    def rollback(self):
        with self._lock():
            current = self.status()
            previous = current["previous"]
            if previous is None:
                raise ValueError("no previous approved release")
            self._probe(self.artifact(previous))
            new = {"schema": 1, "active": previous, "previous": current["active"]}
            atomic(self.pointer, encoded(new))
            return new

    def deactivate(self):
        # Non-destructive uninstall first step; preserve approved packages and
        # private user files. Re-activation needs explicit rollback/approval.
        with self._lock():
            current = self.status()
            if current["active"] is None:
                return current
            new = {"schema": 1, "active": None, "previous": current["active"]}
            atomic(self.pointer, encoded(new))
            return new

    def launch(self, args):
        with self._lock():
            current = self.status()
            if current["active"] is None:
                raise ValueError("no active viewer release")
            app = self.artifact(current["active"])
            # No shell, no inherited Python import paths or sitecustomize.
            # Lock held during viewer lifetime: close viewer before switching.
            return subprocess.call([sys.executable, "-I", "-S", str(app), *args], cwd=self.root)


def main(*, build_package=build, installation=Installation, description=__doc__):
    parser = argparse.ArgumentParser(description=description)
    subs = parser.add_subparsers(dest="action", required=True)
    builder = subs.add_parser("build")
    builder.add_argument("--source", required=True)
    builder.add_argument("--output", required=True)
    for name in ("install", "rollback", "deactivate", "status", "launch"):
        sub = subs.add_parser(name)
        sub.add_argument("--root", required=True)
        if name == "install":
            sub.add_argument("--package", required=True)
            sub.add_argument("--approved-sha256", required=True)
        if name == "launch":
            sub.add_argument("viewer_args", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.action == "build":
        data = build_package(args.source)
        out = Path(args.output)
        # Refuse to overwrite arbitrary existing files.
        with out.open("xb") as stream:
            stream.write(data)
        print(sha(data))
        return
    install = installation(args.root)
    if args.action == "launch":
        child = args.viewer_args
        if child[:1] == ["--"]:
            child = child[1:]
        raise SystemExit(install.launch(child))
    if args.action == "install":
        result = install.activate(args.package, args.approved_sha256)
    else:
        result = getattr(install, args.action)()
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
