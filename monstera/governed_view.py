"""Read-only executive viewer for verified fictional governed report projections."""
from datetime import datetime
from html import escape
from urllib.request import Request
import json,re,webbrowser
from .forecast_research import ACTIVE
from .forecast_worker import ForecastViewerServer
from .private_worker import SnapshotClient,MAX_BODY,env_token
from .contracts import Horizon

MODE="FICTIONAL_GOVERNED_REPORT"
NOTICE="Offline fictional fixtures only. No real prices, actual charges, orders, alerts or investment readiness."
BASE={"schema":1,"mode":MODE,"actual_data":False,"readiness":"NOT_READY","promotion_allowed":False,"notice":NOTICE}
PHASES=("primary-1","sol-1","primary-2","sol-2")
DIMS=("input_tokens","output_tokens","compute_ms")
RESOURCE_FIELDS=("cap_fixture","consumed_fixture","held_fixture","remaining_fixture")
REASON=re.compile(r"[a-z0-9_]{1,100}")
HEX=re.compile(r"[a-f0-9]{64}")


def counter(n):return type(n) is int and 0<=n<=10**12


def reason(value):
    if value is not None and (not isinstance(value,str) or not REASON.fullmatch(value)):raise ValueError("invalid reason")
    return value


def resource(x):
    if not isinstance(x,dict) or set(x)!=set(RESOURCE_FIELDS):raise ValueError("invalid resource projection")
    for k in RESOURCE_FIELDS:
        if not isinstance(x[k],dict) or set(x[k])!=set(DIMS) or not all(counter(n) for n in x[k].values()):raise ValueError("invalid fixture units")
    for k in DIMS:
        if sum(x[f][k] for f in RESOURCE_FIELDS[1:])!=x["cap_fixture"][k]:raise ValueError("inconsistent resource commitment")
    return x


def validate(data):
    if not isinstance(data,dict) or any(data.get(k)!=v for k,v in BASE.items()) or type(data.get("schema")) is not int:
        raise ValueError("foreign governed projection")
    if data.get("availability")=="not_started":
        if data!= {**BASE,"availability":"not_started"}:raise ValueError("invalid empty projection")
        return data
    expected=set(BASE)|{"availability","fixture_asof","report_digest","required_role_work","valid_role_work",
       "missing_role_work","coverage_complete","budget_quarantined","fixture_usage_uncertain","native_notices",
       "actual_ai_calls","actual_bill","shared_resources","profiles","unavailable_horizons"}
    if set(data)!=expected or data["availability"]!="verified_fixture" or data["actual_bill"] is not None:
        raise ValueError("invalid governed projection schema")
    if datetime.fromisoformat(data["fixture_asof"]).utcoffset() is None or not isinstance(data["report_digest"],str) or not HEX.fullmatch(data["report_digest"]):
        raise ValueError("invalid fixture identity")
    if not all(type(data[k]) is bool for k in ("coverage_complete","budget_quarantined","fixture_usage_uncertain")):
        raise ValueError("invalid coverage flags")
    if any(type(data[k]) is not int or data[k]!=0 for k in ("native_notices","actual_ai_calls")):
        raise ValueError("actual call or notice prohibited")
    counts=[data[k] for k in ("required_role_work","valid_role_work","missing_role_work")]
    if not all(counter(n) for n in counts) or counts[0]!=counts[1]+counts[2] or data["coverage_complete"] is not (counts[2]==0):
        raise ValueError("coverage count mismatch")
    shared=resource(data["shared_resources"])
    if not isinstance(data["profiles"],list) or [p["profile"] for p in data["profiles"]]!=list(ACTIVE):raise ValueError("profile roster mismatch")
    required=valid=0
    for p in data["profiles"]:
        if set(p)!={"profile","horizon","status","role_outcome","coverage","vetoes","resources"} or p["status"]!="NOT_READY" or p["horizon"]!=Horizon.INTRADAY.value:
            raise ValueError("invalid profile projection")
        reason(p["role_outcome"]);resource(p["resources"])
        if not isinstance(p["vetoes"],list) or not p["vetoes"] or len(p["vetoes"])>50 or len(set(p["vetoes"]))!=len(p["vetoes"]):raise ValueError("invalid vetoes")
        for v in p["vetoes"]:
            if v is None:raise ValueError("empty veto")
            reason(v)
        cov=p["coverage"]
        if not isinstance(cov,list) or len(cov) not in (2,4) or [x["stage"] for x in cov]!=list(PHASES[:len(cov)]):raise ValueError("invalid role stages")
        for x in cov:
            if set(x)!={"stage","meter_status","meter_reason","role_valid","role_issue"} or type(x["role_valid"]) is not bool:
                raise ValueError("invalid stage projection")
            for k in ("meter_status","meter_reason","role_issue"):reason(x[k])
            if x["meter_status"] not in ("consumed","consumed_late","unknown","deferred","overrun_quarantine","meter_mismatch_quarantine"):
                raise ValueError("unexpected final meter status")
            if x["role_valid"] and (x["meter_status"]!="consumed" or x["role_issue"] is not None):raise ValueError("unmetered role approval")
        required+=len(cov);valid+=sum(x["role_valid"] for x in cov)
    if [required,valid]!=counts[:2]:raise ValueError("profile/shared role counts")
    for f in ("consumed_fixture","held_fixture"):
        for k in DIMS:
            if shared[f][k]!=sum(p["resources"][f][k] for p in data["profiles"]):raise ValueError("shared resource mismatch")
    missing=data["unavailable_horizons"]
    wanted={(p,h.value) for p in ACTIVE for h in Horizon if h is not Horizon.INTRADAY}
    if not isinstance(missing,list) or len(missing)!=12 or {(x["profile"],x["horizon"]) for x in missing}!=wanted or any(set(x)!={"profile","horizon"} for x in missing):
        raise ValueError("unavailable horizon mismatch")
    return data


class GovernedClient(SnapshotClient):
    def fetch(self):
        req=Request(self.origin+"/v1/snapshot",headers={"Authorization":"Bearer "+self.token})
        with self.opener.open(req,timeout=10) as response:raw=response.read(MAX_BODY+1)
        if len(raw)>MAX_BODY:raise ValueError("oversized governed projection")
        return validate(json.loads(raw))


def render(data=None):
    e=lambda x:escape(str(x if x is not None else "—"))
    html='''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Monstera | Governed research</title><style>
*{box-sizing:border-box}body{margin:0;background:#101d20;color:#eaf3ef;font:15px system-ui,sans-serif}main{max-width:1240px;margin:auto;padding:26px 22px}header{display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap;align-items:center}h1{font-size:28px;margin:4px 0}h2{font-size:20px;margin:24px 0 12px}h3{margin:0 0 6px;font-size:20px}.eyebrow{letter-spacing:1.2px;font-size:12px;color:#8bc8ad;font-weight:700}.badge{border:1px solid #e8b36b;background:#352b20;color:#ffce8e;padding:8px 14px;border-radius:999px;font-weight:800}.muted{color:#abbfbc}.grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}.cards{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}.card{background:#192b2e;border:1px solid #35504e;border-radius:14px;padding:18px;min-width:0}.value{font-size:30px;font-weight:750;color:#d7eee4}.tiny{font-size:12px;color:#aabdb8}.warn{color:#ffce8e}.good{color:#9cddd0}.bar{height:9px;background:#304644;border-radius:6px;overflow:hidden;margin:9px 0}.bar span{display:block;height:100%;background:#79c5a8}.bar .held{background:#dab177}.row{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:10px}.work{border-top:1px solid #38504e;padding:8px 0;display:grid;grid-template-columns:1fr auto;gap:6px}.work p{grid-column:1/-1;margin:0;font-size:13px;color:#aabdb8;overflow-wrap:anywhere}.chips{display:flex;flex-wrap:wrap;gap:5px}.chip{font-size:12px;color:#ffd197;border:1px solid #70583d;border-radius:5px;padding:4px 6px;overflow-wrap:anywhere;max-width:100%}.status{background:#352c21;border:1px solid #a47b4e;border-radius:12px;padding:16px;margin:20px 0;color:#ffe0b2}.mono{font:12px monospace;overflow-wrap:anywhere}footer{margin:30px 0;color:#abc0b9}@media(max-width:720px){main{padding:18px 12px}.grid{grid-template-columns:repeat(2,minmax(0,1fr))}.cards{grid-template-columns:1fr}h1{font-size:24px}.card{padding:14px}}@media(max-width:360px){.grid{grid-template-columns:1fr}}
</style></head><body><main><header><div><div class="eyebrow">MONSTERA · PRIVATE RESEARCH</div><h1>Governed research control room</h1></div><div class="badge">NOT_READY · FIXTURE ONLY</div></header>'''
    html+='<p class="muted">'+e(NOTICE)+'</p>'
    if data is None or data.get("availability")=="not_started":
        return html+'<div class="status" role="alert">Verified report unavailable / not started. No figures displayed. No candidate signals.</div></main></body></html>'
    validate(data)
    def metric(label,val,sub):return f'<div class="card"><div class="tiny">{e(label)}</div><div class="value">{e(val)}</div><div class="tiny">{e(sub)}</div></div>'
    def meter(res):
        out=''
        names={"input_tokens":"Input tokens","output_tokens":"Output tokens","compute_ms":"Compute milliseconds"}
        for k in DIMS:
            cap=res["cap_fixture"][k];consumed=res["consumed_fixture"][k];held=res["held_fixture"][k]
            u=round(100*consumed/cap,1) if cap else 0;h=round(100*held/cap,1) if cap else 0
            out+=f'<p class="tiny">{names[k]} · {consumed:,} used · {held:,} held · {cap:,} cap</p><div class="bar"><span style="width:{u+h}%;background:linear-gradient(90deg,#79c5a8 {100*u/(u+h) if u+h else 0}%,#dab177 0)"></span></div>'
        return out
    html+=f'<p class="tiny">Verified fictional report · Fixture clock {e(data["fixture_asof"])} · <span class="mono">Digest {e(data["report_digest"][:16])}</span> · Not live</p>'
    if not data["coverage_complete"] or data["budget_quarantined"] or data["fixture_usage_uncertain"]:
        html+=f'<div class="status" role="alert">Coverage incomplete or resource hold. {e(data["missing_role_work"])} required role units missing/invalid; quarantine: {e(data["budget_quarantined"])}; uncertain fixture usage: {e(data["fixture_usage_uncertain"])}. No candidate may advance.</div>'
    html+='<div class="grid">'+metric("Required role coverage",f'{data["valid_role_work"]}/{data["required_role_work"]}',"Valid / required work")+metric("Native notices",0,"No preview or transport")+metric("Unavailable horizons",len(data["unavailable_horizons"]),"No fabricated coverage")+metric("Actual AI expenditure","Unknown","No actual bill or model calls")+'</div>'
    html+='<h2>Shared fixture resource envelope</h2><div class="card">'+meter(data["shared_resources"])+'<p class="tiny">Green: consumed fixture units · amber: held fixture units · not provider usage or INR.</p></div><h2>Independent competitor decisions</h2><div class="cards">'
    for p in data["profiles"]:
        count=sum(x["role_valid"] for x in p["coverage"])
        html+=f'<section class="card"><h3>{e(p["profile"].title())}</h3><p class="tiny">{e(p["horizon"])} · {count}/{len(p["coverage"])} valid role units · <strong class="warn">NOT_READY</strong></p>'
        html+=f'<p class="muted">Role result: {e(p["role_outcome"].replace("_"," "))}</p>'
        for w in p["coverage"]:
            html+=f'<div class="work"><span>{e(w["stage"])}</span><strong class="{"good" if w["role_valid"] else "warn"}">{"Valid" if w["role_valid"] else "Missing / invalid"}</strong><p>{e(w["meter_status"])} · {e(w["meter_reason"] or w["role_issue"] or "fixture outcome only")}</p></div>'
        html+=meter(p["resources"])+'<div class="chips">'+"".join(f'<span class="chip">{e(v.replace("_"," "))}</span>' for v in p["vetoes"])+'</div></section>'
    html+='</div><h2>Unavailable scopes</h2><div class="card"><p>All non-intraday scopes are explicitly blocked in this report. Vidura remains a separate passive reference: no governed candidate is shown here.</p></div><footer>Read-only verified fictional outcomes; no raw prices, model weights, order interface, or actual cost data.</footer></main></body></html>'
    return html


class GovernedViewer(ForecastViewerServer):
    renderer=staticmethod(render)


def serve_viewer(origin,port,open_browser=False):
    with GovernedViewer(GovernedClient(origin,env_token()),port) as server:
        if open_browser:webbrowser.open(server.launch_url)
        else:print(server.launch_url,flush=True)
        server.serve_forever()
