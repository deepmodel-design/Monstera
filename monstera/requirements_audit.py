"""Static, read-only review inventory. This is not a release or trading gate."""
import argparse
import ast
import hashlib
import json
from pathlib import Path


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inspect(root):
    root = Path(root).resolve()
    manifest = json.loads((root / "docs/requirements_inventory.json").read_text())
    if manifest["schema"] != 1:
        raise ValueError("unknown inventory schema")
    rows = manifest["rows"]
    ids = [row["id"] for row in rows]
    if len(ids) != len(set(ids)) or not rows:
        raise ValueError("invalid requirement inventory")
    def evidence_path(name):
        rel = Path(name)
        if rel.is_absolute() or ".." in rel.parts or not rel.parts or (
            rel.parts[0] not in {"monstera", "tests", "docs", "packaging"}
            and rel.as_posix() not in {".github/workflows/windows-fixture-acceptance.yml",
                                       ".github/workflows/windows-native-fixture-setup.yml",
                                       ".github/workflows/windows-native-trader-fixture.yml"}
        ):
            raise ValueError("invalid evidence path")
        path = (root / rel).resolve()
        if not path.is_relative_to(root):
            raise ValueError("evidence outside repository")
        return path
    def drift(evidence):
        changed = []
        for name, sha in evidence.items():
            path = evidence_path(name)
            if not path.is_file() or _sha(path) != sha:
                changed.append(name)
        return sorted(changed)
    common_drift = drift(manifest["common"])
    cli_file = root / "monstera/cli.py"
    commands = set()
    if cli_file.is_file():
        tree = ast.parse(cli_file.read_text())
        commands = {n.args[0].value for n in ast.walk(tree)
                    if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                    and n.func.attr == "add_parser" and n.args
                    and isinstance(n.args[0], ast.Constant)
                    and isinstance(n.args[0].value, str)}
    audited = []
    for row in rows:
        changed = drift(row["evidence"])
        missing = sorted(set(row["commands"]) - commands)
        audited.append({"id": row["id"], "title":row["title"],
                        "reviewed_classification":row["classification"],
                        "status":"REVIEW_REQUIRED" if changed or missing or common_drift else "EVIDENCE_MATCH",
                        "changed_or_missing":changed, "missing_commands":missing,
                        "remaining":row["remaining"]})
    # These are direct static imports, not assertions of runtime orchestration.
    modules = ("intraday_fold","candidate_contract","calibration_gate","path_stress",
               "trailing_capacity","deterioration","missed_alerts", "review_protocol",
               "bound_evidence","fresh_risk_binding","bound_review","restart_binding",
               "budget_governor","governed_report","governed_snapshot","governed_view","governed_backup")
    edges = []
    for mod in modules:
        p = root / f"monstera/{mod}.py"
        if not p.is_file():
            continue
        for node in ast.walk(ast.parse(p.read_text())):
            if not isinstance(node, ast.ImportFrom) or node.level != 1:
                continue
            if node.module in modules:
                edges.append((mod, node.module))
            elif node.module is None:
                # Also capture `from . import module as alias` without
                # interpreting runtime behavior or treating import as proof.
                edges.extend((mod, alias.name) for alias in node.names
                             if alias.name in modules)
    return {"schema":1,"reviewed_head":manifest["reviewed_head"],
            "reviewed_main":manifest["reviewed_main"],
            "readiness":"NOT_READY","meaning":"Static hashes and declared commands only; no new performance, execution, or end-to-end proof.",
            "common_drift":common_drift,"rows":audited,
            "direct_import_edges":sorted(set(edges)),
            "review_required":sum(r["status"] == "REVIEW_REQUIRED" for r in audited)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = p.parse_args()
    result = inspect(args.root)
    print(json.dumps(result,indent=2,sort_keys=True))
    return int(result["review_required"] != 0)


if __name__ == "__main__":
    raise SystemExit(main())
