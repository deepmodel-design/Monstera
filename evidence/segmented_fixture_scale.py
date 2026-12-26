import time,json,resource,sqlite3,argparse
from pathlib import Path
from monstera.segmented_journal import SegmentedFixtureJournal,NAME,MODE,SEGMENT_SIZE
parser=argparse.ArgumentParser(description='Isolated fictional segment journal stress run; Linux resource metrics')
parser.add_argument('--state-dir',required=True,type=Path)
root=parser.parse_args().state_dir
root.mkdir(parents=True,exist_ok=True)
path=root/NAME
if path.exists():raise SystemExit("new stress file required")
N=2_000_000;t=time.monotonic()
with SegmentedFixtureJournal(path,create=True) as j:
    h=None
    for i in range(0,N,SEGMENT_SIZE):
        events=[('fixture_scale_event',{'mode':MODE,'ref':f'FIXTURE_{n}','value':n}) for n in range(i,min(i+SEGMENT_SIZE,N))]
        count,h=j.append_many(events,expected_prev=h)
    elapsed=time.monotonic()-t;assert count==N
    t=time.monotonic();assert j.verify_full()==(N,h);verify=time.monotonic()-t
t=time.monotonic()
with SegmentedFixtureJournal(path) as j:
    cold=time.monotonic()-t;assert j._head==h and j._seq==N
with sqlite3.connect(path) as db:
    assert db.execute('SELECT count(*) FROM segments').fetchone()[0]==N//SEGMENT_SIZE
    assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
r=dict(events=N,write_seconds=round(elapsed,3),full_verify_seconds=round(verify,3),cold_open_seconds=round(cold,3),file_bytes=path.stat().st_size,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,head=h,segments=N//SEGMENT_SIZE)
(root/'result.json').write_text(json.dumps(r,indent=2));print(json.dumps(r,indent=2))
