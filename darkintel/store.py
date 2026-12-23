"""SQLite evidence store: runs, receipts (raw source bytes) and findings."""
import hashlib
import zlib
import gzip
import json
import os
from pathlib import Path
import sqlite3
import stat
import threading

LOCK = threading.Lock()

SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS runs(
 id INTEGER PRIMARY KEY, case_sha256 TEXT, case_id TEXT, plan_sha256 TEXT, started TEXT, finished TEXT,
 version TEXT, probes TEXT, via TEXT);
CREATE TABLE IF NOT EXISTS receipts(
 id INTEGER PRIMARY KEY, run INTEGER REFERENCES runs, probe TEXT, target TEXT, url TEXT, method TEXT,
 status INTEGER, fetched TEXT, sha256 TEXT, body BLOB, error TEXT, via TEXT, headers TEXT);
CREATE TABLE IF NOT EXISTS findings(
 id INTEGER PRIMARY KEY, run INTEGER REFERENCES runs, probe TEXT, target TEXT, verdict TEXT,
 summary TEXT, detail TEXT, receipts TEXT);
CREATE INDEX IF NOT EXISTS receipt_run ON receipts(run);
CREATE INDEX IF NOT EXISTS finding_run ON findings(run);
"""


def default_dir(name="darkintel-review"):
    if os.name == "nt":
        local = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
        return Path(local) / name
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / name


def redirected(path):
    """Reject links and Windows reparse points, including directory junctions."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def open_store(directory):
    directory = Path(directory).expanduser()
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    st = directory.stat()
    if redirected(directory):
        raise PermissionError("Choose a local store directory without links or junctions.")
    if os.name != "nt" and (st.st_uid != os.getuid() or st.st_mode & 0o077):
        raise PermissionError(f"{directory} must be a private directory you own (chmod 700).")
    path = directory / "darkintel.db"
    if redirected(path):
        raise PermissionError("The store cannot be a symbolic link.")
    db = sqlite3.connect(path, timeout=10, check_same_thread=False)
    if os.name != "nt":
        path.chmod(0o600)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    return db


def new_run(db, case, plan_sha, probes, via, version, started):
    with LOCK, db:
        return db.execute("INSERT INTO runs(case_sha256,case_id,plan_sha256,started,version,probes,via) VALUES(?,?,?,?,?,?,?)",
                          (case.sha256, case.meta.get("id", ""), plan_sha, started, version, json.dumps(probes), via)).lastrowid


def safe_headers(headers):
    return {k.lower(): v for k, v in headers.items()
            if k.lower() in {"content-type", "content-range", "date", "retry-after", "last-modified"}}


def add_receipt(db, run, probe, target, r):
    digest = hashlib.sha256(r.body).hexdigest()
    if r.sha256 and digest != r.sha256:
        raise ValueError("Receipt digest mismatch.")
    with LOCK, db:
        return db.execute("""INSERT INTO receipts(run,probe,target,url,method,status,fetched,sha256,body,error,via,headers)
                             VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                          (run, probe, target, r.url, r.method, r.status, r.fetched, digest,
                           gzip.compress(r.body, 3) if r.body else b"", r.error, r.via, json.dumps(safe_headers(r.headers)))).lastrowid


def add_finding(db, run, probe, target, verdict, summary, detail=None, receipts=()):
    with LOCK, db:
        db.execute("INSERT INTO findings(run,probe,target,verdict,summary,detail,receipts) VALUES(?,?,?,?,?,?,?)",
                   (run, probe, target, verdict, summary, json.dumps(detail or {}, default=str), json.dumps(list(receipts))))


def finish_run(db, run, finished):
    with LOCK, db:
        db.execute("UPDATE runs SET finished=? WHERE id=?", (finished, run))


def latest_run(db, case_sha):
    row = db.execute("SELECT * FROM runs WHERE case_sha256=? AND finished IS NOT NULL ORDER BY id DESC LIMIT 1",
                     (case_sha,)).fetchone()
    return dict(row) if row else None


def run_data(db, run):
    findings = [dict(r, detail=json.loads(r["detail"]), receipts=json.loads(r["receipts"]))
                for r in db.execute("SELECT * FROM findings WHERE run=? ORDER BY id", (run,))]
    receipts = [dict(r, headers=safe_headers(json.loads(r["headers"] or "{}")))
                for r in db.execute("SELECT id,probe,target,url,method,status,fetched,sha256,error,via,headers FROM receipts WHERE run=? ORDER BY id", (run,))]
    return findings, receipts


def receipt_body(db, rid):
    row = db.execute("SELECT body,sha256 FROM receipts WHERE id=?", (rid,)).fetchone()
    if not row:
        raise ValueError("Missing receipt.")
    try:
        body = gzip.decompress(row["body"]) if row["body"] else b""
    except (OSError, EOFError, zlib.error) as exc:
        raise ValueError("Unreadable compressed receipt.") from exc
    if hashlib.sha256(body).hexdigest() != row["sha256"]:
        raise ValueError(f"Receipt {rid} failed its SHA-256 check.")
    return body
