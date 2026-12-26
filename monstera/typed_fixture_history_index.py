"""Private session-derived index for an already verified typed fictional source.

The independent receipt and journal remain the only authority. The SQLite
temporary database has no caller-supplied path and is never adopted from a
previous process. Rebuild on verified-state replacement; never expose or mutate
source-owned maps. Queries use a composite index for each exact filter mask and
precomputed counts, without scanning all fills per page.
"""
import json
import sqlite3
import weakref
from .contracts import canonical
from .reconciliation import Fill
from .trader_risk import ident

_FIELDS=("symbol","strategy","horizon")
_MASKS=tuple(tuple(f for i,f in enumerate(_FIELDS) if mask&(1<<i)) for mask in range(8))
SCHEMA="""
CREATE TABLE confirmed(
    ref TEXT PRIMARY KEY, executed_at INTEGER NOT NULL,
    symbol TEXT NOT NULL, strategy TEXT NOT NULL, horizon TEXT NOT NULL,
    raw_fill TEXT NOT NULL, effective_action_ref TEXT NOT NULL);
CREATE TABLE totals(
    mask INTEGER NOT NULL, symbol TEXT NOT NULL, strategy TEXT NOT NULL,
    horizon TEXT NOT NULL, n INTEGER NOT NULL,
    PRIMARY KEY(mask,symbol,strategy,horizon));
"""

class TypedHistoryIndex:
    """Worker-owned derived cache, used only inside the locked source read.

    A temp DB can spill to disk and is removed when closed. The bounded SQLite
    page cache is distinct from the semantic replay state (which remains in
    memory). No durable cache trust, arbitrary files, or source writes.
    """
    def __init__(self):
        self._db=None;self._state=None;self._receipt=None;self._builds=0

    def close(self):
        if self._db is not None:self._db.close()
        self._db=None;self._state=None;self._receipt=None

    def _build(self,state,receipt):
        self.close()
        # Empty filename asks SQLite for a private auto-deleting temporary
        # database. It cannot collide with or be replaced through store paths.
        db=sqlite3.connect("")
        try:
            db.execute("PRAGMA cache_size=-32768")
            db.execute("PRAGMA temp_store=FILE")
            db.executescript(SCHEMA)
            def records():
                for ref,effective in state.applied.items():
                    f=state.imports[ref];ident(effective)
                    if type(f) is not Fill or ref!=f.ref or effective not in state.actions:
                        raise ValueError("invalid verified typed history row")
                    yield (ref,f.executed_at,f.symbol,f.strategy,f.horizon.value,canonical(f),effective)
            with db:
                db.executemany("INSERT INTO confirmed VALUES(?,?,?,?,?,?,?)",records())
                for mask,fields in enumerate(_MASKS):
                    # Identifiers are entirely static, never user input.
                    cols=",".join((*fields,"executed_at","ref"))
                    db.execute(f"CREATE INDEX history_{mask} ON confirmed({cols})")
                    select=",".join(f if f in fields else "''" for f in _FIELDS)
                    group=(" GROUP BY "+",".join(fields)) if fields else ""
                    db.execute(f"INSERT INTO totals SELECT {mask},{select},count(*) FROM confirmed INDEXED BY history_{mask}{group}")
                if db.execute("SELECT n FROM totals WHERE mask=0 AND symbol='' AND strategy='' AND horizon=''").fetchone()!=(len(state.applied),):
                    raise ValueError("confirmed projection count differs")
            # Never write cache rows once fully built and published internally.
            db.execute("PRAGMA query_only=ON")
        except BaseException:
            db.close();raise
        self._db=db;self._receipt=dict(receipt);self._state=weakref.ref(state);self._builds+=1

    def page(self,state,receipt,query):
        limit,filters,binding,after=query
        if self._db is None or self._receipt!=receipt or self._state() is not state:
            self._build(state,receipt)
        db=self._db
        mask=sum(1<<i for i,f in enumerate(_FIELDS) if filters[f] is not None)
        fields=_MASKS[mask];where=[f+"=?" for f in fields];vals=[filters[f] for f in fields]
        total=db.execute("SELECT n FROM totals WHERE mask=? AND symbol=? AND strategy=? AND horizon=?",
                         (mask,*(filters[f] if filters[f] is not None else "" for f in _FIELDS))).fetchone()
        total=total[0] if total else 0
        if after is not None:
            # Cursor must name a real eligible row in this exact filter scope.
            # Probe by primary key; do not accept an invented key between rows.
            clause=" AND ".join(("ref=?","executed_at=?",*where))
            if db.execute("SELECT 1 FROM confirmed WHERE "+clause,(after[1],after[0],*vals)).fetchone() is None:
                raise ValueError("history cursor does not name an eligible confirmed fill")
            where.append("(executed_at,ref)>(?,?)");vals.extend(after)
        clause=(" WHERE "+" AND ".join(where)) if where else ""
        picked=db.execute(f"SELECT ref,executed_at,raw_fill,effective_action_ref FROM confirmed INDEXED BY history_{mask}"+
                          clause+" ORDER BY executed_at,ref LIMIT ?",(*vals,limit+1)).fetchall()
        rows=[]
        for ref,at,raw,effective in picked[:limit]:
            f=json.loads(raw)
            rows.append({"fill":f,"effective_action_ref":effective,"raw_action_ref":f["action_ref"]})
        next_cursor=None
        if len(picked)>limit:
            ref,at,*_=picked[limit-1];next_cursor={"binding":binding,"at":at,"ref":ref}
        return {"mode":"FICTIONAL_TYPED_HISTORY","receipt":dict(receipt),"filters":dict(filters),
                "total":total,"rows":rows,"next_cursor":next_cursor}
