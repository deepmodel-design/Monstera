"""Experimental single-writer fictional journal with streaming verification.

This is a review-only building block, not a replacement for Ledger semantic
replay or the existing backup/read caps. A full verification is mandatory at
open and after any external SQLite data_version change. Checkpoints locate
segments; they are not a trusted proof against a rehashed malicious file.
"""
import hashlib,json,sqlite3
from pathlib import Path
from datetime import datetime,timezone
from .contracts import canonical
from .journal import GENESIS,Journal
MODE="FICTIONAL_SEGMENT_JOURNAL_V1"
SEGMENT_SIZE=4096
MAX_BATCH=4096
MAX_BODY=64_000
NAME="fictional-segment-journal.sqlite3"
SCHEMA="""
CREATE TABLE IF NOT EXISTS meta(mode TEXT NOT NULL CHECK(mode='FICTIONAL_SEGMENT_JOURNAL_V1'),segment_size INTEGER NOT NULL CHECK(segment_size=4096));
CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY,ts TEXT NOT NULL,kind TEXT NOT NULL,payload TEXT NOT NULL,prev TEXT NOT NULL,hash TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS segments(end_seq INTEGER PRIMARY KEY,head TEXT NOT NULL UNIQUE);
CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS segments_no_update BEFORE UPDATE ON segments BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS segments_no_delete BEFORE DELETE ON segments BEGIN SELECT RAISE(ABORT,'append only'); END;
"""
def _safe(path):
    p=Path(path)
    if p.name!=NAME or p.is_symlink() or any(parent.is_symlink() for parent in p.parents):raise ValueError("named fictional journal required")
    return p
def _typed(kind,payload):
    # A deliberately distinct synthetic stress event, not execution authorization.
    if kind!="fixture_scale_event" or type(payload) is not dict or set(payload)!={"ref","value","mode"} or payload["mode"]!=MODE:raise ValueError("fictional scale evidence only")
    if not isinstance(payload["ref"],str) or not payload["ref"].startswith("FIXTURE_") or not 8<=len(payload["ref"])<=96:raise ValueError("invalid fixture ref")
    if type(payload["value"]) is not int or not -10**12<=payload["value"]<=10**12:raise ValueError("invalid fixture value")
    b=canonical(payload)
    if len(b.encode())>MAX_BODY:raise ValueError("oversized body")
    return b
class SegmentedFixtureJournal:
    def __init__(self,path,*,create=False):
        self.path=_safe(path)
        if create and self.path.exists():raise ValueError("create refuses existing file")
        if not self.path.exists() and not create:raise ValueError("journal missing")
        self._db=sqlite3.connect(self.path,timeout=30,isolation_level=None)
        self._closed=False
        try:
            self._db.execute("PRAGMA journal_mode=WAL")
            if create:
                self._db.executescript(SCHEMA)
                self._db.execute("BEGIN IMMEDIATE")
                try:
                    if self._db.execute("SELECT count(*) FROM meta").fetchone()[0]==0:
                        if self._db.execute("SELECT count(*) FROM events").fetchone()[0] or self._db.execute("SELECT count(*) FROM segments").fetchone()[0]:raise ValueError("foreign journal")
                        self._db.execute("INSERT INTO meta VALUES(?,?)",(MODE,SEGMENT_SIZE))
                    self._db.execute("COMMIT")
                except BaseException:self._db.execute("ROLLBACK");raise
            self._db.execute("BEGIN IMMEDIATE")
            try:self._verify_locked();self._db.execute("COMMIT")
            except BaseException:self._db.execute("ROLLBACK");raise
        except BaseException:self.close();raise
    def close(self):
        if not self._closed:self._db.close();self._closed=True
    def __enter__(self):return self
    def __exit__(self,*args):self.close()
    def _version(self):return self._db.execute("PRAGMA data_version").fetchone()[0]
    def _verify_locked(self):
        if self._db.execute("SELECT * FROM meta").fetchall()!=[(MODE,SEGMENT_SIZE)]:raise ValueError("foreign journal mode")
        expected={("events_no_update","events"),("events_no_delete","events"),("segments_no_update","segments"),("segments_no_delete","segments")}
        triggers=set(self._db.execute("SELECT name,tbl_name FROM sqlite_master WHERE type='trigger'"))
        if not expected.issubset(triggers):raise ValueError("append guard missing")
        anchor=self._db.execute("SELECT end_seq,head FROM segments ORDER BY end_seq")
        prev=GENESIS;n=0
        for n,(seq,ts,kind,body,p,h) in enumerate(self._db.execute("SELECT seq,ts,kind,payload,prev,hash FROM events ORDER BY seq"),1):
            if seq!=n or p!=prev or _typed(kind,json.loads(body))!=body or Journal._hash(seq,ts,kind,body,p)!=h:raise ValueError("segment journal chain invalid")
            if seq%SEGMENT_SIZE==0 and anchor.fetchone()!=(seq,h):raise ValueError("segment anchor mismatch")
            prev=h
        if anchor.fetchone() is not None:raise ValueError("unexpected segment anchor")
        self._seq=n;self._head=prev;self._dv=self._version()
        return n,prev
    def verify_full(self):
        self._db.execute("BEGIN IMMEDIATE")
        try:r=self._verify_locked();self._db.execute("COMMIT");return r
        except BaseException:self._db.execute("ROLLBACK");raise
    def append_many(self,events,*,expected_prev=None):
        # Bounded list only; no unbounded generator materialization.
        if type(events) not in (tuple,list) or not 1<=len(events)<=MAX_BATCH:raise ValueError("bounded batch required")
        typed=[]
        for pair in events:
            if type(pair) not in (tuple,list) or len(pair)!=2:raise ValueError("kind and payload required")
            kind,payload=pair;typed.append((kind,_typed(kind,payload)))
        self._db.execute("BEGIN IMMEDIATE")
        try:
            if self._version()!=self._dv:self._verify_locked()
            tail=self._db.execute("SELECT seq,hash FROM events ORDER BY seq DESC LIMIT 1").fetchone() or (0,GENESIS)
            if tail!=(self._seq,self._head):raise ValueError("journal advanced unexpectedly")
            if expected_prev is not None and expected_prev!=self._head:raise ValueError("journal advanced; reopen")
            seq,prev=self._seq,self._head
            ts=datetime.now(timezone.utc).isoformat()
            for kind,body in typed:
                seq+=1;h=Journal._hash(seq,ts,kind,body,prev)
                self._db.execute("INSERT INTO events VALUES(?,?,?,?,?,?)",(seq,ts,kind,body,prev,h))
                if seq%SEGMENT_SIZE==0:self._db.execute("INSERT INTO segments VALUES(?,?)",(seq,h))
                prev=h
            self._db.execute("COMMIT");self._seq=seq;self._head=prev;return seq,prev
        except BaseException:self._db.execute("ROLLBACK");raise
