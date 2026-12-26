"""Private, read-only local Trader UI. Approved-only default; explicit fixture mode."""
from pathlib import Path
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from datetime import datetime,timezone
from decimal import Decimal as D
from html import escape
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qs,urlencode
import hashlib,secrets,sqlite3,webbrowser,json
from .contracts import canonical,Horizon
from .journal import Journal
from .fixture_backup import ALLOWLIST,capture,read_blob,decrypt,no_symlink,validate_entries,freshness
from .strategy_catalog import Catalog
from .trader_risk import ProfileRegistry,Limits,OPTIONS,exposure,ident
from .reconciliation import Ledger,describe
from .fixture_history import verified
from .typed_fixture_journal import _receipt
from .typed_fixture_receipt_store import TypedReceiptStore
from .typed_risk_fixture_ledger import TypedRiskFixtureLedger
from .typed_fixture_history_index import TypedHistoryIndex

MODE="FICTIONAL_TRADER_VIEWER"
TABS=(("overview","Overview"),("portfolio","Portfolio"),("strategies","Strategies"),("risk","Risk & crisis"),
      ("allocation","Allocation & scaling"),("actions","Model actions"),("reconcile","Reconciliation"),
      ("history","Fill history"),("mis","P&L / MIS"),("health","System & backup"))
TAB_NAMES=dict(TABS)
HORIZONS=tuple(h.value for h in Horizon)
ACTION_STATUSES=("pending","accepted","skipped","expired","missed","partial","filled","partial_skipped","partial_expired","partial_missed")
MAX_QUERY=1500
MAX_ROWS=100
MAX_RESPONSE=4_000_000

@contextmanager
def memory_journal(events,mode):
    validate_entries(events,mode)
    j=Journal(":memory:")
    try:
        j.db.executemany("INSERT INTO journal VALUES(?,?,?,?,?,?)",events);j.db.commit()
        yield j
    finally:j.close()

class VerifiedBackup:
    """A session-only verification result; secret not retained."""
    def __init__(self,path,secret,fixture_id):
        self.path=no_symlink(path)
        raw=read_blob(self.path);b,summary=decrypt(raw,secret,fixture_id)
        self.hash=hashlib.sha256(raw).hexdigest()
        self.created_at=b["created_at"];self.fixture_id=fixture_id
        self.heads={k:v["head"] for k,v in b["journals"].items()}
        self.counts={k:v["event_count"] for k,v in b["journals"].items()}
        self.verified_at=datetime.now(timezone.utc).isoformat()

    def status(self,heads=None):
        try:same=hashlib.sha256(read_blob(self.path)).hexdigest()==self.hash
        except (OSError,ValueError):same=False
        matched=bool(same and heads is not None and heads==self.heads)
        state=freshness(self.created_at,datetime.now(timezone.utc).isoformat(),matched) if same and heads is not None else "not_verified_against_current_journals"
        return {"status":("verified" if same else "changed_or_unavailable"),
            "freshness":state,"created_at":self.created_at,"verified_at":self.verified_at,"event_counts":self.counts,
            "matches_viewed_journal_heads":matched}

class TraderProjection:
    def __init__(self,root,backup=None):
        self.root=no_symlink(root)
        self.backup=backup

    def snapshot(self):
        missing=[rel for rel in ALLOWLIST if not (self.root/rel).is_file()]
        if missing:return {"availability":"missing","missing":missing,
            "backup":self.backup.status() if self.backup else {"status":"not_verified"}}
        try:
            # Exact fixture allowlist, semantic replay, consistent append-only
            # capture; no filesystem state is created by viewing.
            bundle=capture(self.root,"FIXTURE_TRADER_VIEW")
            rec=bundle["journals"]["fixture-reconciliation.sqlite3"]["events"]
            prof=bundle["journals"]["profiles/fictional-trader-profile.sqlite3"]["events"]
            cat=bundle["journals"]["catalog/fixture-strategy-catalog.sqlite3"]["events"]
            with memory_journal(prof,"profile") as j:
                _,proposals,latest,selected,reviews=ProfileRegistry(Path("."))._load(j)
            with memory_journal(cat,"catalog") as j:
                _,packages,_,catalog_reviews,_=Catalog(Path("."))._load(j)
            with memory_journal(rec,"reconciliation") as j:
                events,state=Ledger(Path("."))._read(j)
                status=describe(events,state)
            p=proposals.get(selected)
            risk=exposure(status["accounting"]["pool"],Limits.parse(p["limits"])) if p else None
            # Only typed derived views and allowlisted fields are rendered.
            heads={k:v["head"] for k,v in bundle["journals"].items()}
            data={"availability":"verified","mode":MODE,"actual_data":False,"approved":[],
                "profile":p,"profile_history":[{"version":x["version"],"option":x["option"],
                     "profile_sha256":key,"selected":key==selected} for key,x in proposals.items()],
                "catalog":[{k:v[k] for k in ("profile","horizon","strategy_id","version","package_sha256","expires")}
                     for v in packages.values()],
                "catalog_reviews":[{k:r[k] for k in ("package_sha256","version","as_of","decision","reasons")}
                     for r in catalog_reviews],
                "status":status,"risk":risk,"heads":heads,
                "backup":self.backup.status(heads) if self.backup else {"status":"not_verified"}}
            return data
        except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,PermissionError,RuntimeError,ArithmeticError):
            return {"availability":"unavailable","backup":self.backup.status() if self.backup else {"status":"not_verified"}}


def e(x):
    return escape(str(x),quote=True)

def money(x):
    return f"{D(str(x)):,.2f}"

def percent(x):
    return f"{D(str(x))*100:.2f}%"

def short(x):
    return str(x)[:12]+"…" if x else "—"

def table(headers,rows):
    count=0;shown=[]
    for row in rows:
        count+=1
        if len(shown)<MAX_ROWS:shown.append(row)
    if not shown:return '<p class="empty">No recorded entries match this view.</p>'
    note=f'<p class="muted">Showing {len(shown)} of {count} matching entries; use filters where available.</p>' if count>MAX_ROWS else ""
    return ('<div class="scroll" tabindex="0" aria-label="Scrollable table"><table><thead><tr>'+
            "".join(f'<th scope="col">{e(h)}</th>' for h in headers)+'</tr></thead><tbody>'+
            "".join('<tr>'+"".join(f'<td>{e(v)}</td>' for v in row)+'</tr>' for row in shown)+
            '</tbody></table></div>'+note)

def card(label,value,caption=""):
    return f'<article class="metric"><p>{e(label)}</p><strong>{e(value)}</strong><small>{e(caption)}</small></article>'

def listing(items):
    return '<ul>'+"".join(f'<li>{e(i)}</li>' for i in items)+'</ul>' if items else '<p class="empty">None recorded.</p>'

CSS="""*{box-sizing:border-box}body{margin:0;background:#f2f5f3;color:#15251e;font:15px system-ui,sans-serif;line-height:1.5}a{color:#185d42}a:focus-visible,button:focus-visible,input:focus-visible,select:focus-visible,[tabindex]:focus-visible{outline:3px solid #b46b1f;outline-offset:2px}.skip{position:absolute;left:-999px}.skip:focus{left:8px;top:8px;background:white;z-index:2}header{background:#102c22;color:#eef8f1;padding:22px max(20px,calc((100vw - 1220px)/2))}header p{margin:2px 0;color:#b8d4c4;font-size:13px;letter-spacing:.07em}h1{margin:0;font-size:clamp(1.45rem,3vw,2rem);font-weight:650}.banner{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-top:12px}.pill{display:inline-block;border-radius:999px;padding:5px 12px;background:#f7e1b4;color:#513600;font-weight:700;font-size:12px}.pill.safe{background:#d7eee1;color:#17432c}.wrap{max-width:1220px;margin:0 auto;padding:20px}.notice{padding:14px 16px;background:#fff7e9;border:1px solid #ecd1a2;border-radius:10px;margin:0 0 16px}.nav{display:flex;gap:7px;flex-wrap:wrap;margin:12px 0 18px}.nav a{background:#fff;border:1px solid #d9e2dc;display:inline-block;text-decoration:none;padding:8px 13px;border-radius:7px;font-weight:600}.nav a[aria-current=page]{background:#1b6047;color:white;border-color:#1b6047}.panel{padding:18px;background:white;border:1px solid #dce5df;border-radius:12px;margin:0 0 16px;box-shadow:0 3px 12px #173d2710}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;margin:0 0 18px}.metric{border:1px solid #dce5df;background:#fff;border-radius:10px;padding:14px}.metric p{margin:0;color:#536b60;font-size:13px}.metric strong{display:block;font-size:clamp(1.25rem,2.2vw,1.85rem);font-variant-numeric:tabular-nums;margin:3px 0}.metric small,.muted{color:#536860}.metric small{display:block;font-size:12px}.scroll{overflow-x:auto;border:1px solid #e1e8e3;border-radius:8px;max-width:100%}table{width:100%;border-collapse:collapse;font-size:13px;white-space:nowrap}th{background:#eef4ef;color:#264537;text-align:left;padding:10px;font-weight:700}td{padding:9px 10px;border-top:1px solid #e8eee9;font-variant-numeric:tabular-nums}tbody tr:nth-child(even){background:#fafcfb}.empty{padding:16px;background:#f5f8f5;border-radius:8px;color:#536860}.composition{display:flex;height:14px;border-radius:999px;overflow:hidden;background:#d1e3d7;margin:14px 0 5px}.composition .cash{background:#327c5d}.composition .held{background:#d8b26a}.actions{display:flex;flex-wrap:wrap;gap:10px;margin-top:14px}.button{display:inline-block;background:#195a43;color:white;padding:10px 16px;border-radius:7px;text-decoration:none;font-weight:650}.button.alt{background:#e4ede7;color:#164a33}h2{font-size:1.35rem;margin:0 0 12px}h3{font-size:1rem;margin:18px 0 8px}.filters{display:flex;flex-wrap:wrap;gap:12px;padding:14px;background:#f4f7f4;border-radius:8px;align-items:end;margin:12px 0}.filters label{display:flex;flex-direction:column;font-size:13px;font-weight:600;gap:4px}.filters input,.filters select{padding:8px;border:1px solid #a5b9ac;border-radius:5px;max-width:170px;background:white;color:#172c22}.filters button{padding:9px 14px;border-radius:6px;border:0;background:#1b6047;color:white;font-weight:600}details{margin:8px 0;padding:9px;border:1px solid #dce5df;border-radius:7px}summary{cursor:pointer;font-weight:600}footer{color:#536860;font-size:12px;text-align:center;margin:26px 0}ul{padding-left:23px}@media(max-width:560px){.wrap{padding:12px}header{padding:16px}.panel{padding:13px}.nav a{padding:7px 10px;font-size:13px}.grid{grid-template-columns:repeat(2,minmax(0,1fr))}.metric{padding:11px}.filters label{width:calc(50% - 6px)}.filters input,.filters select{max-width:100%}}@media(max-width:340px){.grid{grid-template-columns:1fr}}"""

def shell(body,title="Approved strategies",tab=None,fixture=False):
    nav=""
    if fixture:
        nav='<nav class="nav" aria-label="Fixture dashboard sections">'+''.join(
            f'<a href="/fixture?tab={k}"'+(' aria-current="page"' if k==tab else '')+f'>{e(label)}</a>' for k,label in TABS)+'</nav>'
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>Monstera Trader · {e(title)}</title><style>{CSS}</style></head><body><a class="skip" href="#main">Skip to content</a>'
            '<header><p>MONSTERA / PRIVATE LOCAL TRADER</p><h1>Trader control desk</h1><div class="banner">'
            f'<span class="pill">{ "FICTIONAL FIXTURE · READ ONLY" if fixture else "NOT READY · APPROVED ONLY" }</span>'
            '<span class="pill safe">Live trading disabled</span></div></header><main class="wrap" id="main">'
            +('<div class="notice"><strong>Fictional records only.</strong> Values are abstract test units, not actual money, holdings, market prices or recommendations. <a href="/">Return to approved-only view</a>.</div>' if fixture else '')
            +nav+body+'<footer>Private loopback viewer · No actual orders, approvals, external feeds or mobile notifications · Refresh reads committed state only.</footer></main></body></html>')

def approved(typed=False):
    return shell('<section class="panel"><h2>Approved strategies</h2><div class="grid">'+card("Approved strategies","0","No operational strategy is eligible")+card("Live actions","0","No real recommendations or order access")+card("Broker connection","Disabled","No authenticated market access")+
        '</div><p class="empty">No approved portfolio, strategy, or actionable signal is available. Nothing fictional is displayed on this approved-only page.</p>'
        '<p>Open the separate test workspace to inspect verified software fixture records. It does not enable trading.</p><div class="actions"><a class="button" href="/fixture?tab=overview">Open fictional workspace</a>'+('<a class="button" href="/fixture-typed-history">Open pinned typed fictional history</a>' if typed else '')+'</div></section>')

def page(title,body):
    return f'<section class="panel"><h2>{e(title)}</h2>{body}</section>'

def parse_filter(query):
    if len(query)>MAX_QUERY:raise ValueError("query too long")
    params=parse_qs(query,keep_blank_values=True,strict_parsing=True,max_num_fields=7) if query else {}
    allowed={"tab","symbol","strategy","horizon","status","from_tick","to_tick"}
    if set(params)-allowed or any(len(v)!=1 for v in params.values()):raise ValueError("invalid filter")
    f={k:v[0] for k,v in params.items()}
    tab=f.pop("tab","overview")
    if tab not in TAB_NAMES:raise ValueError("unknown tab")
    for k,v in f.items():
        if not v:continue
        if k in ("symbol","strategy"):ident(v)
        elif k=="horizon" and v not in HORIZONS:raise ValueError("unknown horizon")
        elif k=="status" and v not in ACTION_STATUSES:raise ValueError("unknown status")
        elif k in ("from_tick","to_tick") and (not v.isascii() or not v.isdigit() or len(v)>12):raise ValueError("invalid fixture time")
    if f.get("from_tick") and f.get("to_tick") and int(f["from_tick"])>int(f["to_tick"]):raise ValueError("invalid time interval")
    supported={"actions":{"symbol","strategy","horizon","status","from_tick","to_tick"},
        "history":{"symbol","strategy","horizon","from_tick","to_tick"},
        "portfolio":{"symbol","strategy","horizon"},"mis":{"strategy","horizon"}}
    if set(f)-supported.get(tab,set()):raise ValueError("filters not supported on this tab")
    return tab,f

def filter_form(tab,f):
    def select(key,values):
        return f'<label>{e(key.title())}<select name="{e(key)}"><option value="">All</option>'+''.join(
            f'<option value="{e(v)}"'+(' selected' if f.get(key)==v else '')+f'>{e(v)}</option>' for v in values)+'</select></label>'
    def field(k,label,typ="text"):
        return f'<label>{label}<input type="{typ}" name="{e(k)}" value="{e(f.get(k,""))}" maxlength="48"></label>'
    return ('<form class="filters" method="get" action="/fixture"><input type="hidden" name="tab" value="'+e(tab)+'">'
             +(field("symbol","Fictional symbol") if tab!="mis" else "")+field("strategy","Strategy")+select("horizon",HORIZONS)
            +(select("status",ACTION_STATUSES) if tab=="actions" else "")+
            (field("from_tick","From fixture tick","number")+field("to_tick","To fixture tick","number") if tab in ("actions","history") else "")+
            '<button type="submit">Apply filters</button><a href="/fixture?tab='+e(tab)+'">Clear</a></form>')

def match(f,symbol,strategy,horizon,tick,status=None):
    return (not f.get("symbol") or f["symbol"]==symbol) and (not f.get("strategy") or f["strategy"]==strategy) and         (not f.get("horizon") or f["horizon"]==horizon) and (not f.get("status") or f["status"]==status) and         (not f.get("from_tick") or int(f["from_tick"])<=tick) and (not f.get("to_tick") or tick<=int(f["to_tick"]))

def render(data,tab,f):
    if data["availability"]!="verified":
        message="Required fixture journals are missing." if data["availability"]=="missing" else "The fixture records could not be verified. No portfolio values are shown."
        body=page("Workspace unavailable",f'<p class="empty">{e(message)}</p>'+
            listing(data.get("missing",[]))+'<p>Viewing never creates a ledger. Run the documented fixture initialization separately, or restore a verified fictional backup.</p>')
        return shell(body,TAB_NAMES[tab],tab,True)
    s=data["status"];a=s["accounting"];p=data["profile"];r=data["risk"];h=s["scale"]
    if tab=="overview":
        body='<div class="grid">'+card("Marked NAV",money(a["nav"]),"Recorded purchase-price fixture marks")+card("Cash",money(a["cash"]),"Designated pool")+card("Realized result",money(a["realized"]),"Fixture only")+card("Unrealized result",money(a["unrealized"]),"After recorded opening fees")+card("Confirmed fictional fills",len(s["confirmed_fictional_fills"]))+card("Risk gate","Blocked" if s["fixture_new_risk_blocked"] else "Fixture clear","Real risk always disabled")+'</div>'
        cash_share=max(D(0),min(D(100),a["cash"]/a["nav"]*100))
        cash_pct=f"{cash_share:.2f}"
        body+=page("Capital composition",f'<div class="composition" role="img" aria-label="Cash {cash_pct} percent, holdings {100-D(cash_pct):.2f} percent"><span class="cash" style="width:{cash_pct}%"></span><span class="held" style="width:{100-D(cash_pct):.2f}%"></span></div><p>Cash {cash_pct}% · Designated holdings {100-D(cash_pct):.2f}% of fixture NAV.</p>')
        body+=page("Risk and review status",listing(s["fixture_gate_reasons"])+f'<p>Crisis: {e(s["crisis"].phase)} · Recorded events: {s["event_count"]} · Profile: {e(p["option"] if p else "None")}</p>')
        body+=page("Workspace records",table(("Record type","Count"),[("Model actions",len(s["model_actions"])),("Strategy packages (not approved)",len(data["catalog"])),("Scale plans",len(h["plans"])),("Allocation reports",len(s["allocation_reports"])),("Unresolved exceptions",len(s["exceptions"]))]))
    elif tab=="portfolio":
        body=page("Designated fictional holdings",f'<p>Full-pool cash {money(a["cash"])} · NAV {money(a["nav"])}. Marks use purchase-price fixture values, not current quotes.</p>'+filter_form(tab,f)+
            table(("Lot","Symbol","Strategy","Version","Horizon","Quantity","Cost basis","Marked value","Unrealized"),
            ((x["lot_id"],x["symbol"],x["strategy"],x["version"],x["horizon"],x["quantity"],money(x["basis"]),money(x["mark"]),money(x["unrealized"])) for x in a["holdings"] if match(f,x["symbol"],x["strategy"],x["horizon"],0))))
        if r:
            for dim,rows in r["exposures"].items():
                body+=page(f"Full-pool {dim.title()} exposure",table(("Group","Marked units","Share of NAV"),((k,money(v),percent(v/r["designated_nav"])) for k,v in rows.items())))
    elif tab=="strategies":
        body=page("Operational catalog: no approved strategies",'<p class="empty">No actual strategy is eligible. All packages and review decisions below are fictional.</p>'+
            table(("Profile","Horizon","Strategy descriptor","Version","Package digest","Expires"),((x["profile"],x["horizon"],x["strategy_id"],x["version"],short(x["package_sha256"]),x["expires"]) for x in data["catalog"])))
        body+=page("Recorded validation decisions",table(("Package digest","Version","As of","Decision","Reasons"),((short(x["package_sha256"]),x["version"],x["as_of"],x["decision"],", ".join(x["reasons"])) for x in data["catalog_reviews"])))
    elif tab=="risk":
        body=page("Risk profile · fictional selection",'<p>Options: '+e(", ".join(OPTIONS))+". Default requires actual validated evidence; unavailable. No real approval or switch controls.</p>"+
            table(("Version","Option","Digest","Selected fixture"),((x["version"],x["option"],short(x["profile_sha256"]),"Selected" if x["selected"] else "History") for x in data["profile_history"])))
        if p:
            body+=page("Selected fixture constraints",f'<p>Appetite {e(p["assessment"]["appetite"])} / 4 · Capacity {e(p["assessment"]["capacity"])} / 4. Not an actual suitability assessment.</p>'+
                table(("Limit","Value"),((k,v if isinstance(v,int) else percent(v)) for k,v in p["limits"].items())))
        if r:
            body+=page("Exposure and drawdown gates",f'<p>Drawdown {percent(r["drawdown"])} · Band {e(r["drawdown_band"])} · Open risk {money(r["open_risk"])} · Cash gap {money(r["cash_gap"])}.</p>'+
                table(("Constraint","Key","Excess units"),((x["kind"],x["key"],money(x["excess"])) for x in r["breaches"])))
        body+=page("Independent crisis protection",f'<p>Phase {e(s["crisis"].phase)} · Last fixture observation {e(s["crisis"].at)} · Fixture clock {e(s["at"])}</p>'+listing(s["fixture_gate_reasons"]))
    elif tab=="allocation":
        body=page("Recorded scaling plans",table(("Plan","Strategy","Template","Stage","Consumed in stage","Target units","Review status"),
            ((x["plan"].ref,x["plan"].strategy,x["plan"].template,x["state"].stage,money(x["state"].consumed),money(x["plan"].total),"Retired" if x["retired"] else "Review required" if x["review_required"] else "Fixture") for x in h["plans"])))
        body+=page("Linked fixture action reservations",table(("Action","Plan digest","Stage","Reserved","Consumed","State"),((k,short(v["plan_sha256"]),v["stage"],money(v["reserved"]),money(v["consumed"]),"Closed" if v["closed"] else "Open") for k,v in h["links"].items())))
        for x in s["allocation_reports"][:MAX_ROWS]:
            z=x["report"]
            body+=page(f'Allocation {z["policy"]["mode"]} · {short(x["sha256"])}',
                f'<p>Gross fixture allocation {money(z["gross_increase"])} · conservative fee reserve {money(z["conservative_fee_reserve"])} · no assumed fills or sale funding.</p>'+
                table(("Candidate","Strategy","Horizon","Requested","Allocated","Unallocated","Constraint"),((v["ref"],v["strategy"],v["horizon"],money(v["requested"]),money(v["allocated_fixture"]),money(v["unallocated"]),", ".join(v["reasons"])) for v in z["candidates"]))+
                '<h3>Recorded conflict offsets</h3>'+table(("Increase reference","Reduction reference","Symbol","Offset units"),((v["increase_ref"],v["reduce_ref"],v["symbol"],money(v["offset"])) for v in z["central"]["conflicts"])))
        if not s["allocation_reports"]:body+=page("Allocation reports",'<p class="empty">No recorded reports.</p>')
    elif tab=="actions":
        rows=[]
        for x in s["model_actions"]:
            q=x["action"];i=q.intent
            if match(f,i.symbol,i.strategy,i.horizon,q.created_at,x["status"]):
                rows.append((q.ref,i.symbol,i.strategy,i.version,i.horizon,i.direction,q.quantity,x["confirmed_quantity"],q.created_at,i.expires,x["status"]))
        body=page("Historical model actions",'<p>Not actionable. Expired records remain historical; no approval or execution controls.</p>'+filter_form(tab,f)+table(
            ("Action","Symbol","Strategy","Version","Horizon","Direction","Proposed units","Confirmed units","Created tick","Expiry tick","Status"),rows))
    elif tab=="reconcile":
        body=page("Unresolved reconciliation exceptions",table(("Exception","Kind","Fill"),((short(k),v["kind"],v["fill_ref"]) for k,v in s["exceptions"].items())))
        body+=page("Immutable review and correction history",table(("Event","Kind","Reference","Reason","Fixture tick"),((x["seq"],x["kind"],x["event"].get("reference","—"),x["event"].get("reason","—"),x["event"]["at"]) for x in s["review_history"])))
        body+=page("Voided fixture fills",listing(s["voided"]))
    elif tab=="history":
        def matching_history():
            for x in s["confirmed_fictional_fills"]:
                q=x["fill"]
                if match(f,q.symbol,q.strategy,q.horizon,q.executed_at):
                    yield (q.ref,x["action_ref"],q.symbol,q.strategy,q.version,q.horizon,q.direction,q.quantity,money(q.price),money(q.fees),q.executed_at)
        body=page("Confirmed fictional fill evidence",'<p>Explicit recorded synthetic evidence only. No live or actual tradebook.</p><p><a href="/fixture-index">Open verified indexed history</a> (requires an explicitly built derived cache).</p>'+filter_form(tab,f)+table(
            ("Fill","Action","Symbol","Strategy","Version","Horizon","Direction","Quantity","Price units","Fees","Execution tick"),matching_history()))
    elif tab=="mis":
        body='<div class="grid">'+card("NAV",money(a["nav"]))+card("Realized result",money(a["realized"]))+card("Unrealized result",money(a["unrealized"]))+card("Recorded fees",money(a["fees"]))+'</div>'
        body+=page("Version / horizon attribution",'<p>Filters apply only to attribution rows; summary cards are full-pool totals.</p>'+filter_form(tab,f)+table(("Strategy version / horizon","Realized","Unrealized","Recorded fees"),((k,money(v["realized"]),money(v.get("unrealized",0)),money(v["fees"])) for k,v in a["attribution"].items() if match(f,"",k.split(":")[0],k.split(":")[-1],0)))+'<p>Attribution is derived from confirmed fixture fills. There are no actual tax computations, expected returns or real strategy performance.</p>')
        body+=page("Action lifecycle counts",table(("Status","Recorded count"),((k,sum(x["status"]==k for x in s["model_actions"])) for k in ACTION_STATUSES if any(x["status"]==k for x in s["model_actions"]))))
    else:
        b=data["backup"]
        body=page("Local system health",table(("Component","Status"),[("Fixture journal replay","Verified"),("Selected fixture profile","Selected" if p else "Missing"),("Actual broker connection","Disabled"),("Actual strategy approvals","None"),("Mobile alerts","Not enabled or verified"),("Cloud execution / Windows","Not verified"),("Journal freshness","Fixture clock only; not live")]))
        body+=page("Encrypted backup status",f'<p>{e(b["status"])}</p>'+(
            f'<p>Verified during this local session: {e(b["verified_at"])} · Archive created {e(b["created_at"])} · Daily freshness (IST): {e(b["freshness"])} · Current journal heads match archive: {"Yes" if b["matches_viewed_journal_heads"] else "No"}</p>' if b["status"]=="verified" else '<p>No current verified backup is asserted. Verification requires explicit local archive and recovery secret on launch.</p>'))
        body+=page("Journal integrity",table(("Fixture journal","Head digest"),((k,short(v)) for k,v in data["heads"].items())))
        body+=page("Broker connection and setup",'<p class="empty">Broker wizard, owner authentication, actual data rights, actionable alerts and Windows installation remain gated. No connection attempts or credential prompts occur in this read-only viewer.</p>')
    return shell(body,TAB_NAMES[tab],tab,True)

def indexed_history(projection,query):
    """Verified optional read-only history route. Never builds a cache on GET."""
    if len(query)>MAX_QUERY:raise ValueError("query too long")
    f=parse_qs(query,keep_blank_values=False,strict_parsing=True,max_num_fields=4) if query else {}
    if set(f)-{"symbol","strategy","horizon","cursor"} or any(len(v)!=1 for v in f.values()):raise ValueError("invalid index filter")
    params={k:v[0] for k,v in f.items()}
    cursor=json.loads(params.pop("cursor")) if "cursor" in params else None
    # Maintain normal viewer's all-journal verification and fail-closed cap.
    data=projection.snapshot()
    if data.get("availability")!="verified":raise ValueError("source unavailable")
    ledger=Ledger(projection.root);path=projection.root/"fixture-confirmed-history.sqlite3"
    with verified(ledger,path) as h:
        if h.head!=data["status"]["journal_head"]:raise ValueError("source advanced during capture")
        result=h.page(cursor=cursor,**params)
    rows=((x["fill"].ref,x["fill"].action_ref or "—",x["action_ref"],x["fill"].symbol,x["fill"].strategy,x["fill"].horizon.value,
           x["fill"].direction,x["fill"].quantity,money(x["fill"].price),money(x["fill"].fees),x["fill"].executed_at)
          for x in result["entries"])
    next_link=('<p><a class="button" href="/fixture-index?'+e(urlencode({**params,"cursor":json.dumps(result["next_cursor"],separators=(",",":"))}))+'">Next page</a></p>' if result["next_cursor"] else "")
    form='<form class="filters" method="get" action="/fixture-index">'+''.join(f'<label>{e(k.title())}<input name="{e(k)}" value="{e(params.get(k,""))}" maxlength="48"></label>' for k in ("symbol","strategy","horizon"))+'<button type="submit">Apply filters</button></form>'
    body=page("Verified indexed fictional fill history",'<p>Source head '+e(short(result["source_head"]))+' · Matching confirmed fills: '+e(result["matching_count"])+' · Read-only derived cache; real data and orders disabled.</p>'+form+
        table(("Fill","Original action ref","Effective action ref","Symbol","Strategy","Horizon","Direction","Quantity","Price units","Fees","Execution tick"),rows)+next_link)
    return shell(body,"Indexed history","history",True)


class TypedHistoryProjection:
    """Explicit pinned fictional view. One worker owns its SQLite connections;
    HTTP threads never share a connection or cached source state directly.
    Every page still checks the exact locked independent authority and journal.
    A source failure discards the cache, not the pinned receipt.
    """
    def __init__(self,journal,authority,expected_receipt):
        self.journal=no_symlink(journal);self.authority=no_symlink(authority)
        self._receipt=_receipt(expected_receipt)
        self._worker=ThreadPoolExecutor(max_workers=1,thread_name_prefix="typed-history")
        self._gate=Lock();self._closed=False
        self._store=None;self._ledger=None;self._index=None;self._identity=None

    def _source_identity(self):
        result=[]
        for p in (self.journal,self.authority):
            no_symlink(p)
            if not p.is_file():raise ValueError("missing named typed history source")
            st=p.stat();result.append((st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns))
        if result[0][:2]==result[1][:2]:raise ValueError("distinct typed history files required")
        return tuple(result)

    def _release(self):
        if self._index is not None:self._index.close()
        if self._store is not None:self._store.close()
        self._index=None;self._store=None;self._ledger=None

    def _page(self,params):
        try:
            identity=self._source_identity()
            if self._identity is None:self._identity=identity
            if identity!=self._identity:
                if any(a[:2]!=b[:2] for a,b in zip(identity,self._identity)):
                    raise ValueError("typed history source path replaced; explicit reopen required")
                raise ValueError("stale typed history source modified; explicit reopen required")
            if self._store is None:
                self._store=TypedReceiptStore(self.journal,self.authority)
                self._ledger=TypedRiskFixtureLedger(self._store,expected_receipt=self._receipt)
                self._index=TypedHistoryIndex()
            result=self._ledger._indexed_history_page(self._index,**params)
            if self._source_identity()!=identity:raise ValueError("typed history source replaced during read")
            return result
        except (ValueError,KeyError,TypeError,OSError,ArithmeticError,sqlite3.Error,RuntimeError):
            # Never reuse a cache following an unverifiable source or query.
            # The pinned identity persists, even if a later request follows.
            self._release();raise

    def page(self,**params):
        # Serialize submissions to bound the worker queue as well as preserve
        # SQLite's thread affinity. Existing HTTP origin/session checks apply.
        with self._gate:
            if self._closed:raise ValueError("typed history viewer is closed")
            return self._worker.submit(self._page,params).result()

    def close(self):
        with self._gate:
            if self._closed:return
            self._closed=True
            try:self._worker.submit(self._release).result()
            finally:self._worker.shutdown(wait=True)

def typed_history(projection,query):
    q=parse_qs(query,keep_blank_values=True,max_num_fields=5)
    if any(k not in ("symbol","strategy","horizon","cursor","limit") or len(v)!=1 for k,v in q.items()):
        raise ValueError("invalid typed history query")
    raw={k:v[0] for k,v in q.items() if v[0]}
    cursor=json.loads(raw["cursor"]) if "cursor" in raw else None
    params={k:raw[k] for k in ("symbol","strategy") if k in raw}
    if "horizon" in raw:params["horizon"]=Horizon(raw["horizon"])
    if "limit" in raw:params["limit"]=int(raw["limit"])
    result=projection.page(cursor=cursor,**params)
    rows=((r["fill"]["ref"],r["raw_action_ref"] or "—",r["effective_action_ref"],r["fill"]["symbol"],r["fill"]["strategy"],r["fill"]["horizon"],r["fill"]["direction"],r["fill"]["quantity"],money(r["fill"]["price"]),money(r["fill"]["fees"]),r["fill"]["executed_at"]) for r in result["rows"])
    form='<form class="filters" method="get" action="/fixture-typed-history">'+''.join(f'<label>{e(k.title())}<input name="{e(k)}" value="{e(raw.get(k,""))}" maxlength="48"></label>' for k in ("symbol","strategy","horizon"))+'<button type="submit">Apply filters</button></form>'
    next_params={k:raw[k] for k in ("symbol","strategy","horizon","limit") if k in raw}
    next_link=('<p><a class="button" href="/fixture-typed-history?'+e(urlencode({**next_params,"cursor":json.dumps(result["next_cursor"],separators=(",",":"))}))+'">Next page</a></p>' if result["next_cursor"] else "")
    body=page("Verified typed fictional fill history",'<p>Exact pinned receipt · Matching confirmed fills: '+e(result["total"])+' · Read-only synthetic evidence. Exact source verification per request; session-local indexed pages, no actual data, live orders or production readiness.</p>'+form+
        table(("Fill","Original action ref","Effective action ref","Symbol","Strategy","Horizon","Direction","Quantity","Price units","Fees","Execution tick"),rows)+next_link)
    return shell(body,"Typed history","history",True)

class TraderHandler(BaseHTTPRequestHandler):
    protocol_version="HTTP/1.0"
    def log_message(self,*args):pass
    def send(self,status,body,ctype="text/html; charset=utf-8",extra=None):
        raw=body.encode()
        if len(raw)>MAX_RESPONSE:status=503;raw=b"View exceeds bounded response; use narrower filters."
        self.send_response(status)
        for k,v in {"Content-Type":ctype,"Content-Length":str(len(raw)),"Cache-Control":"no-store",
            "X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer","X-Frame-Options":"DENY",
            "Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
            **(extra or {})}.items():self.send_header(k,v)
        self.end_headers();self.wfile.write(raw)
    def allowed(self):
        return (self.headers.get_all("Host")==[self.server.expected_host] and
            (self.headers.get_all("Origin") in (None,["http://"+self.server.expected_host])) and
            self.headers.get("Sec-Fetch-Site","none") in ("none","same-origin"))
    def do_GET(self):
        if not self.allowed():return self.send(403,"Private loopback origin required.","text/plain")
        if len(self.path)>MAX_QUERY+20:return self.send(414,"Request too long.","text/plain")
        if secrets.compare_digest(self.path.encode(),("/?key="+self.server.session).encode()):
            return self.send(303,"","text/plain",{"Location":"/","Set-Cookie":"monstera_trader="+self.server.session+"; HttpOnly; SameSite=Strict; Path=/"})
        try:
            cookies=SimpleCookie(self.headers.get("Cookie",""))
            authorized="monstera_trader" in cookies and secrets.compare_digest(cookies["monstera_trader"].value,self.server.session)
        except Exception:authorized=False
        if not authorized:return self.send(401,"Open the private Trader launch URL.","text/plain")
        if self.path=="/":return self.send(200,approved(self.server.typed_history is not None))
        path=urlsplit(self.path)
        if path.path not in ("/fixture","/fixture-index","/fixture-typed-history") or path.scheme or path.netloc or path.fragment:return self.send(404,"Unknown read-only route.","text/plain")
        if path.path=="/fixture-typed-history":
            if self.server.typed_history is None:return self.send(404,"Explicit typed fictional history not configured.","text/plain")
            try:html=typed_history(self.server.typed_history,path.query)
            except (ValueError,KeyError,TypeError,OSError,ArithmeticError,sqlite3.Error,RuntimeError):
                html=shell(page("Typed history unavailable","<p>Missing, stale, corrupt or invalid pinned fictional receipt or query. No evidence shown.</p>"),"Typed history","history",True)
            return self.send(200,html)
        if path.path=="/fixture-index":
            try:html=indexed_history(self.server.projection,path.query)
            except (ValueError,KeyError,TypeError,OSError,ArithmeticError,sqlite3.Error,RuntimeError):
                html=shell(page("Indexed history unavailable","<p>No verified and current derived history cache is available. Return to the fictional workspace or explicitly rebuild the cache.</p>"),"Indexed history","history",True)
            return self.send(200,html)
        try:tab,f=parse_filter(path.query)
        except ValueError:return self.send(400,"Invalid fixture filter.","text/plain")
        try:page_html=render(self.server.projection.snapshot(),tab,f)
        except (ValueError,KeyError,TypeError,ArithmeticError):page_html=render({"availability":"unavailable"},tab,{})
        return self.send(200,page_html)
    def do_POST(self):return self.send(405,"Read-only Trader viewer.","text/plain")
    do_PUT=do_PATCH=do_DELETE=do_OPTIONS=do_HEAD=do_POST

class TraderServer(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,root,port=8790,backup=None,typed_history=None):
        self.projection=TraderProjection(root,backup);self.session=secrets.token_urlsafe(32)
        if typed_history is not None and type(typed_history) is not TypedHistoryProjection:raise ValueError("explicit typed fixture projection required")
        self.typed_history=typed_history
        super().__init__(("127.0.0.1",port),TraderHandler)
        self.expected_host=f"127.0.0.1:{self.server_port}"
    def server_close(self):
        try:super().server_close()
        finally:
            if self.typed_history is not None:self.typed_history.close()
    @property
    def launch_url(self):return "http://"+self.expected_host+"/?key="+self.session

def serve(root,port=8790,open_browser=False,backup=None,typed_history=None):
    with TraderServer(root,port,backup,typed_history) as server:
        if open_browser:webbrowser.open(server.launch_url)
        else:print(server.launch_url,flush=True)
        server.serve_forever()
