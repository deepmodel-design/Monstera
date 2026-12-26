"""Authenticated rolling backup of allowlisted fictional journal event streams.

No raw database pages, real data, credentials, network or automatic activation.
The optional cryptography dependency is mandatory for this feature; no fallback.
"""
from pathlib import Path
from contextlib import contextmanager
from datetime import datetime,timezone,timedelta
import hashlib,json,os,re,secrets,sqlite3,tempfile,time
from .contracts import canonical,digest
from . import __version__
from .journal import Journal,GENESIS
from .trader_risk import ProfileRegistry,ident
from .strategy_catalog import Catalog
from .reconciliation import Ledger

MODE="FICTIONAL_BACKUP"
NAME="monstera-fixture-latest.mfb"
MAGIC=b"MONSTERA-FIXTURE-BACKUP\x01"
SCHEMA=1
CONTRACT="monstera-fixture-recovery-v1"
INDIA_TZ=timezone(timedelta(hours=5,minutes=30),"IST")
MAX_BYTES=64*1024*1024
MAX_EVENTS=100000
MAX_PAYLOAD=1024*1024
ALLOWLIST={
    "catalog/fixture-strategy-catalog.sqlite3":"catalog",
    "profiles/fictional-trader-profile.sqlite3":"profile",
    "fixture-reconciliation.sqlite3":"reconciliation",
}
# Reconciliation source reports are nested, so reject foreign keys/strings
# beyond their typed replay validation. This is not a generic secret detector.
KEYS=set("""at mode opening source source_sha256 intents prices actions crisis previous_crisis_sha256 observation integration kind
plan plan_sha256 action_ref reference reason status ref fill exception decision fill_ref
original_intent conditions preview_sha256 report report_sha256 candidates reductions scale_specs
symbol strategy version horizon direction quantity quote created_at intent adv sector group value risk
profile_sha256 strategy_sha256 observation_sha256 expires lot_id protective price fees executed_at
pool_sha256 complete reconciled broad_loss volatility_multiple liquidity_fraction phase calm_count review_refs
actual_data live_approved real_approved_strategies real_risk_increase_allowed orders forced_liquidation
intents_sha256 observation_issues baseline accepted_fixture_intents conflicts rejections protective_exit_policy allocation_or_fill_created
gross unmatched increase_ref reduce_ref offset reasons reduction_capacity
designated_nav cash unrelated_value unique_stocks exposures stock open_risk drawdown drawdown_band cash_gap breaches
fixture_increase_blocked excesses_are_not_additive key excess liquidity position_count cash_floor
actual_allocation_created fills policy policy_sha256 input_sha256 gross_increase gross_reduction_requested conservative_fee_reserve
available_purchase_budget scale_millionths central central_inputs fee_rate cycle_budget_fraction
requested weight weighted_cap allocated_fixture unallocated opportunity regime_fit thesis_valid market_ok trigger_met
price_relation profit_positive loss_recovery template total""".split())
VALUES=set("""FICTIONAL_RECONCILIATION FICTIONAL_CENTRAL_RISK FICTIONAL_TRADER_RISK FICTIONAL_ALLOCATION
scale allocation scaled_allocation increase reduce intraday swing short_term long_term normal paused review restricted
warning pause retain_existing_reviewed_rules equal_weight risk_based opportunity_based regime_aware up flat down not_applicable
single fixed conditional staged_exit profit_booking trailing_exit accepted skipped expired missed match dismiss
stock sector group strategy horizon version liquidity position_count cash_floor open_risk unique_stocks aggregate cash
unsafe_observation no_selected_fixture_profile profile_reference_mismatch unknown_fixture_strategy_version
observation_reference_mismatch expired_or_invalid_intent conflicting_stock_classification unowned_or_wrongly_attributed_lot
crisis_veto existing_portfolio_breach trade_risk_limit aggregate_reduction_exceeds_held_value protective_reduction_priority
aggregate_trade_risk_limit insufficient_uncommitted_cash restricted_recovery_budget fixture_capacity_limit aggregate_portfolio_veto
stale_or_future_observation pool_digest_mismatch incomplete_observation unreconciled_pool replayed_observation market_stress
drawdown_risk_pause recovery_not_calm recovery_review_required weighted_or_risk_capacity""".split())
HEX=re.compile(r"[a-f0-9]{64}")
FID=re.compile(r"FIXTURE_[A-Z0-9_]{1,40}(?::v[1-9][0-9]{0,3})?")
NUM=re.compile(r"-?\d{1,30}(?:\.\d{1,30})?(?:[eE][+-]?\d{1,3})?")
SCHEMA_SQL={
 "journal":"CREATE TABLE journal(seq INTEGER PRIMARY KEY, ts TEXT NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL, prev TEXT NOT NULL, hash TEXT NOT NULL UNIQUE)",
 "journal_no_update":"CREATE TRIGGER journal_no_update BEFORE UPDATE ON journal BEGIN SELECT RAISE(ABORT, 'append only'); END",
 "journal_no_delete":"CREATE TRIGGER journal_no_delete BEFORE DELETE ON journal BEGIN SELECT RAISE(ABORT, 'append only'); END",
}

def exact(p,keys):
    if type(p) is not dict or set(p)!=set(keys):raise ValueError("exact backup schema required")

def strict_json(s):
    def pairs(items):
        out={}
        for k,v in items:
            if k in out:raise ValueError("duplicate JSON key")
            out[k]=v
        return out
    def invalid(_):raise ValueError("nonfinite JSON")
    return json.loads(s,object_pairs_hook=pairs,parse_constant=invalid)

def utc_stamp(s):
    if not isinstance(s,str) or len(s)>40:raise ValueError("invalid UTC timestamp")
    try:t=datetime.fromisoformat(s)
    except ValueError:raise ValueError("invalid UTC timestamp") from None
    if t.utcoffset()!=timezone.utc.utcoffset(t):raise ValueError("UTC timestamp required")

def bounded_fixture_tree(x,depth=0):
    if depth>20:raise ValueError("fixture report nesting limit")
    if isinstance(x,dict):
        for k,v in x.items():
            if k not in KEYS and k not in VALUES and not FID.fullmatch(k):
                raise ValueError("foreign reconciliation report field")
            bounded_fixture_tree(v,depth+1)
    elif isinstance(x,list):
        if len(x)>10000:raise ValueError("fixture report item limit")
        for v in x:bounded_fixture_tree(v,depth+1)
    elif isinstance(x,str):
        if len(x)>100 or not (x in VALUES or FID.fullmatch(x) or HEX.fullmatch(x) or NUM.fullmatch(x)):
            raise ValueError("foreign reconciliation report value")
    elif type(x) is int:
        if abs(x)>10**15:raise ValueError("fixture numeric limit")
    elif x is not None and type(x) is not bool:raise ValueError("unsupported fixture value")

def no_symlink(path):
    path=Path(path).absolute()
    if '..' in path.parts:raise ValueError('parent traversal not permitted')
    for p in (path,*path.parents):
        if p.is_symlink():raise ValueError("symlink path not permitted")
    return path

def src_path(root,rel):
    p=no_symlink(root/rel)
    if not p.is_file() or p.stat().st_size>MAX_BYTES:raise ValueError("missing or oversized fixture journal")
    return p

@contextmanager
def read_db(path):
    db=sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)
    try:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN")
        if db.execute("PRAGMA quick_check").fetchall()!=[("ok",)]:raise ValueError("SQLite integrity failure")
        schema=dict(db.execute("SELECT name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"))
        if schema!=SCHEMA_SQL:raise ValueError("unexpected fixture SQLite schema")
        yield db
    finally:db.close()

def capture_entries(path):
    with read_db(path) as db:
        data=[];total=0
        cur=db.execute("SELECT seq,ts,kind,payload,prev,hash FROM journal ORDER BY seq")
        for row in cur:
            size=len(row[3].encode());total+=size
            if len(data)>=MAX_EVENTS or size>MAX_PAYLOAD or total>MAX_BYTES:raise ValueError("fixture journal bound exceeded")
            data.append(list(row))
        return data

def head(path):
    with read_db(path) as db:
        row=db.execute("SELECT seq,hash FROM journal ORDER BY seq DESC LIMIT 1").fetchone()
        return tuple(row) if row else (0,GENESIS)

def entry_manifest(events):
    if not isinstance(events,list) or not 0<len(events)<=MAX_EVENTS:raise ValueError("nonempty bounded journal required")
    if not isinstance(events[-1],list) or len(events[-1])!=6:raise ValueError("invalid journal tail")
    return {"event_count":len(events),"head":events[-1][5],"events_sha256":digest(events),"events":events}

def validate_entries(events,mode):
    previous=GENESIS
    for n,row in enumerate(events,1):
        if not isinstance(row,list) or len(row)!=6:raise ValueError("exact journal row required")
        seq,ts,kind,payload,prev,h=row
        if type(seq) is not int or seq!=n or prev!=previous or not isinstance(h,str) or not HEX.fullmatch(h):
            raise ValueError("journal sequence or hash invalid")
        utc_stamp(ts)
        if not isinstance(kind,str) or len(kind)>40 or not isinstance(payload,str) or len(payload.encode())>MAX_PAYLOAD:
            raise ValueError("journal payload bound")
        p=strict_json(payload)
        if canonical(p)!=payload or h!=Journal._hash(seq,ts,kind,payload,prev):
            raise ValueError("journal payload or chain mismatch")
        if mode=="reconciliation":bounded_fixture_tree(p)
        previous=h

def replay_entries(entries,mode,path=":memory:"):
    validate_entries(entries,mode)
    j=Journal(path)
    try:
        j.db.executemany("INSERT INTO journal VALUES(?,?,?,?,?,?)",entries);j.db.commit()
        if not j.verify():raise ValueError("reconstructed journal chain mismatch")
        if mode=="catalog":
            _,packages,lineage,reviews,_=Catalog(Path("."))._load(j)
            return {"registered":len(packages),"reviews":len(reviews),"package_refs":sorted(packages)}
        if mode=="profile":
            _,proposals,latest,active,reviews=ProfileRegistry(Path("."))._load(j)
            return {"proposals":len(proposals),"selections":len(reviews),"selected":active,"profile_refs":sorted(proposals)}
        _,s=Ledger(Path("."))._read(j);snap=s.snapshot()
        refs={a.intent.profile_sha256 for a in s.actions.values()}|{p.profile_sha256 for p in s.scale.plans.values()}
        # Check every historical source's selected profile too, including rejected cycles.
        for row in entries:
            if row[2]=="fixture_batch":
                key=strict_json(row[3])["source"]["profile_sha256"]
                if key is not None:refs.add(key)
        return {"actions":len(s.actions),"confirmed_fixture_fills":len(s.applied),"exceptions":len(s.exceptions),
                "plans":len(s.scale.plans),"allocation_reports":len(s.allocation_reports),
                "cash":snap["cash"],"nav":snap["nav"],"profile_refs":sorted(refs)}
    finally:j.close()

def verify_bundle(bundle,expected_fixture):
    ident(expected_fixture)
    exact(bundle,("schema","contract","app_version","mode","actual_data","fixture_id","created_at","journals"))
    if type(bundle["schema"]) is not int or bundle["schema"]!=SCHEMA or bundle["contract"]!=CONTRACT or bundle["app_version"]!=__version__ or bundle["mode"]!=MODE or bundle["actual_data"] is not False or bundle["fixture_id"]!=expected_fixture:
        raise ValueError("wrong fixture identity or unsupported backup schema")
    utc_stamp(bundle["created_at"]);exact(bundle["journals"],ALLOWLIST)
    result={}
    for path,mode in ALLOWLIST.items():
        m=bundle["journals"][path];exact(m,("event_count","head","events_sha256","events"))
        if type(m["event_count"]) is not int or canonical(m)!=canonical(entry_manifest(m["events"])):
            raise ValueError("journal manifest mismatch")
        result[mode]=replay_entries(m["events"],mode)
    if not set(result["reconciliation"]["profile_refs"])<=set(result["profile"]["profile_refs"]):
        raise ValueError("reconciliation references missing fixture profile history")
    return result

def capture(root,fixture_id):
    ident(fixture_id);root=no_symlink(root)
    paths={rel:src_path(root,rel) for rel in ALLOWLIST}
    entries={rel:capture_entries(path) for rel,path in paths.items()}
    # Monotonic append journals: all captured tails must still be current at
    # the end of collection. No cross-database atomic writer is assumed.
    for rel,path in paths.items():
        seq,h=head(path)
        if not entries[rel] or (seq,h)!=(entries[rel][-1][0],entries[rel][-1][5]):raise ValueError("fixture journals changed during backup; retry")
    bundle={"schema":SCHEMA,"contract":CONTRACT,"app_version":__version__,"mode":MODE,"actual_data":False,"fixture_id":fixture_id,
            "created_at":datetime.now(timezone.utc).isoformat(),"journals":{k:entry_manifest(v) for k,v in entries.items()}}
    verify_bundle(bundle,fixture_id)
    return bundle

def crypto():
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
        from cryptography.exceptions import InvalidTag
    except ImportError:raise RuntimeError("cryptography required; encrypted backup disabled") from None
    return AESGCM,Scrypt,InvalidTag

def derive(secret,salt):
    if type(secret) is not bytes or not 16<=len(secret)<=1024:raise ValueError("recovery secret must be 16–1024 bytes")
    AESGCM,Scrypt,_=crypto()
    key=Scrypt(salt=salt,length=32,n=2**17,r=8,p=1).derive(secret)
    return AESGCM(key)

def encrypt(bundle,secret):
    plain=canonical(bundle).encode()
    if len(plain)>MAX_BYTES:raise ValueError("fixture backup exceeds bound")
    salt=secrets.token_bytes(16);nonce=secrets.token_bytes(12)
    prefix=MAGIC+salt+nonce
    return prefix+derive(secret,salt).encrypt(nonce,plain,prefix)

def decrypt(blob,secret,fixture_id):
    overhead=len(MAGIC)+16+12+16
    if type(blob) is not bytes or not overhead<len(blob)<=MAX_BYTES+overhead or not blob.startswith(MAGIC):
        raise ValueError("unsupported or damaged backup header")
    _,_,InvalidTag=crypto()
    i=len(MAGIC);salt=blob[i:i+16];nonce=blob[i+16:i+28];prefix=blob[:i+28]
    try:plain=derive(secret,salt).decrypt(nonce,blob[i+28:],prefix)
    except InvalidTag:raise ValueError("wrong recovery secret or damaged backup") from None
    try:bundle=strict_json(plain)
    except (UnicodeError,ValueError,RecursionError):raise ValueError("invalid backup payload") from None
    if canonical(bundle).encode()!=plain:raise ValueError("noncanonical backup payload")
    summary=verify_bundle(bundle,fixture_id)
    return bundle,summary

def read_blob(path):
    p=no_symlink(path)
    if not p.is_file() or p.stat().st_size>MAX_BYTES+len(MAGIC)+60:raise ValueError("missing or oversized backup")
    return p.read_bytes()

def write_tree(bundle,root):
    # root must be private newly allocated staging, not user state.
    for rel,mode in ALLOWLIST.items():
        path=root/rel;path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        replay_entries(bundle["journals"][rel]["events"],mode,path)
        try:path.chmod(0o600)
        except OSError:raise
    check=read_tree(root)
    for rel in ALLOWLIST:
        if canonical(check[rel])!=canonical(bundle["journals"][rel]["events"]):raise ValueError("restored journal mismatch")
    # Exercise the actual read-only view entry points too.
    if not ProfileRegistry(root/"profiles").status()["fixture_selected"]:raise ValueError("missing fixture selected profile")
    Catalog(root/"catalog").status(True);Ledger(root).status()
    return check

def read_tree(root):
    return {rel:capture_entries(src_path(root,rel)) for rel in ALLOWLIST}

def fsync_dir(path):
    if os.name=="posix":
        fd=os.open(path,os.O_RDONLY)
        try:os.fsync(fd)
        finally:os.close(fd)

@contextmanager
def lock(directory,name):
    p=directory/name
    fd=os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    try:
        os.close(fd)
        yield
    finally:p.unlink()

def ensure_disjoint(a,b):
    if a==b or a in b.parents or b in a.parents:raise ValueError("backup source and destination must be separate")

def ensure_successor(old,new):
    for rel in ALLOWLIST:
        prev=old["journals"][rel]["events"];cur=new["journals"][rel]["events"]
        if len(cur)<len(prev) or cur[:len(prev)]!=prev:raise ValueError("backup replacement would lose or rewrite history")

def local_day(utc):
    """The configured daily boundary is India time, not the host timezone."""
    utc_stamp(utc)
    return datetime.fromisoformat(utc).astimezone(INDIA_TZ).date()

def freshness(created_at,now,heads_match):
    utc_stamp(created_at);utc_stamp(now)
    if datetime.fromisoformat(created_at)>datetime.fromisoformat(now):
        return "clock_before_archive"
    if local_day(created_at)!=local_day(now):return "daily_due"
    return "today_current" if heads_match else "today_journals_changed"

def backup(root,destination,secret,fixture_id,*,daily=False,refresh_changed=False):
    if type(daily) is not bool or type(refresh_changed) is not bool or (refresh_changed and not daily):
        raise ValueError("explicit daily refresh requires daily mode")
    root=no_symlink(root);dest=no_symlink(destination);ensure_disjoint(root,dest)
    crypto()  # fail before creating or altering destination
    if type(secret) is not bytes or not 16<=len(secret)<=1024:raise ValueError("invalid recovery secret")
    # Validate the source before creating the destination.
    bundle=capture(root,fixture_id)
    dest.mkdir(parents=True,exist_ok=True,mode=0o700)
    target=no_symlink(dest/NAME)
    with lock(dest,".monstera-fixture-backup.lock"):
        # Capture again under the same writer lock for a fresh decision.
        # No separate scheduling metadata can falsely mark a day complete.
        bundle=capture(root,fixture_id)
        previous_day=None
        decision="manual"
        if target.exists():
            old_blob=read_blob(target)
            old,old_summary=decrypt(old_blob,secret,fixture_id)
            ensure_successor(old,bundle)
            previous_day=local_day(old["created_at"])
            same_heads=all(old["journals"][k]["head"]==bundle["journals"][k]["head"] for k in ALLOWLIST)
            age=freshness(old["created_at"],bundle["created_at"],same_heads)
            if age=="clock_before_archive":raise ValueError("clock before verified archive; no replacement")
            if daily:
                if age=="today_current" or (age=="today_journals_changed" and not refresh_changed):
                    return {"mode":MODE,"actual_data":False,"verified":True,"decision":"already_current" if same_heads else "same_day_refresh_available",
                            "freshness":age,"created_at":old["created_at"],"verified_at":datetime.now(timezone.utc).isoformat(),
                            "local_day":str(previous_day),"journal_heads_match_at_capture":same_heads,"journal_heads_match":same_heads,"replaced":False,
                            "ciphertext_sha256":hashlib.sha256(old_blob).hexdigest(),"bytes":len(old_blob),
                            "journal_counts":{k:v["event_count"] for k,v in old["journals"].items()},
                            "summary":old_summary,"external_upload":False,"actual_trading_enabled":False}
                decision="daily_catch_up" if age=="daily_due" else "same_day_refresh"
        elif daily:decision="first_daily_backup"
        blob=encrypt(bundle,secret)
        checked,summary=decrypt(blob,secret,fixture_id)
        with tempfile.TemporaryDirectory(prefix="monstera-private-restore-check-") as tmp:
            write_tree(checked,Path(tmp))
        fd,name=tempfile.mkstemp(prefix=".fixture-encrypted-",dir=dest)
        try:
            with os.fdopen(fd,"wb") as f:
                f.write(blob);f.flush();os.fsync(f.fileno())
            disk,_=decrypt(read_blob(Path(name)),secret,fixture_id)
            if canonical(disk)!=canonical(bundle):raise ValueError("written backup mismatch")
            # Atomic rolling replacement only after successful decrypt + replay.
            os.replace(name,target);fsync_dir(dest)
        finally:
            if os.path.exists(name):os.unlink(name)
    return {"mode":MODE,"actual_data":False,"created_at":bundle["created_at"],"verified":True,
            "decision":decision,"replaced":True,"snapshot_freshness":"today_current_at_capture","verified_at":datetime.now(timezone.utc).isoformat(),
            "local_day":str(local_day(bundle["created_at"])),"journal_heads_match_at_capture":True,
            "ciphertext_sha256":hashlib.sha256(blob).hexdigest(),"bytes":len(blob),
            "journal_counts":{k:v["event_count"] for k,v in bundle["journals"].items()},
            "summary":summary,"external_upload":False,"actual_trading_enabled":False}

class DailySession:
    """A caller-owned foreground session, startup catch-up plus daily checks.

    The recovery secret is passed on each tick by the process, never stored
    in this state machine or in a scheduler file. No state is fabricated.
    A failure is retried on the next tick; repeated identical failure reports
    are suppressed within this session, not persisted as proof of success.
    """
    def __init__(self,root,destination,fixture_id):
        self.root=root;self.destination=destination;self.fixture_id=fixture_id
        self.checked_day=None;self.last_notice=None

    def tick(self,secret,now=None):
        now=now if now is not None else datetime.now(timezone.utc).isoformat()
        day=local_day(now)
        if day==self.checked_day:return None
        # Date rollback must never create an older archive. The writer checks
        # the actual authenticated snapshot timestamp independently under lock.
        try:
            result=backup(self.root,self.destination,secret,self.fixture_id,daily=True)
            self.checked_day=local_day(result["created_at"])
            self.last_notice=None
            return result
        except (OSError,ValueError,RuntimeError,sqlite3.Error) as exc:
            # No filesystem paths, payloads or recovery secrets in notifications.
            notice={"mode":MODE,"actual_data":False,"decision":"daily_backup_failed",
                    "error_type":type(exc).__name__,"verified":False,
                    "retry_pending":True,"external_upload":False,"actual_trading_enabled":False}
            signature=(day,type(exc).__name__)
            if signature==self.last_notice:return None
            self.last_notice=signature
            return notice

def watch_daily(root,destination,secret,fixture_id,emit):
    """Explicit manual foreground watcher; stop with Ctrl-C. No auto-start."""
    session=DailySession(root,destination,fixture_id)
    while True:
        notice=session.tick(secret)
        if notice is not None:emit(notice)
        time.sleep(60)

def preview_backup(path,secret,fixture_id):
    bundle,summary=decrypt(read_blob(path),secret,fixture_id)
    return {"mode":MODE,"actual_data":False,"fixture_id":fixture_id,"created_at":bundle["created_at"],
            "journal_counts":{k:v["event_count"] for k,v in bundle["journals"].items()},"summary":summary,
            "actual_trading_enabled":False}

def restore(path,destination,secret,fixture_id):
    path=no_symlink(path);dest=no_symlink(destination)
    if dest.exists() or dest.is_symlink():raise ValueError("restore destination must not exist")
    if not dest.parent.is_dir():raise ValueError("restore parent must already exist")
    ensure_disjoint(path,dest)
    bundle,summary=decrypt(read_blob(path),secret,fixture_id)
    with lock(dest.parent,"."+dest.name+".fixture-restore.lock"):
        if dest.exists():raise ValueError("restore destination already exists")
        # Stage and independently validate all three journals. Reserve the final
        # name with exclusive mkdir, never overwrite any existing user directory.
        with tempfile.TemporaryDirectory(prefix=".fixture-restore-stage-",dir=dest.parent) as tmp:
            stage=Path(tmp);write_tree(bundle,stage)
            marker=stage/"fixture-restore-verified.json"
            with marker.open("x",encoding="utf-8") as f:
                f.write(canonical({"mode":MODE,"fixture_id":fixture_id,"backup_created_at":bundle["created_at"],"app_version":bundle["app_version"],"verified":True}))
                f.flush();os.fsync(f.fileno())
            for rel in ALLOWLIST:
                with (stage/rel).open("rb") as f:os.fsync(f.fileno())
            for sub in ("catalog","profiles"):fsync_dir(stage/sub)
            fsync_dir(stage)
            if dest.exists() or dest.is_symlink():raise ValueError("restore destination already exists")
            if os.name=="posix":
                # Reserve the name exclusively; atomic replace only OUR empty
                # reserved directory. Never overwrite an existing directory.
                dest.mkdir(mode=0o700)
                os.replace(stage,dest)
            else:
                # Windows rename does not replace an existing destination.
                os.rename(stage,dest)
            fsync_dir(dest.parent)
    return {"mode":MODE,"actual_data":False,"verified":True,"summary":summary,"actual_trading_enabled":False}

def run_fixture(root):
    from .reconciliation import integrated_fixture
    from .strategy_catalog import run_fixture as catalog_fixture
    root=no_symlink(root)
    root.mkdir(parents=True,exist_ok=True,mode=0o700)
    # Ephemeral generated recovery secret is never persisted or returned.
    with tempfile.TemporaryDirectory(prefix="fixture-backup-demo-",dir=root) as t:
        base=Path(t);source=base/"source";dest=base/"backup";restored=base/"replacement"
        integrated_fixture(source);catalog_fixture(source/"catalog")
        secret=secrets.token_bytes(32);fixture_id="FIXTURE_BACKUP_DEMO"
        b=backup(source,dest,secret,fixture_id)
        p=preview_backup(dest/NAME,secret,fixture_id)
        r=restore(dest/NAME,restored,secret,fixture_id)
        assert canonical(Ledger(source).status())==canonical(Ledger(restored).status())
        assert canonical(ProfileRegistry(source/"profiles").status())==canonical(ProfileRegistry(restored/"profiles").status())
        assert canonical(Catalog(source/"catalog").status(True))==canonical(Catalog(restored/"catalog").status(True))
        return {"backup":b,"preview":p,"restore":r,"exact_state_match":True,
                "fixture_only":True,"persistent_demo_secret_or_backup":False}
