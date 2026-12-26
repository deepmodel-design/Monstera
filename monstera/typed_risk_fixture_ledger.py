"""Review-only risk admission against the actual typed receipt journal.

Only fictional batch and confirmed import are enabled here. No brokerage,
market data, live order paths or production installation. Exact expected receipt
binds risk assessment to commit; stale concurrent writes fail rather than retry.
"""
import copy
from .contracts import digest
from .reconciliation import MODE,Fill,build_fixture_batch,money
from .typed_fixture_receipt_store import TypedReceiptStore
from .typed_fixture_journal import _receipt
from .fixture_semantic_checkpoint import state_payload

class TypedRiskFixtureLedger:
    def __init__(self,store,*,expected_receipt):
        if type(store) is not TypedReceiptStore:raise ValueError("typed fictional store required")
        self._store=store;self._receipt=_receipt(expected_receipt)
        self._read_view('receipt')
    def receipt(self):return dict(self._receipt)

    def _read_view(self,kind,*,intents=(),fill=None):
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
                else:raise ValueError("unknown bounded read")
                st._assert_same_file();j._db.execute("COMMIT");db.execute("COMMIT")
                return out
            except BaseException:
                if j._db.in_transaction:j._db.execute("ROLLBACK")
                st.close();raise
    def _append(self,kind,p):
        self._receipt=self._store.append([(kind,p)],expected_receipt=self._receipt)
    def init(self,opening,at=0):
        money(opening,True)
        if self._receipt['count']!=0:raise ValueError("fixture already initialized")
        self._append("fixture_open",{"mode":MODE,"opening":opening,"at":at})
    def snapshot(self):return self._read_view('snapshot')
    def semantic(self):return self._read_view('semantic')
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
