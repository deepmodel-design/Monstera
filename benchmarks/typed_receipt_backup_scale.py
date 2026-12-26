"""Offline fictional paired backup/restore benchmark; mostly clocks, no trade system."""
import sys,time,tempfile,json,resource,sqlite3
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from monstera.typed_fixture_receipt_store import TypedReceiptStore,RECEIPT_NAME
from monstera.typed_fixture_journal import TypedFixtureJournal,NAME,MAX_BATCH
from monstera.reconciliation import Ledger,integrated_fixture
from monstera.fixture_semantic_checkpoint import state_payload
def run(root, count=2_000_000):
    root=Path(root);source=root/'source';source.mkdir();(source/'authority').mkdir();seed=root/'seed';seed.mkdir()
    integrated_fixture(seed);events,ref=Ledger(seed).inspect();expected=state_payload(ref)
    jp=source/NAME;rp=source/'authority'/RECEIPT_NAME
    start=time.monotonic()
    with TypedReceiptStore(jp,rp,create=True) as s:
        receipt=s.append([(k,p) for _,k,p,_ in events],expected_receipt=s.receipt());at=ref.at
        while receipt['count']<count:
            n=min(MAX_BATCH,count-receipt['count']);receipt=s.append([('fixture_clock',{'at':at+i+1}) for i in range(n)],expected_receipt=receipt);at+=n
        expected['at']=at
        assert s._journal.state()==expected
        build=time.monotonic()-start;start=time.monotonic()
        snapshot=s.backup(root/'snapshot',expected_receipt=receipt)
        backup=time.monotonic()-start
        assert snapshot['receipt']==receipt
        latest=s.append([('fixture_clock',{'at':at+1})],expected_receipt=receipt)
        assert latest['count']==count+1
    start=time.monotonic()
    try:TypedReceiptStore.restore_snapshot(root/'snapshot',root/'stale',expected_receipt=latest)
    except ValueError:stale_refused=True
    else:raise AssertionError('older snapshot adopted')
    assert not (root/'stale').exists()
    stale_seconds=time.monotonic()-start
    start=time.monotonic()
    restored=TypedReceiptStore.restore_snapshot(root/'snapshot',root/'restored',expected_receipt=receipt);restore=time.monotonic()-start
    start=time.monotonic()
    with TypedReceiptStore(restored['journal'],restored['authority']) as s:
        assert s.receipt()==receipt==restored['receipt']
        with TypedFixtureJournal(restored['journal'],receipt=receipt) as j:assert j.state()==expected
    for file in (restored['journal'],restored['authority']):
        with sqlite3.connect(file) as db:assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
    with sqlite3.connect(restored['journal']) as db:assert db.execute('SELECT count(*) FROM events').fetchone()[0]==count
    cold=time.monotonic()-start
    return dict(records=count,seed_records=len(events),clock_records=count-len(events),build_seconds=round(build,3),backup_seconds=round(backup,3),restore_seconds=round(restore,3),stale_refusal_seconds=round(stale_seconds,3),restored_cold_check_seconds=round(cold,3),exact_restored_state=True,exact_receipt=True,older_snapshot_refused=stale_refused,restored_both_integrity='ok',snapshot_bytes=sum(Path(snapshot[k]).stat().st_size for k in ('authority','journal')),peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,limits='fictional seed plus mostly clocks; not changing fills; no external trust root or encryption guarantee')
if __name__=='__main__':
    dst=Path(sys.argv[1]);dst.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='paired-qa-',dir=dst.parent) as d:result=run(d)
    dst.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result),flush=True)
