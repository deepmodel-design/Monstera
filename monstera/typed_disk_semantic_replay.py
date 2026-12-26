"""Cold, read-only fictional semantic replay with bounded historical map memory.

The scratch database is never an authority or checkpoint import. Every result
requires the exact independently retained receipt, a complete chain and
semantic verification under both source locks. Unsupported integrated paths
and excessive active working sets fail closed, rather than skip semantics.
"""
import hashlib
import heapq
import json
import sqlite3
from collections.abc import MutableMapping, MutableSet
from .contracts import canonical
from .reconciliation import State, Action, Fill
from .fixture_accounting_book import AccountingBook, fill_key
from .typed_fixture_journal import _verified_replay, _receipt, _path
from .typed_fixture_receipt_store import TypedReceiptStore

MODE = "FICTIONAL_DISK_SEMANTIC_REPLAY_V1"
MAX_ACTIVE = 1000
MAPS = ("actions", "dispositions", "imports", "applied", "exceptions")
SETS = ("sources", "intents", "voided", "review_refs")

def _exception(v):
    return {**v, **({"candidate": Fill.parse(v["candidate"])} if "candidate" in v else {})}

class _Map(MutableMapping):
    def __init__(self, db, name, decode=lambda x:x):
        self.db, self.name, self.decode, self.count = db, name, decode, 0
        self.db.execute(f"CREATE TABLE {name}(seq INTEGER PRIMARY KEY,key TEXT NOT NULL UNIQUE,v TEXT NOT NULL)")
    def __getitem__(self,k):
        row=self.db.execute(f"SELECT v FROM {self.name} WHERE key=?",(k,)).fetchone()
        if row is None:raise KeyError(k)
        return self.decode(json.loads(row[0]))
    def __contains__(self,k):
        return self.db.execute(f"SELECT 1 FROM {self.name} WHERE key=?",(k,)).fetchone() is not None
    def __setitem__(self,k,v):
        if k not in self:self.count+=1
        self.db.execute(f"INSERT INTO {self.name}(key,v) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET v=excluded.v",(k,canonical(v)))
    def __delitem__(self,k):
        if not self.db.execute(f"DELETE FROM {self.name} WHERE key=?",(k,)).rowcount:raise KeyError(k)
        self.count-=1
    def __iter__(self):
        return (row[0] for row in self.db.execute(f"SELECT key FROM {self.name} ORDER BY seq"))
    def __len__(self):return self.count
    def ordered_items(self):
        for k,v in self.db.execute(f"SELECT key,v FROM {self.name} ORDER BY key"):
            yield k,self.decode(json.loads(v))

class _Set(MutableSet):
    def __init__(self,db,name):self.m=_Map(db,name)
    def __contains__(self,k):return k in self.m
    def __iter__(self):return iter(self.m)
    def __len__(self):return len(self.m)
    def add(self,k):self.m[k]=True
    def discard(self,k):
        if k in self.m:del self.m[k]
    def update(self,values):
        for v in values:self.add(v)
    def ordered_items(self):return self.m.ordered_items()

class _Applied(_Map):
    def __init__(self,db,imports):
        super().__init__(db,"applied");self.imports=imports
        db.execute("ALTER TABLE applied ADD COLUMN at INTEGER")
        db.execute("ALTER TABLE applied ADD COLUMN reduce INTEGER")
        db.execute("CREATE INDEX applied_time ON applied(at,reduce,key)")
    def __setitem__(self,k,v):
        f=self.imports[k]
        super().__setitem__(k,v)
        self.db.execute("UPDATE applied SET at=?,reduce=? WHERE key=?",(f.executed_at,int(f.direction=="reduce"),k))
    def chronological(self,discard):
        for k,v in self.db.execute("SELECT key,v FROM applied WHERE (? IS NULL OR key!=?) ORDER BY at,reduce,key",(discard,discard)):
            yield self.imports[k],json.loads(v)

class _BoundBook(AccountingBook):
    def add(self,f,a):
        if f.direction=="increase" and len(self.lots)>=MAX_ACTIVE:
            # Distinct error: reference State catches ValueError for accounting
            # discrepancies; this resource boundary must abort the entire replay.
            raise RuntimeError("disk replay active lot capacity exceeded")
        super().add(f,a)

class DiskState(State):
    def __init__(self):
        super().__init__()
        self.db=sqlite3.connect("",isolation_level=None)
        try:
            self.db.execute("PRAGMA temp_store=FILE")
            self.db.execute("PRAGMA cache_size=-8192")
            self.db.execute("BEGIN")
            self.actions=_Map(self.db,"actions",Action.parse)
            self.dispositions=_Map(self.db,"dispositions")
            self.imports=_Map(self.db,"imports",Fill.parse)
            self.applied=_Applied(self.db,self.imports)
            self.exceptions=_Map(self.db,"exceptions",_exception)
            for name in SETS:setattr(self,name,_Set(self.db,name))
            self.used_counts=_Map(self.db,"used_counts")
            self.open_refs=_Map(self.db,"open_refs")
        except BaseException:self.db.close();raise
    def close(self):self.db.close()
    def apply(self,kind,p):
        if kind.startswith("fixture_scale_") or (kind=="fixture_batch" and "integration" in p):
            raise ValueError("integrated scaling/allocation unsupported by disk replay; cold reference required")
        if kind=="fixture_batch" and len(p.get("crisis",{}).get("review_refs",()))>MAX_ACTIVE:
            raise RuntimeError("disk replay crisis reference capacity exceeded")
        super().apply(kind,p)
    def _rebuild_book(self,extra=None,discard=None):
        ordered=self.applied.chronological(discard)
        if extra:ordered=heapq.merge(ordered,(extra,),key=lambda row:fill_key(row[0]))
        return _BoundBook.rebuild_ordered(self.opening,ordered,self.actions)
    def used(self,ref):return self.used_counts.get(ref,0)
    def _refresh_action_index(self,ref):
        if self.status_for(ref) in ("pending","accepted","partial"):
            if ref not in self.open_refs and len(self.open_refs)>=MAX_ACTIVE:
                raise RuntimeError("disk replay open action capacity exceeded")
            self.open_refs[ref]=True
        elif ref in self.open_refs:del self.open_refs[ref]
    def _update_used_index(self,ref,delta):
        n=self.used(ref)+delta
        if n<0:raise ValueError("derived fixture quantity underflow")
        if n:self.used_counts[ref]=n
        else:self.used_counts.pop(ref,None)
        self._refresh_action_index(ref)
    def open_actions(self):
        for ref in list(self.open_refs):self._refresh_action_index(ref)
        return [r[0] for r in self.db.execute("SELECT a.key FROM open_refs o CROSS JOIN actions a ON a.key=o.key ORDER BY a.seq")]

def semantic_summary(state):
    """Independent canonical rolling fingerprint, no full historical JSON."""
    h=hashlib.sha256()
    counts={}
    for name in (*MAPS,*SETS):
        obj=getattr(state,name);counts[name]=len(obj)
        if hasattr(obj,"ordered_items"):rows=obj.ordered_items()
        elif name in SETS:rows=((k,True) for k in sorted(obj))
        else:rows=iter(sorted(obj.items()))
        for k,v in rows:
            h.update(canonical([name,k,v]).encode());h.update(b'\n')
    core={"opening":state.opening,"at":state.at,"crisis":state.crisis,
          "scale":vars(state.scale),"allocation_reports":state.allocation_reports,
          "snapshot":state.snapshot(),"counts":counts}
    h.update(canonical(core).encode())
    return {"semantic_sha256":h.hexdigest(),**json.loads(canonical(core))}

def _file_signature(path):
    if path.is_symlink() or any(p.is_symlink() for p in path.parents):
        raise ValueError("source path replaced by symlink")
    st=path.stat()
    return st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns

def verify_disk_replay(store,*,expected_receipt):
    if type(store) is not TypedReceiptStore:raise ValueError("typed receipt store required")
    expected=_receipt(expected_receipt)
    jp=_path(store.journal_path);rp=store.path
    signatures=(_file_signature(jp),_file_signature(rp))
    with store._connect() as authority:
        authority.execute("BEGIN IMMEDIATE")
        r,pending=store._read(authority)
        if r!=expected or pending is not None or not r["count"]:
            raise ValueError("stale, empty, or pending independent receipt")
        journal=sqlite3.connect(jp.as_uri()+"?mode=rw",uri=True,timeout=30,isolation_level=None)
        try:
            journal.execute("BEGIN IMMEDIATE")
            state=DiskState()
            try:
                current=_verified_replay(journal,r,state)
                if current!=expected:raise ValueError("journal receipt mismatch")
                result={"mode":MODE,"receipt":current,**semantic_summary(state)}
                page_count=state.db.execute("PRAGMA page_count").fetchone()[0]
                page_size=state.db.execute("PRAGMA page_size").fetchone()[0]
                result["scratch"]={"allocated_page_bytes":page_count*page_size,
                    "cache_size_kib":-state.db.execute("PRAGMA cache_size").fetchone()[0],
                    "temp_store_file_requested":state.db.execute("PRAGMA temp_store").fetchone()[0]==1}
                if signatures!=(_file_signature(jp),_file_signature(rp)):
                    raise ValueError("source files changed during verification")
                journal.execute("COMMIT");authority.execute("COMMIT")
                return result
            finally:state.close()
        finally:journal.close()
