"""Independent, bounded semantic checkpoint comparison evidence, never a restore input.

The caller retains the source receipt independently and must supply it again
when verifying. The attestation is bound to that exact source receipt, but
does not authorize skipping even one source event or trusting a derived cache.
"""
from .contracts import digest
from .typed_fixture_journal import _receipt
from .typed_disk_semantic_replay import verify_disk_replay, MAPS, SETS
from .trader_risk import hash_ok

MODE="FICTIONAL_WARM_CHECKPOINT_ATTESTATION_V1"

def bind_summary(summary,receipt):
    return {"mode":MODE,"source_receipt":_receipt(receipt),
            "semantic_sha256":summary["semantic_sha256"],
            "snapshot_sha256":digest(summary["snapshot"]),
            "counts":dict(summary["counts"])}

def verify_checkpoint_attestation(store,attestation,*,expected_receipt):
    expected=_receipt(expected_receipt)
    if type(attestation) is not dict or set(attestation)!={"mode","source_receipt","semantic_sha256","snapshot_sha256","counts"} or attestation["mode"]!=MODE:
        raise ValueError("exact fictional checkpoint attestation required")
    counts=attestation["counts"]
    if (type(counts) is not dict or set(counts)!=set((*MAPS,*SETS))
        or any(type(n) is not int or n<0 for n in counts.values())
        or not hash_ok(attestation["semantic_sha256"]) or not hash_ok(attestation["snapshot_sha256"])):
        raise ValueError("invalid checkpoint attestation shape")
    if _receipt(attestation["source_receipt"])!=expected:
        raise ValueError("checkpoint attestation source receipt mismatch")
    replay=verify_disk_replay(store,expected_receipt=expected)
    actual=bind_summary(replay,expected)
    # Exact canonical digest also distinguishes bool from int and int from text.
    if digest(actual)!=digest(attestation):
        raise ValueError("checkpoint attestation semantic mismatch")
    return actual
