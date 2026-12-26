"""Synthetic receipt-store scale QA. Mostly clocks; not full fill/app load."""
import sys,time,tempfile,json,resource,sqlite3
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from monstera.typed_fixture_receipt_store import TypedReceiptStore,RECEIPT_NAME
from monstera.typed_fixture_journal import TypedFixtureJournal,NAME,MAX_BATCH
from monstera.reconciliation import Ledger,integrated_fixture
from monstera.fixture_semantic_checkpoint import state_payload
def benchmark(root,count=2_000_000):
    root=Path(root);d=root/'authority';d.mkdir();seed=root/'seed';seed.mkdir();integrated_fixture(seed)
    p=root/NAME;q=d/RECEIPT_NAME
    legacy=Ledger(seed);es,ref=legacy.inspect();expected=state_payload(ref);base=[(k,p) for _,k,p,_ in es];start=time.monotonic()
    with TypedReceiptStore(p,q,create=True) as store:
        r=store.append(base,expected_receipt=store.receipt());at=ref.at;cached=store._journal;batches=1
        while r['count']<count:
            n=min(MAX_BATCH,count-r['count']);r=store.append([('fixture_clock',{'at':at+i+1}) for i in range(n)],expected_receipt=r)
            at+=n;batches+=1;assert store._journal is cached
        expected['at']=at;assert store._journal.state()==expected and store.receipt()==r
    elapsed=time.monotonic()-start
    start=time.monotonic()
    with TypedReceiptStore(p,q) as store:
        assert store.receipt()==r
        with TypedFixtureJournal(p,receipt=r) as j:assert j.state()==expected
    cold=time.monotonic()-start
    with sqlite3.connect(q) as db:
        integrity=db.execute('PRAGMA integrity_check').fetchone()[0];assert integrity=='ok' and db.execute('SELECT intent FROM receipt').fetchone()[0] is None
    with sqlite3.connect(p) as db:
        j_integrity=db.execute('PRAGMA integrity_check').fetchone()[0];assert j_integrity=='ok'
        kinds=dict(db.execute('SELECT kind,count(*) FROM events GROUP BY kind'));assert sum(kinds.values())==count
    return {'records':count,'batches':batches,'seed_records':len(base),'event_kinds':kinds,'build_seconds':round(elapsed,3),'cold_reopen_seconds':round(cold,3),'journal_bytes':p.stat().st_size,'receipt_bytes':q.stat().st_size,'peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'journal_integrity':j_integrity,'receipt_integrity':integrity,'exact_cold_state':True,'prepared_intent_cleared':True,'limits':'fictional typed seed + mostly clocks; NOT changing fills or installed apps; no physical trust separation claim'}
if __name__=='__main__':
    out=Path(sys.argv[1]);out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='typed-receipt-qa-',dir=out.parent) as d:
        v=benchmark(d);out.write_text(json.dumps(v,indent=2)+'\n');print(json.dumps(v),flush=True)
