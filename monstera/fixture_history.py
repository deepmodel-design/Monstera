"""Read-only derived confirmed fill history bound to verified fictional Ledger.

This index never replaces the reconciliation journal. Build and open both replay
the authoritative source with its existing safety cap. Page queries then use
bounded indexed keysets. It is not an authoritative million-event journal.
"""
from pathlib import Path
from tempfile import NamedTemporaryFile
from contextlib import contextmanager
import json,os,sqlite3
from .contracts import canonical,digest,Horizon
from .reconciliation import Ledger,Fill,MODE
from .trader_risk import ident,hash_ok

SCHEMA="""
CREATE TABLE anchor(mode TEXT NOT NULL, source_head TEXT NOT NULL, event_count INTEGER NOT NULL, row_count INTEGER NOT NULL);
CREATE TABLE confirmed(ref TEXT PRIMARY KEY, executed_at INTEGER NOT NULL, symbol TEXT NOT NULL, strategy TEXT NOT NULL, horizon TEXT NOT NULL,
    raw_fill TEXT NOT NULL, effective_action_ref TEXT NOT NULL);
CREATE INDEX confirmed_time ON confirmed(executed_at,ref);
CREATE INDEX confirmed_symbol ON confirmed(symbol,executed_at,ref);
CREATE INDEX confirmed_strategy ON confirmed(strategy,executed_at,ref);
CREATE INDEX confirmed_horizon ON confirmed(horizon,executed_at,ref);
"""
INDEX_MODE="FICTIONAL_CONFIRMED_DERIVED_V1"
MAX_PAGE=100
def _rows(s):
    for k,a in sorted(s.applied.items(),key=lambda x:(s.imports[x[0]].executed_at,x[0])):
        f=s.imports[k]
        # Original immutable evidence is preserved, including missing raw action_ref.
        ident(a)
        if k!=f.ref or type(f) is not Fill or a not in s.actions:raise ValueError("invalid confirmed projection")
        yield (f.ref,f.executed_at,f.symbol,f.strategy,f.horizon.value,canonical(f),a)

def _source(ledger):
    if type(ledger) is not Ledger or ledger.path.name!="fixture-reconciliation.sqlite3":raise ValueError("fictional ledger only")
    events,s=ledger.inspect()
    if not events or events[0][1]!="fixture_open" or events[0][2].get("mode")!=MODE:raise ValueError("fictional ledger only")
    head=events[-1][3]
    if not hash_ok(head):raise ValueError("invalid source head")
    return head,len(events),s

def build(ledger,path):
    """Atomic replacement of a derived cache. Refuse ledger file or symlinks."""
    path=Path(path)
    if path.is_symlink() or path.resolve()==ledger.path.resolve() or path.name!="fixture-confirmed-history.sqlite3":raise ValueError("derived fixture index path required")
    head,n,s=_source(ledger)
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=NamedTemporaryFile(dir=path.parent,prefix=".fixture-history-",delete=False);tmp.close();p=Path(tmp.name)
    try:
        c=sqlite3.connect(p)
        try:
            c.executescript(SCHEMA)
            with c:
                c.executemany("INSERT INTO confirmed VALUES(?,?,?,?,?,?,?)",_rows(s))
                c.execute("INSERT INTO anchor VALUES(?,?,?,?)",(INDEX_MODE,head,n,len(s.applied)))
        finally:c.close()
        # Recheck before publish: an append during construction invalidates this cache.
        fresh,nn,_=_source(ledger)
        if (fresh,nn)!=(head,n):raise ValueError("source changed while building index")
        os.replace(p,path)
        return {"mode":INDEX_MODE,"source_head":head,"event_count":n,"confirmed_count":len(s.applied)}
    finally:
        if p.exists():p.unlink()

class VerifiedHistory:
    def __init__(self,db,head,count):self._db=db;self.head=head;self.count=count
    def page(self,*,symbol=None,strategy=None,horizon=None,limit=MAX_PAGE,cursor=None):
        if type(limit) is not int or not 1<=limit<=MAX_PAGE:raise ValueError("bounded page required")
        if symbol is not None:ident(symbol)
        if strategy is not None:ident(strategy)
        if horizon is not None and horizon not in tuple(x.value for x in Horizon):raise ValueError("unknown horizon")
        key=(self.head,symbol,strategy,horizon);where=[];vals=[]
        for field,v in (("symbol",symbol),("strategy",strategy),("horizon",horizon)):
            if v is not None:where.append(field+"=?");vals.append(v)
        clause=" WHERE "+" AND ".join(where) if where else ""
        count=self._db.execute("SELECT count(*) FROM confirmed"+clause,vals).fetchone()[0]
        if cursor is not None:
            if not isinstance(cursor,(tuple,list)) or len(cursor)!=6 or tuple(cursor[:4])!=key or type(cursor[4]) is not int:raise ValueError("foreign or invalid page cursor")
            ident(cursor[5]);where.append("(executed_at,ref)>(?,?)");vals.extend(cursor[4:])
        clause=" WHERE "+" AND ".join(where) if where else ""
        rs=self._db.execute("SELECT ref,executed_at,raw_fill,effective_action_ref FROM confirmed"+clause+" ORDER BY executed_at,ref LIMIT ?",(*vals,limit+1)).fetchall()
        next_key=(*key,rs[limit-1][1],rs[limit-1][0]) if len(rs)>limit else None
        return {"mode":INDEX_MODE,"source_head":self.head,"matching_count":count,"entries":[{"fill":Fill.parse(json.loads(raw)),"action_ref":a} for _,_,raw,a in rs[:limit]],"next_cursor":next_key}

@contextmanager
def verified(ledger,path):
    """Pin a verified cache snapshot; never trust self-asserted index digests."""
    path=Path(path)
    if path.is_symlink() or path.name!="fixture-confirmed-history.sqlite3" or not path.is_file():raise ValueError("derived fixture index missing")
    head,n,s=_source(ledger)
    c=sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)
    try:
        c.execute("BEGIN")
        if c.execute("SELECT * FROM anchor").fetchall()!=[(INDEX_MODE,head,n,len(s.applied))]:raise ValueError("stale or foreign derived index")
        cursor=c.execute("SELECT ref,executed_at,symbol,strategy,horizon,raw_fill,effective_action_ref FROM confirmed ORDER BY executed_at,ref")
        for expected in _rows(s):
            if cursor.fetchone()!=expected:raise ValueError("derived history differs from verified ledger")
        if cursor.fetchone() is not None:raise ValueError("derived history contains extra row")
        yield VerifiedHistory(c,head,len(s.applied))
    finally:c.close()
