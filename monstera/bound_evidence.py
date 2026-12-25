"""One sealed synthetic historical evidence chain, not a live candidate gate.

The path module freezes calibration and candidate geometry together. Reuse
that very freeze and its observed labels for scoring and deterioration.
No separate independently generated candidates and no actionable preview.
"""
import argparse
from collections import Counter
from datetime import datetime
from pathlib import Path

from . import calibration_gate as cal, deterioration as det, path_stress as path
from .contracts import digest, canonical
from .forecast_research import ACTIVE
from .intraday_fold import TARGET, H, _cohort
from .journal import Journal
from .ledger import rows, append
from .review_protocol import plain
from .runner import lease

SCHEMA = "fictional-bound-native-evidence-v1"


def precommit(variant):
    p = path.precommit(variant)
    d = det.precommit(p["calibration_plan"]["variant"])
    if d["calibration"] != p["calibration_plan"]:
        raise ValueError("different calibration precommit")
    return plain({"schema": SCHEMA, "path_plan": p, "monitor_plan": d,
                  "expected": p["roster"], "blocked_horizons": p["other_horizons"],
                  "sample_floor": cal.MIN_MATCHED, "actual_data": False,
                  "promotion_allowed": False, "preview_allowed": False})


def roster(records):
    return [(r["key"], r["profile"], r["horizon"], r["template"]) for r in records]


def bind(plan, frozen, observed):
    """Bind evidence from the journal replay, never authorize from arbitrary rows.

    The entry point derives all upstream records from the sealed fixture source
    and compares every earlier phase byte-for-byte. This function additionally
    checks identity links and coverage; hashes alone are not signed proof.
    """
    p = plan["path_plan"]
    cp = p["calibration_plan"]
    cf = frozen["calibration_freeze"]
    co = observed["calibration_observation"]
    if plan != precommit(p["variant"]):
        raise ValueError("changed integrated precommit")
    if (frozen["plan_digest"] != digest(p)
            or observed["frozen_digest"] != digest(frozen)
            or frozen["post_issue_path_opened"] is not False):
        raise ValueError("foreign freeze/observation")
    expected = [tuple(x) for x in plan["expected"]]
    if (roster(frozen["candidates"]) != expected or roster(observed["results"]) != expected
            or len(set(expected)) != len(expected)):
        raise ValueError("missing, foreign or reordered candidate roster")
    blocked = [(x["profile"], x["horizon"], x["template"]) for x in observed["blocked_other_horizons"]]
    if blocked != [tuple(x) for x in plan["blocked_horizons"]]:
        raise ValueError("other horizon coverage changed")
    # Both consume the SAME calibration observation, not separate replay labels.
    a = cal.assess(cp, cf, co)
    m = det.native(plan["monitor_plan"], cf, co)
    if (m["source_assessment_digest"] != digest(a)
            or m["native_matched_cohorts"] != a["matched_cohorts"]):
        raise ValueError("monitor assessment mismatch")
    monitors = {x["profile"]: x for x in m["monitors"]}
    if tuple(monitors) != tuple(ACTIVE) or len(monitors) != len(m["monitors"]):
        raise ValueError("monitor profile roster mismatch")
    frs = {r["key"]: r for r in cf["holdouts"]}
    os = {r["key"]: r for r in co["outcomes"]}
    passed = set(a["matched_cohorts"])
    out = []
    for fr, ob in zip(frozen["candidates"], observed["results"]):
        key, profile = fr["key"], fr["profile"]
        cohort = _cohort(fr["cohort"])
        native = frs[key]
        if cohort.key != key or native["cohort"] != fr["cohort"] or fr["maturity"] != native["cohort"]["maturity"]:
            raise ValueError("cohort or maturity mismatch")
        f = next((x for x in native["forecasts"] if x["profile"] == profile), None)
        fp = fr["frozen_plan_digest"]
        typed = path.plan_for(fr["template"], H, cohort.issued + 10 * path.STEP)
        if (fp != digest({k:v for k,v in fr.items() if k != "frozen_plan_digest"})
                or ob["frozen_plan_digest"] != fp or fr["plan"] != plain(typed)
                or fr["plan_digest"] != digest(typed)
                or fr["issue_source"] != native["source_digest"]
                or (fr["forecast_key"], fr["forecast_digest"]) !=
                   ((f["forecast_key"], f["forecast_digest"]) if f else (None, None))):
            raise ValueError("candidate geometry, source or forecast mismatch")
        mon = monitors[profile]
        if f and mon["model_version"] != f["model_version"]:
            raise ValueError("monitor version mismatch")
        label = os[key]["label"]
        proof = ob["path"]
        censored = ob["outcome"]["status"] == "censored"
        if (proof is None) != censored:
            raise ValueError("path status/proof mismatch")
        if proof:
            if (not label or key not in passed or proof["label_digest"] != label["label_digest"]
                    or proof["maturity_source"] != label["maturity_source"]
                    or proof["issue_reference"] != fr["issue_reference"]
                    or proof["count"] != 30
                    or datetime.fromisoformat(proof["historical_batch_received"]) != cohort.maturity):
                raise ValueError("path and label evidence mismatch")
        vetoes = ["historical_not_fresh", "fictional_not_operational"]
        if key not in passed:
            vetoes.append("unmatched_calibration")
        if a["matched"] < plan["sample_floor"] or not a["minimum_matched_met"]:
            vetoes.append("insufficient_calibration_sample")
        if censored:
            vetoes.append("path_censored")
        if mon["state"] in ("deterioration_freeze", "data_hold", "warning"):
            vetoes.append(mon["state"])
        if not mon["new_candidates_allowed"]:
            vetoes.append("monitor_not_authorized")
        # Separate actual risk and independent review have not been composed.
        vetoes += ["risk_snapshot_not_bound", "independent_review_not_bound"]
        identity = {"target": TARGET, "horizon": fr["horizon"], "profile": profile,
                    "cohort_key": key, "issued": cohort.issued, "maturity": cohort.maturity,
                    "model_version": f["model_version"] if f else None,
                    "forecast_digest": fr["forecast_digest"], "forecast_key": fr["forecast_key"],
                    "issue_source": fr["issue_source"], "snapshot_digest": native["snapshot_digest"],
                    "issue_prefix_digest": fr["issue_prefix_digest"],
                    "template": fr["template"], "plan_digest": fr["plan_digest"],
                    "frozen_plan_digest": fp}
        out.append({"candidate_id": digest(identity), "identity": identity,
                    "observed_path_digest": digest(ob), "label_digest": label["label_digest"] if label else None,
                    "assessment_digest": digest(a), "monitor_digest": digest(mon),
                    "monitor_state": mon["state"], "vetoes": vetoes, "readiness": "NOT_READY",
                    "preview_allowed": False, "promotion_allowed": False})
    if len({r["candidate_id"] for r in out}) != len(expected):
        raise ValueError("duplicate bound identities")
    return plain({"freeze_digest": digest(frozen), "observation_digest": digest(observed),
                  "assessment": a, "deterioration": m, "candidates": out,
                  "other_horizons": observed["blocked_other_horizons"],
                  "veto_counts": Counter(v for x in out for v in x["vetoes"]),
                  "unique_matched_cohorts": a["matched"], "plan_count": len(out),
                  "readiness": "NOT_READY", "preview_allowed": False, "promotion_allowed": False,
                  "actual_data": False, "independent_ai_review": False})


def run(root, phase="audit", variant="complete"):
    if phase not in ("audit", "status"):
        raise ValueError("invalid bound evidence phase")
    root = Path(root)
    if root.is_symlink():
        raise ValueError("invalid bound evidence root")
    root.mkdir(parents=True, exist_ok=True)
    db = root / "bound-native-evidence.sqlite3"
    with lease(root / "bound-native-evidence.lock"):
        if any(x.name not in {db.name, "bound-native-evidence.lock"} or x.is_symlink() for x in root.iterdir()):
            raise ValueError("foreign bound evidence state")
        if phase == "status" and not db.exists():
            raise ValueError("no sealed evidence")
        j = Journal(db)
        try:
            old = rows(j)
            if len(old) > 4 or phase == "status" and len(old) != 4:
                raise ValueError("incomplete or foreign bound evidence state")
            def seal(i, kind, payload):
                nonlocal old
                if len(old) == i:
                    append(j, kind, payload, old)
                    old = rows(j)
                elif old[i][1:3] != (kind, payload):
                    raise ValueError("changed sealed bound evidence")
            plan = precommit(variant)
            seal(0, "plan", plan)
            frozen = path.freeze(plan["path_plan"])
            seal(1, "frozen", frozen)
            obs = path.observe(plan["path_plan"], frozen)
            seal(2, "observed", obs)
            result = bind(plan, frozen, obs)
            seal(3, "bound", result)
            return result
        finally:
            j.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", required=True)
    parser.add_argument("--phase", choices=("audit", "status"), default="audit")
    parser.add_argument("--variant", choices=path.VARIANTS, default="complete")
    args = parser.parse_args()
    print(canonical(run(args.state_dir, args.phase, args.variant)))
