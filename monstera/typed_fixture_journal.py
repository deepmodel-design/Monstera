"""Review-only transactional journal for real typed fictional reconciliation events.

This is not the legacy Ledger or a live execution path. A caller retains the
receipt independently of this database. A verified prefix may be advanced only
by explicit crash recovery; an old or foreign receipt never silently opens an
advanced or rolled-back database. Full semantic replay remains mandatory on
cold open and external changes. Existing application limits are unchanged.
"""
import json, sqlite3, uuid
from datetime import datetime, timezone
from pathlib import Path
from .contracts import canonical
from .journal import GENESIS, Journal
from .reconciliation import State
from .fixture_semantic_checkpoint import state_payload
from .trader_risk import hash_ok

MODE = 'FICTIONAL_TYPED_JOURNAL_V1'
NAME = 'fictional-typed-journal.sqlite3'
SEGMENT = 4096
MAX_BATCH = 4096
MAX_BODY = 2_000_000
KINDS = frozenset(('fixture_open','fixture_clock','fixture_batch','fixture_scale_plan',
                  'fixture_scale_close','fixture_scale_retire','fixture_disposition','fixture_import',
                  'fixture_review','fixture_void'))
SCHEMA = """
CREATE TABLE meta(mode TEXT NOT NULL, identity TEXT NOT NULL);
CREATE TABLE events(seq INTEGER PRIMARY KEY, ts TEXT NOT NULL, kind TEXT NOT NULL,
                    body TEXT NOT NULL, prev TEXT NOT NULL, head TEXT NOT NULL UNIQUE);
CREATE TABLE anchors(end_seq INTEGER PRIMARY KEY, head TEXT NOT NULL UNIQUE);
CREATE TRIGGER events_no_update BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER events_no_delete BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER anchors_no_update BEFORE UPDATE ON anchors BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER anchors_no_delete BEFORE DELETE ON anchors BEGIN SELECT RAISE(ABORT,'append only'); END;
"""

def _path(path):
    p=Path(path).absolute()
    if p.name!=NAME or p.is_symlink() or any(x.is_symlink() for x in p.parents):
        raise ValueError('named fictional typed journal required')
    return p

def _receipt(r):
    if type(r) is not dict or set(r)!={'mode','identity','count','head'} or r['mode']!=MODE:
        raise ValueError('independently retained exact receipt required')
    try: identity=uuid.UUID(r['identity'])
    except (ValueError,TypeError,AttributeError) as e:raise ValueError('invalid identity') from e
    if str(identity)!=r['identity'] or type(r['count']) is not int or r['count']<0 or not hash_ok(r['head']) or (r['count']==0 and r['head']!=GENESIS):
        raise ValueError('invalid receipt')
    return dict(r)

def _body(kind,p):
    if kind not in KINDS or type(p) is not dict:raise ValueError('typed fictional reconciliation event required')
    raw=canonical(p)
    if len(raw.encode())>MAX_BODY:raise ValueError('event exceeds bounded size')
    return raw

def _verified_replay(db,receipt,state,*,recover=False):
    r=_receipt(receipt)
    if db.execute('SELECT mode,identity FROM meta').fetchall()!=[(MODE,r['identity'])]:
        raise ValueError('foreign journal identity')
    actual=set(db.execute("SELECT name,tbl_name,sql FROM sqlite_master WHERE type='trigger'"))
    expected={(f"{table}_no_{op.lower()}",table,f"CREATE TRIGGER {table}_no_{op.lower()} BEFORE {op} ON {table} BEGIN SELECT RAISE(ABORT,'append only'); END") for table in ("events","anchors") for op in ("UPDATE","DELETE")}
    if actual!=expected:
        raise ValueError('append guards missing or unexpected')
    prev=GENESIS;n=0;bound=(r['count']==0)
    anchors=db.execute('SELECT end_seq,head FROM anchors ORDER BY end_seq')
    for n,(seq,ts,kind,raw,p,h) in enumerate(db.execute('SELECT seq,ts,kind,body,prev,head FROM events ORDER BY seq'),1):
        payload=json.loads(raw)
        if seq!=n or p!=prev or _body(kind,payload)!=raw or Journal._hash(seq,ts,kind,raw,p)!=h:
            raise ValueError('typed journal chain invalid')
        if seq%SEGMENT==0 and anchors.fetchone()!=(seq,h):raise ValueError('segment anchor mismatch')
        state.apply(kind,payload)
        if n==r['count']:
            if h!=r['head']:raise ValueError('trusted receipt is not on journal')
            bound=True
        prev=h
    if anchors.fetchone() is not None:raise ValueError('unexpected segment anchor')
    if not bound or n<r['count']:raise ValueError('trusted receipt ahead of journal: rollback blocked')
    if n>r['count'] and not recover:raise ValueError('journal advanced; explicit recovery required')
    if n:state.snapshot()
    return {'mode':MODE,'identity':r['identity'],'count':n,'head':prev}


class TypedFixtureJournal:
    def __init__(self,path,*,create=False,receipt=None,recover=False,disk_state=False):
        if type(disk_state) is not bool:raise ValueError('explicit disk-state mode required')
        self.path=_path(path);self._db=None;self._state=None;self._disk_state=disk_state
        if create:
            if receipt is not None or recover:raise ValueError('create starts an empty journal')
            with self.path.open('xb'):pass
        else:
            if not self.path.is_file():raise ValueError('journal missing')
            receipt=_receipt(receipt)
        try:
            self._db=sqlite3.connect(self.path,timeout=30,isolation_level=None)
            if create:
                self._db.executescript(SCHEMA)
                self._db.execute('INSERT INTO meta VALUES(?,?)',(MODE,str(uuid.uuid4())))
                identity=self._db.execute('SELECT identity FROM meta').fetchone()[0]
                receipt={'mode':MODE,'identity':identity,'count':0,'head':GENESIS}
            self._db.execute('BEGIN IMMEDIATE')
            try:self._verify_locked(receipt,recover=recover);self._db.execute('COMMIT')
            except BaseException:self._db.execute('ROLLBACK');raise
        except BaseException:self.close();raise

    def _discard_state(self):
        old=self._state;self._state=None
        if old is not None and self._disk_state:old.close()
    def close(self):
        try:self._discard_state()
        finally:
            if self._db is not None:self._db.close();self._db=None
    def __enter__(self):return self
    def __exit__(self,*args):self.close()
    def _version(self):return self._db.execute('PRAGMA data_version').fetchone()[0]
    def receipt(self):return dict(self._current)

    def _verify_locked(self,receipt,*,recover=False):
        self._discard_state()
        if self._disk_state:
            from .typed_disk_semantic_replay import DiskState
            state=DiskState()
        else:
            state=State();state.enable_internal_action_index()
        try:
            current=_verified_replay(self._db,receipt,state,recover=recover)
            self._dv=self._version()
        except BaseException:
            if self._disk_state:state.close()
            raise
        self._current=current;self._state=state

    def _check_locked(self):
        if self._state is None or self._version()!=self._dv:self._verify_locked(self._current)
        tail=self._db.execute('SELECT seq,head FROM events ORDER BY seq DESC LIMIT 1').fetchone()
        expected=(self._current['count'],self._current['head']) if self._current['count'] else None
        if tail!=expected:
            raise ValueError('journal advanced unexpectedly')

    def append_many(self,events,*,expected_receipt):
        expected=_receipt(expected_receipt)
        if expected!=self._current:raise ValueError('stale receipt; no retry applied')
        if type(events) not in (tuple,list) or not 1<=len(events)<=MAX_BATCH:raise ValueError('bounded list required')
        prepared=[]
        for pair in events:
            if type(pair) not in (tuple,list) or len(pair)!=2:raise ValueError('kind and payload required')
            k,p=pair;raw=_body(k,p);prepared.append((k,raw))
        self._db.execute('BEGIN IMMEDIATE')
        try:
            self._check_locked();seq,prev=expected['count'],expected['head']
            ts=datetime.now(timezone.utc).isoformat()
            for kind,raw in prepared:
                self._state.apply(kind,json.loads(raw));seq+=1;head=Journal._hash(seq,ts,kind,raw,prev)
                self._db.execute('INSERT INTO events VALUES(?,?,?,?,?,?)',(seq,ts,kind,raw,prev,head))
                if seq%SEGMENT==0:self._db.execute('INSERT INTO anchors VALUES(?,?)',(seq,head))
                prev=head
            self._state.snapshot()
            self._db.execute('COMMIT')
            self._current={**expected,'count':seq,'head':prev};self._dv=self._version()
            return self.receipt()
        except BaseException:
            if self._db.in_transaction:self._db.execute('ROLLBACK')
            self._discard_state() # never reuse a mutated rejected semantic state
            raise

    def state(self):
        """Return a detached canonical semantic snapshot, not mutable internal State."""
        if self._disk_state:raise ValueError("full materialization disabled in disk-state mode")
        self._db.execute('BEGIN IMMEDIATE')
        try:
            self._check_locked();r=state_payload(self._state);self._db.execute('COMMIT');return r
        except BaseException:self._db.execute('ROLLBACK');raise

    def verify_full(self):
        self._db.execute('BEGIN IMMEDIATE')
        try:self._verify_locked(self._current);self._db.execute('COMMIT');return self.receipt()
        except BaseException:self._db.execute('ROLLBACK');self._discard_state();raise
