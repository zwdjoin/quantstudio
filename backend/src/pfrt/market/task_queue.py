"""Bounded durable single-writer local task queue. No scheduler is started here."""
from __future__ import annotations

from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
import re
import sqlite3
import threading
import uuid
from pathlib import Path

_STATES = frozenset(("queued", "running", "paused", "succeeded", "failed", "cancelled"))
_ID = re.compile(r"^[A-Za-z0-9_-]{1,96}$")
_CODE = re.compile(r"^[A-Z][A-Z0-9_]{0,63}$")


def _now():
    return datetime.now(timezone.utc)


def _stamp(value):
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _parse(value):
    return datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)


class TaskQueue:
    """Persistent task records; caller owns worker lifecycle and execution policy."""
    def __init__(self, path, *, max_pending=128, max_payload_bytes=16384, lease_seconds=60):
        if type(max_pending) is not int or not 1 <= max_pending <= 10000:
            raise ValueError("MAX_PENDING")
        if type(max_payload_bytes) is not int or not 1 <= max_payload_bytes <= 1048576:
            raise ValueError("MAX_PAYLOAD")
        if type(lease_seconds) is not int or not 1 <= lease_seconds <= 3600:
            raise ValueError("LEASE_SECONDS")
        self.path = Path(path).absolute()
        if self.path.is_symlink():
            raise ValueError("QUEUE_SYMLINK")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.max_pending, self.max_payload_bytes, self.lease_seconds = max_pending, max_payload_bytes, lease_seconds
        self._lock = threading.RLock()
        with self._db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS tasks(
                    task_id TEXT PRIMARY KEY, idempotency_key TEXT NOT NULL UNIQUE,
                    kind TEXT NOT NULL, payload TEXT NOT NULL, state TEXT NOT NULL,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0, next_attempt_at TEXT NOT NULL,
                    lease_until TEXT, cancel_requested INTEGER NOT NULL DEFAULT 0,
                    error_code TEXT, result TEXT
                );
                CREATE TABLE IF NOT EXISTS task_events(
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT NOT NULL,
                    at TEXT NOT NULL, state TEXT NOT NULL, code TEXT
                );
            """)
            db.execute("UPDATE tasks SET state='queued', lease_until=NULL, updated_at=? WHERE state='running'",
                       (_stamp(_now()),))
            db.execute("INSERT INTO task_events(task_id,at,state,code) SELECT task_id,updated_at,'queued','RECOVERED_ON_RESTART' FROM tasks WHERE state='queued' AND attempts>0")

    def _db(self):
        db = sqlite3.connect(self.path, timeout=10, isolation_level="IMMEDIATE")
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("PRAGMA busy_timeout=10000")
        return db

    def enqueue(self, kind, payload, idempotency_key):
        if not isinstance(kind, str) or not _ID.fullmatch(kind): raise ValueError("TASK_KIND")
        if not isinstance(idempotency_key, str) or not _ID.fullmatch(idempotency_key): raise ValueError("IDEMPOTENCY_KEY")
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        if len(encoded.encode()) > self.max_payload_bytes: raise ValueError("PAYLOAD_LIMIT")
        now = _stamp(_now()); ident = uuid.uuid4().hex
        with self._lock, self._db() as db:
            previous = db.execute("SELECT * FROM tasks WHERE idempotency_key=?", (idempotency_key,)).fetchone()
            if previous:
                if previous["kind"] != kind or previous["payload"] != encoded: raise ValueError("IDEMPOTENCY_CONFLICT")
                return dict(previous), False
            pending = db.execute("SELECT count(*) FROM tasks WHERE state IN ('queued','running','paused')").fetchone()[0]
            if pending >= self.max_pending: raise OverflowError("QUEUE_FULL")
            db.execute("INSERT INTO tasks(task_id,idempotency_key,kind,payload,state,created_at,updated_at,next_attempt_at) VALUES(?,?,?,?,?,?,?,?)",
                       (ident,idempotency_key,kind,encoded,"queued",now,now,now))
            db.execute("INSERT INTO task_events(task_id,at,state) VALUES(?,?,?)", (ident,now,"queued"))
            created = db.execute("SELECT * FROM tasks WHERE task_id=?", (ident,)).fetchone()
            return dict(created), True

    def get(self, task_id):
        with closing(self._db()) as db:
            row = db.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
            return dict(row) if row else None

    def claim(self):
        now = _now(); stamp = _stamp(now)
        with self._lock, self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT task_id FROM tasks WHERE state='queued' AND cancel_requested=0 ORDER BY created_at,task_id LIMIT 1").fetchone()
            if row and _parse(db.execute("SELECT next_attempt_at FROM tasks WHERE task_id=?",(row[0],)).fetchone()[0]) > now: row=None
            if not row: db.commit(); return None
            ident=row[0]; until=_stamp(now+timedelta(seconds=self.lease_seconds))
            db.execute("UPDATE tasks SET state='running',attempts=attempts+1,lease_until=?,updated_at=? WHERE task_id=? AND state='queued'",(until,stamp,ident))
            db.execute("INSERT INTO task_events(task_id,at,state) VALUES(?,?,?)",(ident,stamp,"running"))
            db.commit(); return self.get(ident)

    def heartbeat(self, task_id):
        now=_now(); stamp=_stamp(now)
        with self._lock,self._db() as db:
            cur=db.execute("UPDATE tasks SET lease_until=?,updated_at=? WHERE task_id=? AND state='running' AND cancel_requested=0",(_stamp(now+timedelta(seconds=self.lease_seconds)),stamp,task_id))
            return cur.rowcount == 1

    def cancel(self, task_id):
        now=_stamp(_now())
        with self._lock,self._db() as db:
            row=db.execute("SELECT state FROM tasks WHERE task_id=?",(task_id,)).fetchone()
            if not row:return False
            if row[0] in ('succeeded','failed','cancelled'):return False
            if row[0]=='running':
                db.execute("UPDATE tasks SET cancel_requested=1,updated_at=? WHERE task_id=?",(now,task_id))
            else:
                db.execute("UPDATE tasks SET state='cancelled',updated_at=? WHERE task_id=?",(now,task_id))
                db.execute("INSERT INTO task_events(task_id,at,state,code) VALUES(?,?,?,?)",(task_id,now,'cancelled','USER_CANCELLED'))
            return True

    def finish(self, task_id, *, result=None, error_code=None, retry_after_seconds=None):
        if error_code is not None and (not isinstance(error_code,str) or not _CODE.fullmatch(error_code)):
            error_code='WORKER_ERROR'
        if retry_after_seconds is not None and (type(retry_after_seconds) is not int or not 0<=retry_after_seconds<=86400):
            raise ValueError('RETRY_DELAY')
        encoded=None if result is None else json.dumps(result,sort_keys=True,separators=(',',':'))
        if encoded is not None and len(encoded.encode())>self.max_payload_bytes: raise ValueError('RESULT_LIMIT')
        now=_now(); stamp=_stamp(now)
        with self._lock,self._db() as db:
            row=db.execute("SELECT state,cancel_requested FROM tasks WHERE task_id=?",(task_id,)).fetchone()
            if not row or row['state']!='running':return False
            if row['cancel_requested']: state,code='cancelled','USER_CANCELLED'
            elif error_code and retry_after_seconds is not None: state,code='queued',error_code
            elif error_code: state,code='failed',error_code
            else: state,code='succeeded',None
            next_at=_stamp(now+timedelta(seconds=retry_after_seconds or 0))
            db.execute("UPDATE tasks SET state=?,updated_at=?,lease_until=NULL,error_code=?,result=?,next_attempt_at=? WHERE task_id=?",(state,stamp,code,encoded,next_at,task_id))
            db.execute("INSERT INTO task_events(task_id,at,state,code) VALUES(?,?,?,?)",(task_id,stamp,state,code))
            return True

    def pause(self, task_id):
        now=_stamp(_now())
        with self._lock,self._db() as db:
            cur=db.execute("UPDATE tasks SET state='paused',updated_at=?,lease_until=NULL WHERE task_id=? AND state='queued'",(now,task_id))
            if cur.rowcount:db.execute("INSERT INTO task_events(task_id,at,state) VALUES(?,?,?)",(task_id,now,'paused'))
            return cur.rowcount==1

    def resume(self, task_id):
        now=_stamp(_now())
        with self._lock,self._db() as db:
            cur=db.execute("UPDATE tasks SET state='queued',updated_at=?,next_attempt_at=? WHERE task_id=? AND state='paused'",(now,now,task_id))
            if cur.rowcount:db.execute("INSERT INTO task_events(task_id,at,state) VALUES(?,?,?)",(task_id,now,'queued'))
            return cur.rowcount==1

    def list(self, limit=100):
        if type(limit) is not int or not 1<=limit<=500: raise ValueError("TASK_LIMIT")
        with closing(self._db()) as db:return [dict(r) for r in db.execute("SELECT * FROM tasks ORDER BY created_at DESC LIMIT ?",(limit,))]

    def events(self, task_id):
        with closing(self._db()) as db:return [dict(r) for r in db.execute("SELECT * FROM task_events WHERE task_id=? ORDER BY event_id",(task_id,))]
