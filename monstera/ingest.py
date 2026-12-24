"""Strict normalized JSON fixture adapter. No real source or HTTP client."""
from datetime import datetime,date
from decimal import Decimal as D
from pathlib import Path
import json,hashlib
from .evidence import *

def schema(obj,keys):
    if not isinstance(obj,dict) or set(obj)!=set(keys):raise ValueError("unknown or missing input field")
def text(v):
    if not isinstance(v,str):raise ValueError("text required")
    return v
def decimal(v):
    if not isinstance(v,str):raise ValueError("decimal string required")
    x=D(v);dec(x);return x
def ts(v):
    x=datetime.fromisoformat(text(v));aware(x);return x
def dt(v):return date.fromisoformat(text(v))
def arr(v):
    if not isinstance(v,list):raise ValueError("array required")
    return v

def stamp(obj):
    schema(obj,{"source_id","family","revision","supersedes","event_at","published_at","received_at","url","title","body","body_sha256","archived_release_verified","withdrawn"})
    body=text(obj["body"])
    if hashlib.sha256(body.encode("utf-8")).hexdigest()!=obj["body_sha256"]:raise ValueError("body hash mismatch")
    return Stamp(text(obj["source_id"]),text(obj["family"]),obj["revision"],obj["supersedes"],ts(obj["event_at"]),ts(obj["published_at"]),ts(obj["received_at"]),text(obj["url"]),text(obj["title"]),body,obj["archived_release_verified"],obj["withdrawn"])

def row(obj):
    if not isinstance(obj,dict):raise ValueError("record object required")
    k=Kind(obj.get("kind"))
    if k==Kind.FINANCIAL:
        schema(obj,{"kind","stamp","isin","scope","period","start","end","facts"})
        ff=[]
        for f in arr(obj["facts"]):
            schema(f,{"metric","value","unit"});ff.append(Fact(Metric(f["metric"]),decimal(f["value"]),Unit(f["unit"])))
        return Financial(stamp(obj["stamp"]),text(obj["isin"]),Scope(obj["scope"]),Period(obj["period"]),dt(obj["start"]),dt(obj["end"]),tuple(ff))
    if k==Kind.MACRO:
        schema(obj,{"kind","stamp","series_id","region","frequency","seasonal_adjustment","start","end","value","unit"})
        return Macro(stamp(obj["stamp"]),text(obj["series_id"]),text(obj["region"]),text(obj["frequency"]),text(obj["seasonal_adjustment"]),dt(obj["start"]),dt(obj["end"]),None if obj["value"] is None else decimal(obj["value"]),Unit(obj["unit"]))
    schema(obj,{"kind","stamp","entity_ids","category","event_key"})
    return Document(stamp(obj["stamp"]),k,tuple(text(x) for x in arr(obj["entity_ids"])),text(obj["category"]),text(obj["event_key"]))

def load_manifest(path):
    def strict_pairs(pairs):
        out={}
        for k,v in pairs:
            if k in out:raise ValueError("duplicate JSON key")
            out[k]=v
        return out
    path=Path(path)
    if path.stat().st_size>20_000_000:raise ValueError("fixture file too large")
    raw=json.loads(path.read_text(encoding="utf-8"),object_pairs_hook=strict_pairs,parse_constant=lambda x: (_ for _ in ()).throw(ValueError("non-finite JSON")))
    schema(raw,{"schema_version","sources","rights","records"})
    if type(raw["schema_version"])!=int or raw["schema_version"]!=1:raise ValueError("unsupported schema")
    sources=[];rights=[]
    for x in arr(raw["sources"]):
        schema(x,{"id","kind","label","rights_id","synthetic"})
        sources.append(Source(text(x["id"]),Kind(x["kind"]),text(x["label"]),text(x["rights_id"]),x["synthetic"]))
    for x in arr(raw["rights"]):
        schema(x,{"id","provider","permitted","verified"})
        if type(x["verified"])!=bool:raise ValueError("verified flag must be boolean")
        rights.append(Rights(text(x["id"]),text(x["provider"]),frozenset(Use(v) for v in arr(x["permitted"])),x["verified"]))
    return EvidenceStore(tuple(sources),tuple(rights),tuple(row(x) for x in arr(raw["records"])))
