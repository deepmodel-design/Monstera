"""2M persistent typed-record replay QA; seed allocation/imports, then fictional clocks.
No real trades/data, no assertion of two million fill events. No app deployment.
"""
import json, resource, sqlite3, sys, tempfile, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from monstera.typed_fixture_journal import TypedFixtureJournal,NAME,MAX_BATCH
from monstera.reconciliation import Ledger,integrated_fixture
from monstera.fixture_semantic_checkpoint import state_payload,restore_payload
from monstera.contracts import canonical,digest

def benchmark(root,count=2_000_000):
    root=Path(root);seed=root/'seed';seed.mkdir();integrated_fixture(seed)
    legacy=Ledger(seed);source,reference=legacy.inspect();expected=state_payload(reference)
    base=[(kind,p) for _,kind,p,_ in source];before=time.monotonic()
    with TypedFixtureJournal(root/NAME,create=True) as j:
        receipt=j.append_many(base,expected_receipt=j.receipt());logical_at=reference.at
        while receipt['count']<count:
            n=min(MAX_BATCH,count-receipt['count'])
            receipt=j.append_many([('fixture_clock',{'at':logical_at+i+1}) for i in range(n)],expected_receipt=receipt)
            logical_at+=n
        expected['at']=logical_at
        assert j.state()==expected
        build=time.monotonic()-before;start=time.monotonic();assert j.verify_full()==receipt;verify=time.monotonic()-start
    start=time.monotonic()
    with TypedFixtureJournal(root/NAME,receipt=receipt) as j:
        assert j.state()==expected;cold=time.monotonic()-start
        stats=restore_payload(j.state()).snapshot();assert canonical(stats)==canonical(reference.snapshot())
    with sqlite3.connect(root/NAME) as db:
        kinds=dict(db.execute('SELECT kind,count(*) FROM events GROUP BY kind'))
        anchors=db.execute('SELECT count(*) FROM anchors').fetchone()[0]
        integrity=db.execute('PRAGMA integrity_check').fetchone()[0]
        assert integrity=='ok' and sum(kinds.values())==count and anchors==count//4096
    return {'mode':'FICTIONAL_TYPED_JOURNAL_QA_ONLY','records':count,'seed_records':len(base),'event_kinds':kinds,'anchors':anchors,'build_seconds':round(build,3),'verify_seconds':round(verify,3),'cold_reopen_seconds':round(cold,3),'db_bytes':(root/NAME).stat().st_size,'peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'integrity':integrity,'same_semantic_state':True,'cash':str(stats['cash']),'nav':str(stats['nav']),'fees':str(stats['fees']),'seed_receipt':source[-1][3],'typed_receipt':receipt,'limits':'6 genuine typed seed events, remaining clocks; NOT 2M fills, production app or real-market data.'}
if __name__=='__main__':
    out=Path(sys.argv[1]);out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='monstera-typed-fixture-',dir=out.parent) as d:
        result=benchmark(d);out.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2),flush=True)
