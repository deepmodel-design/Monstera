"""Review-only caller-retained receipt and explicit crash recovery for typed QA journals.

Two distinct named files are required, in distinct directories. No shared-store
rollback protection against an attacker who can rewrite both stores is claimed.
A prepared digest binds the exact intended typed event bodies, not a fabricated
fill result. Recovery never appends or automatically retries a transaction.
"""
import hashlib, json, sqlite3, uuid
from contextlib import contextmanager
from pathlib import Path
from .contracts import canonical
from .typed_fixture_journal import TypedFixtureJournal, _receipt, _body, _path, MAX_BATCH

RECEIPT_NAME = "fictional-typed-receipt.sqlite3"
SCHEMA = """CREATE TABLE receipt(singleton INTEGER PRIMARY KEY CHECK(singleton=1),
    value TEXT NOT NULL, intent TEXT);"""

def _digest(events):
    h=hashlib.sha256();n=0
    for kind,raw in events:
        h.update(canonical([kind,raw]).encode());h.update(b'\n');n+=1
    return {"count":n,"sha256":h.hexdigest()}

def _prepare(events):
    if type(events) not in (tuple,list) or not 1<=len(events)<=MAX_BATCH:
        raise ValueError("bounded list required")
    rows=[]
    for pair in events:
        if type(pair) not in (tuple,list) or len(pair)!=2:raise ValueError("kind and payload required")
        k,p=pair;rows.append((k,_body(k,p)))
    return rows

class TypedReceiptStore:
    def __init__(self,journal_path,receipt_path,*,create=False,disk_state=False):
        if type(disk_state) is not bool:raise ValueError("explicit disk-state mode required")
        self._disk_state=disk_state
        self.journal_path=_path(journal_path);self._journal=None;self._journal_identity=None
        self.path=Path(receipt_path).absolute()
        if self.path.name!=RECEIPT_NAME or self.path.is_symlink() or any(p.is_symlink() for p in self.path.parents):
            raise ValueError("named independent receipt store required")
        if self.path.parent==self.journal_path.parent:
            raise ValueError("receipt and journal must use distinct directories")
        if create:
            if self.path.exists() or self.journal_path.exists():
                raise ValueError("refuse to replace existing receipt or journal")
            with TypedFixtureJournal(self.journal_path,create=True,disk_state=self._disk_state) as j:r=j.receipt()
            with self.path.open("xb"):pass
            with self._connect() as db:
                db.executescript(SCHEMA)
                db.execute("INSERT INTO receipt VALUES(1,?,NULL)",(canonical(r),))
        elif not self.path.is_file() or not self.journal_path.is_file():
            raise ValueError("receipt or journal missing; no automatic rebind")

    @contextmanager
    def _connect(self):
        db=sqlite3.connect(self.path,timeout=30,isolation_level=None)
        try:
            db.execute("PRAGMA synchronous=FULL")
            yield db
        finally:
            db.close()

    def _read(self,db):
        rows=db.execute("SELECT singleton,value,intent FROM receipt").fetchall()
        if len(rows)!=1 or rows[0][0]!=1:raise ValueError("invalid receipt store")
        r=_receipt(json.loads(rows[0][1]))
        i=json.loads(rows[0][2]) if rows[0][2] else None
        if i is not None and (type(i) is not dict or set(i)!={"count","sha256","nonce"} or
            type(i["count"]) is not int or not 1<=i["count"]<=MAX_BATCH or
            type(i["nonce"]) is not str or len(i["nonce"])!=32 or any(c not in "0123456789abcdef" for c in i["nonce"]) or
            type(i["sha256"]) is not str or len(i["sha256"])!=64 or any(c not in "0123456789abcdef" for c in i["sha256"])):
            raise ValueError("invalid pending intent")
        return r,i

    def close(self):
        if self._journal is not None:
            self._journal.close();self._journal=None;self._journal_identity=None

    def __enter__(self):return self
    def __exit__(self,*args):self.close()

    def _file_identity(self):
        st=_path(self.journal_path).stat()
        return (st.st_dev,st.st_ino)

    def _assert_same_file(self):
        if self._journal_identity!=self._file_identity():
            self.close();raise ValueError("journal path replaced while cached")

    def _journal_for(self,r):
        # Cache only a journal opened against the exact independent receipt.
        # SQLite data_version and tail verification still guard every transaction.
        if self._journal is None or self._journal.receipt()!=r:
            self.close();identity=self._file_identity()
            self._journal=TypedFixtureJournal(self.journal_path,receipt=r,disk_state=self._disk_state);self._journal_identity=identity
        self._assert_same_file()
        return self._journal

    def _check_current(self,r):
        j=self._journal_for(r)
        j._db.execute("BEGIN IMMEDIATE")
        try:j._check_locked();j._db.execute("COMMIT")
        except BaseException:
            if j._db.in_transaction:j._db.execute("ROLLBACK")
            self.close();raise

    def receipt(self):
        with self._connect() as db:return self._read(db)[0]

    def append(self,events,*,expected_receipt):
        """Persist intent before touching the journal; finalize only after append commits."""
        rows=_prepare(events);intent={**_digest(rows),"nonce":uuid.uuid4().hex};expected=_receipt(expected_receipt)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            r,pending=self._read(db)
            if pending is not None:raise ValueError("pending intent; explicit recovery required")
            if r!=expected:raise ValueError("stale independent receipt")
            # Check existing journal before authorizing a new intent.
            self._check_current(r)
            db.execute("UPDATE receipt SET intent=? WHERE singleton=1",(canonical(intent),))
            db.execute("COMMIT")
        # Reacquire the independent lock before appending; a concurrent recovery
        # that cleared this pending intent must fail the compare below.
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            cur,pending=self._read(db)
            if cur!=r or pending!=intent:raise ValueError("intent changed; no append")
            j=self._journal_for(r)
            try:advanced=j.append_many([(k,json.loads(raw)) for k,raw in rows],expected_receipt=r)
            except BaseException:self.close();raise
            self._assert_same_file()
            db.execute("UPDATE receipt SET value=?,intent=NULL WHERE singleton=1",(canonical(advanced),))
            db.execute("COMMIT")
            return advanced

    def backup(self,destination,*,expected_receipt):
        """Cold-verifiable two-file snapshot under authority + journal write locks.

        A destination is never reused or overwritten. Interrupted/failed snapshots
        remain untrusted and must not be adopted. A separate expected receipt is
        required to restore; backing both files up is not anti-admin security.
        """
        expected=_receipt(expected_receipt);root=Path(destination).absolute()
        if root.exists() or root.is_symlink() or any(p.is_symlink() for p in root.parents):
            raise ValueError("fresh snapshot directory required")
        if self.path.parent in root.parents or self.journal_path.parent in root.parents:
            # A separate backup subtree is okay only if disjoint from actual stores.
            raise ValueError("snapshot must be separate from source directories")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE");r,pending=self._read(db)
            if r!=expected or pending is not None:raise ValueError("stale receipt or pending intent; no snapshot")
            j=self._journal_for(r);j._db.execute("BEGIN IMMEDIATE")
            try:
                j._check_locked();self._assert_same_file()
                root.mkdir();(root/'journal').mkdir();(root/'authority').mkdir()
                jp=root/'journal'/self.journal_path.name;rp=root/'authority'/self.path.name
                # Readers acquire a consistent snapshot while reserved writer
                # locks prevent others from advancing the two source stores.
                for source,target in ((self.journal_path,jp),(self.path,rp)):
                    src=sqlite3.connect(source,timeout=30);dst=sqlite3.connect(target,timeout=30)
                    try:
                        src.backup(dst)
                        if dst.execute("PRAGMA integrity_check").fetchone()[0]!="ok":raise ValueError("snapshot integrity failed")
                    finally:src.close();dst.close()
                self._assert_same_file()
                with TypedReceiptStore(jp,rp,disk_state=self._disk_state) as copied:
                    with copied._connect() as cdb:
                        actual,p=copied._read(cdb)
                        if actual!=r or p is not None:raise ValueError("snapshot receipt mismatch")
                    with TypedFixtureJournal(jp,receipt=r,disk_state=self._disk_state) as check:check.verify_full()
                j._db.execute("COMMIT");db.execute("COMMIT")
                return {"receipt":r,"journal":str(jp),"authority":str(rp)}
            except BaseException:
                if j._db is not None and j._db.in_transaction:j._db.execute("ROLLBACK")
                self.close();raise

    @classmethod
    def restore_snapshot(cls,snapshot,destination,*,expected_receipt,disk_state=False):
        """Verify the caller's latest retained receipt, then copy to a new pair."""
        snapshot=Path(snapshot)
        with cls(snapshot/'journal'/'fictional-typed-journal.sqlite3',snapshot/'authority'/RECEIPT_NAME,disk_state=disk_state) as source:
            return source.backup(destination,expected_receipt=expected_receipt)

    def recover(self,*,expected_receipt):
        """Explicitly resolve a prepared intent without replaying its requested append."""
        expected=_receipt(expected_receipt);self.close()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE");r,pending=self._read(db)
            if r!=expected:raise ValueError("stale independent receipt")
            if pending is None:raise ValueError("no prepared intent; cannot adopt arbitrary advancement")
            with TypedFixtureJournal(self.journal_path,receipt=r,recover=True,disk_state=self._disk_state) as j:
                j._db.execute("BEGIN IMMEDIATE")
                try:
                    j._check_locked();advanced=j.receipt()
                    if advanced==r:
                        # No committed append; explicit recovery clears the intent.
                        outcome="not_committed"
                    else:
                        suffix=j._db.execute("SELECT kind,body FROM events WHERE seq>? ORDER BY seq",(r["count"],))
                        if advanced["count"]-r["count"]!=pending["count"] or _digest(suffix)!={k:pending[k] for k in ("count","sha256")}:
                            raise ValueError("advanced journal does not match prepared intent")
                        outcome="committed"
                    db.execute("UPDATE receipt SET value=?,intent=NULL WHERE singleton=1",(canonical(advanced),))
                    db.execute("COMMIT")
                    j._db.execute("COMMIT")
                except BaseException:
                    if j._db.in_transaction:j._db.execute("ROLLBACK")
                    raise
            return {"outcome":outcome,"receipt":advanced}
