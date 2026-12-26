"""Review-only risk admission against the actual typed receipt journal.

Only fictional batch and confirmed import are enabled here. No brokerage,
market data, live order paths or production installation. Exact expected receipt
binds risk assessment to commit; stale concurrent writes fail rather than retry.
"""
import copy,heapq
from .contracts import digest,canonical,Horizon
from .reconciliation import MODE,Fill,build_fixture_batch,money
from .trader_risk import ident
from .typed_fixture_receipt_store import TypedReceiptStore
from .typed_fixture_journal import _receipt
from .fixture_semantic_checkpoint import state_payload
from .typed_fixture_history_index import TypedHistoryIndex

class TypedRiskFixtureLedger:
    def __init__(self,store,*,expected_receipt):
        if type(store) is not TypedReceiptStore:raise ValueError("typed fictional store required")
        self._store=store;self._receipt=_receipt(expected_receipt)
        self._read_view('receipt')
    def receipt(self):return dict(self._receipt)

    def _read_view(self,kind,*,intents=(),fill=None,query=None):
        st=self._store;expected=self._receipt
        # Independent authority first, journal second, same lock order as writes.
        with st._connect() as db:
            db.execute("BEGIN IMMEDIATE");actual,intent=st._read(db)
            if actual!=expected or intent is not None:raise ValueError("stale receipt or pending intent; explicit reopen/recovery")
            j=st._journal_for(actual);j._db.execute("BEGIN IMMEDIATE")
            try:
                j._check_locked();st._assert_same_file();s=j._state
                # Never expose mutable journal-owned State, maps or derived caches.
                if kind=='receipt':out=True
                elif kind=='snapshot':out=copy.deepcopy(s.snapshot())
                elif kind=='batch':out=(copy.deepcopy(s.snapshot()),s.at,s.crisis,any(i.ref in s.intents for i in intents))
                elif kind=='fill':out=(s.imports.get(fill.ref)==fill or digest(fill) in s.exceptions or digest(fill) in s.review_refs)
                elif kind=='semantic':out=state_payload(s)
                elif kind=='history':out=self._history_locked(s,query)
                elif kind=='indexed_history':
                    index,scope=query;out=index.page(s,expected,scope)
                else:raise ValueError("unknown bounded read")
                st._assert_same_file();j._db.execute("COMMIT");db.execute("COMMIT")
                return out
            except BaseException:
                if j._db is not None and j._db.in_transaction:j._db.execute("ROLLBACK")
                st.close();raise
    def _append(self,kind,p):
        self._receipt=self._store.append([(kind,p)],expected_receipt=self._receipt)
    def init(self,opening,at=0):
        money(opening,True)
        if self._receipt['count']!=0:raise ValueError("fixture already initialized")
        self._append("fixture_open",{"mode":MODE,"opening":opening,"at":at})
    def snapshot(self):return self._read_view('snapshot')
    def semantic(self):return self._read_view('semantic')
    def history_page(self,*,limit=100,symbol=None,strategy=None,horizon=None,cursor=None):
        """Bounded read-only synthetic evidence page. Cursor is bound to an exact
        receipt and query. Scans verified in-memory state; not a million-row
        indexed query or new durable authority. No actual trading data.
        """
        return self._read_view('history',query=self._history_query(limit,symbol,strategy,horizon,cursor))

    def _indexed_history_page(self,index,*,limit=100,symbol=None,strategy=None,horizon=None,cursor=None):
        # Explicit private viewer cache only; the original reference scan remains
        # available for independent comparison. Shared cursor contract is exact.
        if type(index) is not TypedHistoryIndex:raise ValueError("private typed history index required")
        return self._read_view('indexed_history',query=(index,self._history_query(limit,symbol,strategy,horizon,cursor)))

    def _history_query(self,limit,symbol,strategy,horizon,cursor):
        if type(limit) is not int or not 1<=limit<=100:raise ValueError("bounded history limit")
        for v in (symbol,strategy):
            if v is not None:ident(v)
        if horizon is not None and type(horizon) is not Horizon:raise ValueError("typed horizon required")
        filters={"symbol":symbol,"strategy":strategy,"horizon":horizon.value if horizon is not None else None}
        binding=digest({"receipt":self._receipt,"filters":filters})
        after=None
        if cursor is not None:
            if type(cursor) is not dict or set(cursor)!={"binding","at","ref"} or cursor["binding"]!=binding or type(cursor["at"]) is not int or not 0<=cursor["at"]<=10**12:raise ValueError("stale or malformed history cursor")
            ident(cursor["ref"]);after=(cursor["at"],cursor["ref"])
        return limit,filters,binding,after

    def _history_locked(self,state,query):
        limit,filters,binding,after=query
        total=0
        def matches(f):
            return ((filters["symbol"] is None or f.symbol==filters["symbol"]) and
                    (filters["strategy"] is None or f.strategy==filters["strategy"]) and
                    (filters["horizon"] is None or f.horizon.value==filters["horizon"]))
        if after is not None:
            prior=state.imports.get(after[1])
            if after[1] not in state.applied or prior is None or prior.executed_at!=after[0] or not matches(prior):
                raise ValueError("history cursor does not name an eligible confirmed fill")
        def records():
            nonlocal total
            for ref,effective in state.applied.items():
                f=state.imports[ref];key=(f.executed_at,ref)
                if not matches(f):continue
                total+=1
                if after is None or key>after:yield key,ref,effective
        # Only limit+1 keys are materialized, even when all rows match.
        picked=heapq.nsmallest(limit+1,records(),key=lambda x:x[0])
        import json
        rows=[]
        for _,ref,effective in picked[:limit]:
            f=state.imports[ref]
            rows.append({"fill":json.loads(canonical(f)),"effective_action_ref":effective,"raw_action_ref":f.action_ref})
        next_cursor=None
        if len(picked)>limit:
            last=picked[limit-1][0];next_cursor={"binding":binding,"at":last[0],"ref":last[1]}
        return {"mode":"FICTIONAL_TYPED_HISTORY","receipt":dict(self._receipt),"filters":filters,"total":total,"rows":rows,"next_cursor":next_cursor}

    def batch(self,registry,obs,now,intents,prices,review=None):
        snapshot,at,crisis,dupe=self._read_view('batch',intents=intents)
        payload,actions=build_fixture_batch(snapshot,at,crisis,dupe,registry,obs,now,intents,prices,review)
        self._append('fixture_batch',payload)
        return actions
    def import_fill(self,f,now):
        if type(f) is not Fill:raise ValueError("typed fictional import only")
        if self._read_view('fill',fill=f):return False
        self._append('fixture_import',{"at":now,"fill":f})
        return True
