"""Experimental semantic checkpoint for verified fictional reconciliation.
Never installed or used to bypass the legacy Ledger cap. Receipt must be
independently retained from a verified replay, not trusted from the same file.
"""
import json
from decimal import Decimal as D
from .contracts import canonical,digest
from .reconciliation import Ledger,State,Action,Fill,decode_crisis,unpack
from .scaling import Plan,State as ScaleState
from .trader_risk import hash_ok

MODE="FICTIONAL_SEMANTIC_CHECKPOINT_V1"
FIELDS={"opening","at","crisis","actions","dispositions","sources","intents","imports","applied","exceptions","voided","review_refs","scale","allocation_reports"}
SCALE_FIELDS={"plans","states","links","consumed_fills","review_required","retired","review_refs"}
MAX_BYTES=16_000_000 # intentionally bounded; no legacy cap change

def state_payload(s):
    if type(s) is not State or set(vars(s))-{"_accounting_cache","_action_cache"}!=FIELDS or set(vars(s.scale))!=SCALE_FIELDS:
        raise ValueError("unsupported fixture state schema")
    return json.loads(canonical({**{k:getattr(s,k) for k in FIELDS},"scale":vars(s.scale)}))

def restore_payload(payload):
    if type(payload) is not dict or set(payload)!=FIELDS or set(payload["scale"])!=SCALE_FIELDS:
        raise ValueError("unsupported checkpoint schema")
    s=State();s.opening=D(payload["opening"]);s.at=payload["at"];s.crisis=decode_crisis(payload["crisis"])
    s.actions={k:Action.parse(v) for k,v in payload["actions"].items()}
    s.imports={k:Fill.parse(v) for k,v in payload["imports"].items()}
    s.dispositions=dict(payload["dispositions"]);s.applied=dict(payload["applied"])
    s.exceptions={k:{**v,**({"candidate":Fill.parse(v["candidate"])} if "candidate" in v else {})} for k,v in payload["exceptions"].items()}
    for k in ("sources","intents","voided","review_refs"):setattr(s,k,set(payload[k]))
    s.allocation_reports=list(payload["allocation_reports"])
    p=payload["scale"]
    s.scale.plans={k:unpack(v,Plan,("total",),True) for k,v in p["plans"].items()}
    s.scale.states={k:unpack(v,ScaleState,("consumed",),tuples=("receipts",)) for k,v in p["states"].items()}
    s.scale.links={k:{**v,"reserved":D(v["reserved"]),"consumed":D(v["consumed"])} for k,v in p["links"].items()}
    s.scale.consumed_fills={k:{**v,"value":D(v["value"])} for k,v in p["consumed_fills"].items()}
    for k in ("review_required","retired","review_refs"):setattr(s.scale,k,set(p[k]))
    if state_payload(s)!=payload:raise ValueError("semantic checkpoint round trip mismatch")
    return s

def capture(ledger):
    """Create candidate bytes and an independent receipt from verified source."""
    if type(ledger) is not Ledger or ledger.path.name!="fixture-reconciliation.sqlite3":
        raise ValueError("fictional Ledger required")
    es,s=ledger.inspect()
    if not es or not hash_ok(es[-1][3]):raise ValueError("verified initialized source required")
    body={"mode":MODE,"event_count":len(es),"source_head":es[-1][3],"state":state_payload(s),"snapshot_sha256":digest(s.snapshot())}
    encoded=canonical(body).encode()
    if len(encoded)>MAX_BYTES:raise ValueError("checkpoint exceeds prototype limit")
    receipt={"mode":MODE,"event_count":len(es),"source_head":es[-1][3],"checkpoint_sha256":digest(body)}
    return encoded,receipt

def restore(encoded,receipt):
    if type(encoded) is not bytes or len(encoded)>MAX_BYTES or type(receipt) is not dict or set(receipt)!={"mode","event_count","source_head","checkpoint_sha256"}:
        raise ValueError("exact independently retained receipt required")
    body=json.loads(encoded)
    if type(body) is not dict or set(body)!={"mode","event_count","source_head","state","snapshot_sha256"} or canonical(body).encode()!=encoded:
        raise ValueError("noncanonical checkpoint")
    if body["mode"]!=MODE or receipt["mode"]!=MODE or body["event_count"]!=receipt["event_count"] or body["source_head"]!=receipt["source_head"] or not hash_ok(body["source_head"]) or type(body["event_count"]) is not int or body["event_count"]<1 or type(receipt["event_count"]) is not int or not hash_ok(receipt["checkpoint_sha256"]) or digest(body)!=receipt["checkpoint_sha256"]:
        raise ValueError("checkpoint receipt mismatch")
    s=restore_payload(body["state"])
    if digest(s.snapshot())!=body["snapshot_sha256"]:raise ValueError("semantic snapshot mismatch")
    return s

def compare_verified_suffix(ledger,encoded,receipt):
    """QA only: compare typed restore + actual verified suffix to cold replay.
    Ledger.inspect is still mandatory. No optimization claim or live changes.
    """
    restored=restore(encoded,receipt)
    es,cold=ledger.inspect();n=receipt["event_count"]
    if not 1<=n<=len(es) or es[n-1][3]!=receipt["source_head"]:raise ValueError("checkpoint not on verified source")
    for _,kind,p,_ in es[n:]:restored.apply(kind,p)
    if state_payload(restored)!=state_payload(cold) or canonical(restored.snapshot())!=canonical(cold.snapshot()):
        raise ValueError("checkpoint suffix differs from cold replay")
    return {"event_count":len(es),"head":es[-1][3],"suffix":len(es)-n,"state_sha256":digest(state_payload(restored))}
