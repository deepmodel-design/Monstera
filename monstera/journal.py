"""Append-only application journal with tamper-evident hash chain, not tamper proof."""
import sqlite3, hashlib, json
from datetime import datetime, timezone
from .contracts import canonical
GENESIS="0"*64

class Journal:
    def __init__(self,path):
        self.db=sqlite3.connect(path)
        try:
            self.db.execute("PRAGMA foreign_keys=ON")
            self.db.execute("CREATE TABLE IF NOT EXISTS journal(seq INTEGER PRIMARY KEY, ts TEXT NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL, prev TEXT NOT NULL, hash TEXT NOT NULL UNIQUE)")
            for op in ("UPDATE","DELETE"):
                self.db.execute(f"CREATE TRIGGER IF NOT EXISTS journal_no_{op.lower()} BEFORE {op} ON journal BEGIN SELECT RAISE(ABORT, 'append only'); END")
            self.db.commit()
        except BaseException:
            # A constructor failure has no caller-owned Journal to close.
            # Windows retains the database handle while the traceback lives;
            # release it before rethrowing so private staging can be removed.
            self.db.close()
            raise
    @staticmethod
    def _hash(seq,ts,kind,payload,prev):
        return hashlib.sha256(canonical([seq,ts,kind,payload,prev]).encode()).hexdigest()
    def append(self,kind,payload,*,expected_prev=None):
        if not kind: raise ValueError("event kind required")
        body=canonical(payload)
        self.db.execute("BEGIN IMMEDIATE")
        try:
            if not self.verify(): raise ValueError("journal integrity failure")
            old=self.db.execute("SELECT seq,hash FROM journal ORDER BY seq DESC LIMIT 1").fetchone()
            seq,prev=(old[0]+1,old[1]) if old else (1,GENESIS)
            if expected_prev is not None and prev!=expected_prev: raise ValueError("journal advanced; reopen state")
            ts=datetime.now(timezone.utc).isoformat()
            h=self._hash(seq,ts,kind,body,prev)
            self.db.execute("INSERT INTO journal VALUES(?,?,?,?,?,?)",(seq,ts,kind,body,prev,h))
            self.db.commit()
            return h
        except Exception:
            self.db.rollback(); raise
    def verify(self):
        prev=GENESIS
        for n,row in enumerate(self.db.execute("SELECT seq,ts,kind,payload,prev,hash FROM journal ORDER BY seq"),1):
            seq,ts,kind,body,p,h=row
            if seq!=n or p!=prev or h!=self._hash(seq,ts,kind,body,p): return False
            prev=h
        return True
    def close(self): self.db.close()
