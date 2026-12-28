"""Bounded durable single-writer local task queue. No scheduler is started here."""
from __future__ import annotations

from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
import json
import os
import re
import sqlite3
import stat
import threading
import uuid
from pathlib import Path
from .execution import LeaseLost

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
        fd = os.open(self.path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError("QUEUE_NOT_REGULAR")
            os.fchmod(fd, 0o600)
        finally:
            os.close(fd)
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
                    error_code TEXT, result TEXT, progress TEXT, started_at TEXT, finished_at TEXT,
                    commit_started INTEGER NOT NULL DEFAULT 0, retry_of TEXT
                );
                CREATE TABLE IF NOT EXISTS task_events(
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT NOT NULL,
                    at TEXT NOT NULL, state TEXT NOT NULL, code TEXT
                );
                CREATE TABLE IF NOT EXISTS task_dependencies(
                    task_id TEXT NOT NULL, depends_on TEXT NOT NULL,
                    PRIMARY KEY(task_id, depends_on)
                );
                CREATE TABLE IF NOT EXISTS source_settings(
                    source_id TEXT PRIMARY KEY, display_name TEXT NOT NULL,
                    accept_new_tasks INTEGER NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS source_setting_events(
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT, source_id TEXT NOT NULL,
                    display_name TEXT NOT NULL, accept_new_tasks INTEGER NOT NULL, at TEXT NOT NULL
                );
            """)
            columns={row[1] for row in db.execute("PRAGMA table_info(tasks)")}
            for column, kind in (("progress","TEXT"),("started_at","TEXT"),("finished_at","TEXT"),("commit_started","INTEGER NOT NULL DEFAULT 0"),("retry_of","TEXT")):
                if column not in columns: db.execute(f"ALTER TABLE tasks ADD COLUMN {column} {kind}")
            db.execute("CREATE INDEX IF NOT EXISTS tasks_created_order ON tasks(created_at DESC,task_id DESC)")
            db.execute("CREATE INDEX IF NOT EXISTS tasks_state_lease ON tasks(state,lease_until)")
            db.execute("CREATE INDEX IF NOT EXISTS tasks_retry_parent ON tasks(retry_of)")
            db.execute("CREATE INDEX IF NOT EXISTS task_events_state_id ON task_events(state,event_id)")
            db.execute('BEGIN IMMEDIATE')
            now=_stamp(_now())
            self._recover_expired(db, now, 'RECOVERED_ON_RESTART')

    @staticmethod
    def _recover_expired(db, stamp, code):
        """Called under BEGIN IMMEDIATE; never reclaim an active commit fence."""
        rows=db.execute("""SELECT task_id,state,cancel_requested FROM tasks
                           WHERE (state='running' AND (lease_until IS NULL OR lease_until<?))
                              OR (state IN ('queued','paused') AND cancel_requested=1)""",(stamp,)).fetchall()
        for row in rows:
            state='cancelled' if row['cancel_requested'] else 'queued'
            db.execute("""UPDATE tasks SET state=?,lease_until=NULL,commit_started=0,updated_at=?,
                          finished_at=CASE WHEN ?='cancelled' THEN ? ELSE NULL END
                          WHERE task_id=? AND state=?""",
                       (state,stamp,state,stamp,row['task_id'],row['state']))
            db.execute("INSERT INTO task_events(task_id,at,state,code) VALUES(?,?,?,?)",
                       (row['task_id'],stamp,state,'USER_CANCELLED' if state=='cancelled' else code))

    def _db(self):
        db = sqlite3.connect(self.path, timeout=10, isolation_level="IMMEDIATE")
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("PRAGMA busy_timeout=10000")
        for suffix in ("-wal", "-shm"):
            sidecar=Path(str(self.path)+suffix)
            if sidecar.exists() and not sidecar.is_symlink(): os.chmod(sidecar,0o600,follow_symlinks=False)
        return db

    def enqueue(self, kind, payload, idempotency_key, *, depends_on=None, guard=None):
        if not isinstance(kind, str) or not _ID.fullmatch(kind): raise ValueError("TASK_KIND")
        if not isinstance(idempotency_key, str) or not _ID.fullmatch(idempotency_key): raise ValueError("IDEMPOTENCY_KEY")
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        if len(encoded.encode()) > self.max_payload_bytes: raise ValueError("PAYLOAD_LIMIT")
        now = _stamp(_now()); ident = uuid.uuid4().hex
        with self._lock, self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            if guard is not None:
                guard(db)
            previous = db.execute("SELECT * FROM tasks WHERE idempotency_key=?", (idempotency_key,)).fetchone()
            if previous:
                if previous["kind"] != kind or previous["payload"] != encoded: raise ValueError("IDEMPOTENCY_CONFLICT")
                dependency = db.execute("SELECT depends_on FROM task_dependencies WHERE task_id=?", (previous["task_id"],)).fetchone()
                if (dependency[0] if dependency else None) != depends_on: raise ValueError("IDEMPOTENCY_CONFLICT")
                return self._public(previous), False
            if depends_on is not None and (not isinstance(depends_on, str) or
                    not db.execute("SELECT 1 FROM tasks WHERE task_id=?", (depends_on,)).fetchone()):
                raise ValueError("TASK_DEPENDENCY_UNKNOWN")
            if kind in ('LOCAL_FULL','LOCAL_INCREMENTAL'):
                setting=db.execute("SELECT accept_new_tasks FROM source_settings WHERE source_id='tdx-local'").fetchone()
                if setting and not setting[0]: raise PermissionError('SOURCE_DISABLED')
            pending = db.execute("SELECT count(*) FROM tasks WHERE state IN ('queued','running','paused')").fetchone()[0]
            if pending >= self.max_pending: raise OverflowError("QUEUE_FULL")
            db.execute("INSERT INTO tasks(task_id,idempotency_key,kind,payload,state,created_at,updated_at,next_attempt_at) VALUES(?,?,?,?,?,?,?,?)",
                       (ident,idempotency_key,kind,encoded,"queued",now,now,now))
            db.execute("INSERT INTO task_events(task_id,at,state) VALUES(?,?,?)", (ident,now,"queued"))
            if depends_on is not None:
                db.execute("INSERT INTO task_dependencies VALUES(?,?)", (ident, depends_on))
            created = db.execute("SELECT * FROM tasks WHERE task_id=?", (ident,)).fetchone()
            return self._public(created), True

    def source_settings(self):
        with closing(self._db()) as db:
            row=db.execute("SELECT display_name,accept_new_tasks,updated_at FROM source_settings WHERE source_id='tdx-local'").fetchone()
            return dict(row,accept_new_tasks=bool(row['accept_new_tasks'])) if row else {'display_name':'通达信本地日线','accept_new_tasks':True,'updated_at':None}

    def update_source_settings(self, name, accept_new_tasks):
        if not isinstance(name,str) or not 1<=len(name.strip())<=60 or type(accept_new_tasks) is not bool:
            raise ValueError('SOURCE_SETTINGS_INVALID')
        with self._lock,self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            stamp=_stamp(_now())
            db.execute("INSERT INTO source_settings VALUES('tdx-local',?,?,?) ON CONFLICT(source_id) DO UPDATE SET display_name=excluded.display_name,accept_new_tasks=excluded.accept_new_tasks,updated_at=excluded.updated_at",
                       (name.strip(),int(accept_new_tasks),stamp))
            db.execute("INSERT INTO source_setting_events(source_id,display_name,accept_new_tasks,at) VALUES('tdx-local',?,?,?)",
                       (name.strip(),int(accept_new_tasks),stamp))
        return self.source_settings()

    @staticmethod
    def _public(row):
        if row is None:return None
        value=dict(row)
        for field in ('payload','progress','result'):
            if value.get(field) is not None:
                try:value[field]=json.loads(value[field])
                except (TypeError,ValueError): value[field]=None
        return value

    def get(self, task_id):
        with closing(self._db()) as db:
            row = db.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
            return self._public(row)

    def claim(self):
        with self._lock, self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            # Timestamp after obtaining the cross-process write lock; computing
            # it before a blocked BEGIN can incorrectly preserve an expired lease.
            now = _now(); stamp = _stamp(now)
            self._recover_expired(db, stamp, 'LEASE_EXPIRED')
            blocked = db.execute("""SELECT DISTINCT t.task_id FROM tasks t JOIN task_dependencies d ON d.task_id=t.task_id
                JOIN tasks parent ON parent.task_id=d.depends_on WHERE t.state='queued' AND parent.state IN ('failed','cancelled')""").fetchall()
            for item in blocked:
                db.execute("UPDATE tasks SET state='failed',error_code='DEPENDENCY_FAILED',updated_at=?,finished_at=? WHERE task_id=?", (stamp,stamp,item[0]))
                db.execute("INSERT INTO task_events(task_id,at,state,code) VALUES(?,?,'failed','DEPENDENCY_FAILED')", (item[0],stamp))
            row = db.execute("""SELECT t.task_id FROM tasks t WHERE t.state='queued' AND t.cancel_requested=0 AND t.next_attempt_at<=?
                AND NOT EXISTS (SELECT 1 FROM task_dependencies d JOIN tasks parent ON parent.task_id=d.depends_on
                                WHERE d.task_id=t.task_id AND parent.state!='succeeded')
                ORDER BY t.created_at,t.task_id LIMIT 1""",(stamp,)).fetchone()
            if not row: db.commit(); return None
            ident=row[0]; until=_stamp(now+timedelta(seconds=self.lease_seconds))
            db.execute("UPDATE tasks SET state='running',attempts=attempts+1,lease_until=?,updated_at=?,started_at=COALESCE(started_at,?) WHERE task_id=? AND state='queued'",(until,stamp,stamp,ident))
            db.execute("INSERT INTO task_events(task_id,at,state) VALUES(?,?,?)",(ident,stamp,"running"))
            db.commit(); return self.get(ident)

    def heartbeat(self, task_id, attempt=None):
        with self._lock,self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            now=_now();stamp=_stamp(now)
            cur=db.execute("UPDATE tasks SET lease_until=?,updated_at=? WHERE task_id=? AND state='running' AND cancel_requested=0 AND lease_until>=? AND (? IS NULL OR attempts=?)",(_stamp(now+timedelta(seconds=self.lease_seconds)),stamp,task_id,stamp,attempt,attempt))
            return cur.rowcount == 1

    def lease_valid(self, task_id, attempt):
        """Read-only lease check suitable inside the held commit fence."""
        now=_stamp(_now())
        with closing(self._db()) as db:
            row=db.execute("SELECT state,cancel_requested,attempts,lease_until FROM tasks WHERE task_id=?",(task_id,)).fetchone()
            return bool(row and row['state']=='running' and not row['cancel_requested']
                        and row['attempts']==attempt and row['lease_until'] and row['lease_until']>=now)

    def cancel(self, task_id):
        with self._lock,self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            now=_stamp(_now())
            row=db.execute("SELECT state,commit_started FROM tasks WHERE task_id=?",(task_id,)).fetchone()
            if not row:return False
            if row[0] in ('succeeded','failed','cancelled'):return False
            if row[0]=='running':
                cur=db.execute("UPDATE tasks SET cancel_requested=1,updated_at=? WHERE task_id=? AND state='running' AND commit_started=0 AND cancel_requested=0",(now,task_id))
                return cur.rowcount==1
            else:
                cur=db.execute("UPDATE tasks SET state='cancelled',updated_at=?,finished_at=? WHERE task_id=? AND state IN ('queued','paused')",(now,now,task_id))
                if cur.rowcount!=1:return False
                db.execute("INSERT INTO task_events(task_id,at,state,code) VALUES(?,?,?,?)",(task_id,now,'cancelled','USER_CANCELLED'))
                return True

    def finish(self, task_id, *, result=None, error_code=None, retry_after_seconds=None, attempt=None):
        if error_code is not None and (not isinstance(error_code,str) or not _CODE.fullmatch(error_code)):
            error_code='WORKER_ERROR'
        if retry_after_seconds is not None and (type(retry_after_seconds) is not int or not 0<=retry_after_seconds<=86400):
            raise ValueError('RETRY_DELAY')
        encoded=None if result is None else json.dumps(result,sort_keys=True,separators=(',',':'))
        if encoded is not None and len(encoded.encode())>self.max_payload_bytes: raise ValueError('RESULT_LIMIT')
        with self._lock,self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            now=_now();stamp=_stamp(now)
            row=db.execute("SELECT state,cancel_requested,attempts,lease_until,commit_started FROM tasks WHERE task_id=?",(task_id,)).fetchone()
            if (not row or row['state']!='running' or (attempt is not None and row['attempts']!=attempt)
                    or (not row['commit_started'] and (not row['lease_until'] or _parse(row['lease_until']) < now))):
                return False
            if error_code=='TASK_CANCELLED' or row['cancel_requested']: state,code='cancelled',('USER_CANCELLED' if row['cancel_requested'] else 'TASK_CANCELLED')
            elif error_code and retry_after_seconds is not None: state,code='queued',error_code
            elif error_code: state,code='failed',error_code
            else: state,code='succeeded',None
            next_at=_stamp(now+timedelta(seconds=retry_after_seconds or 0))
            db.execute("UPDATE tasks SET state=?,updated_at=?,lease_until=NULL,error_code=?,result=?,next_attempt_at=?,commit_started=CASE WHEN ?='queued' THEN 0 ELSE commit_started END,finished_at=CASE WHEN ? IN ('succeeded','failed','cancelled') THEN ? ELSE NULL END WHERE task_id=?",(state,stamp,code,encoded,next_at,state,state,stamp,task_id))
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

    def list(self, limit=100, offset=0, *, kinds=None):
        if type(limit) is not int or not 1<=limit<=500 or type(offset) is not int or offset<0: raise ValueError("TASK_LIMIT")
        if kinds is not None and (not isinstance(kinds,tuple) or not kinds or
                any(not isinstance(k,str) or not _ID.fullmatch(k) for k in kinds)):
            raise ValueError("TASK_KIND")
        where=" WHERE kind IN ("+','.join('?' for _ in kinds)+")" if kinds else ""
        args=tuple(kinds or ())+(limit,offset)
        with closing(self._db()) as db:return [self._public(r) for r in db.execute(
            "SELECT * FROM tasks"+where+" ORDER BY created_at DESC,task_id DESC LIMIT ? OFFSET ?",args)]

    def statistics(self):
        with closing(self._db()) as db:
            db.execute('BEGIN')
            counts={row[0]:row[1] for row in db.execute('SELECT state,count(*) FROM tasks GROUP BY state')}
            expired=db.execute("SELECT count(*) FROM tasks WHERE state='running' AND (lease_until IS NULL OR lease_until<?)",(_stamp(_now()),)).fetchone()[0]
        return {'states':counts,'total':sum(counts.values()),'expired_leases':expired}

    def begin_commit(self, task_id, attempt):
        now=_now();stamp=_stamp(now)
        with self._lock,self._db() as db:
            cur=db.execute("UPDATE tasks SET commit_started=1,updated_at=? WHERE task_id=? AND state='running' AND cancel_requested=0 AND attempts=? AND lease_until>=? AND commit_started=0",(stamp,task_id,attempt,stamp))
            return cur.rowcount==1

    @contextmanager
    def commit_fence(self, task_id, attempt, *, final=True):
        """Hold the queue's cross-process write lock across a DayStore commit."""
        with self._lock, self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            now=_now();stamp=_stamp(now)
            row=db.execute("SELECT state,cancel_requested,attempts,lease_until FROM tasks WHERE task_id=?",(task_id,)).fetchone()
            if (not row or row['state']!='running' or row['cancel_requested'] or row['attempts']!=attempt
                    or not row['lease_until'] or _parse(row['lease_until'])<now):
                db.rollback()
                raise LeaseLost()
            cur=db.execute("UPDATE tasks SET commit_started=1,updated_at=? WHERE task_id=? AND state='running' AND attempts=? AND cancel_requested=0",
                           (stamp,task_id,attempt))
            if cur.rowcount!=1:
                db.rollback()
                raise LeaseLost()
            try:
                # Reserve a full lease window for the synchronous DayStore
                # transaction. While this transaction is held, competing
                # claimers block on SQLite's write lock.
                db.execute("UPDATE tasks SET lease_until=? WHERE task_id=? AND attempts=?",
                           (_stamp(now+timedelta(seconds=self.lease_seconds)),task_id,attempt))
                yield
            except BaseException:
                db.rollback()
                raise
            else:
                if not final:
                    db.execute("UPDATE tasks SET commit_started=0 WHERE task_id=? AND attempts=?",(task_id,attempt))
                db.commit()

    def retry(self, task_id):
        # One transaction serializes state validation, deterministic-key
        # lookup and child creation. This also avoids a visible child whose
        # retry_of link has not yet been written by a second statement.
        with self._lock,self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            previous=db.execute('SELECT * FROM tasks WHERE task_id=?',(task_id,)).fetchone()
            if not previous or (previous['state']!='failed' and not (previous['kind']=='PROVIDER_INGEST' and previous['state']=='cancelled')):raise ValueError('TASK_NOT_RETRYABLE')
            key='retry-'+task_id
            existing=db.execute('SELECT * FROM tasks WHERE idempotency_key=?',(key,)).fetchone()
            if existing:
                if (existing['retry_of']!=task_id or existing['kind']!=previous['kind']
                        or existing['payload']!=previous['payload']):
                    raise ValueError('RETRY_IDEMPOTENCY_CONFLICT')
                return self._public(existing),False
            if previous['kind'] in ('LOCAL_FULL','LOCAL_INCREMENTAL'):
                setting=db.execute("SELECT accept_new_tasks FROM source_settings WHERE source_id='tdx-local'").fetchone()
                if setting and not setting[0]:raise PermissionError('SOURCE_DISABLED')
            pending=db.execute("SELECT count(*) FROM tasks WHERE state IN ('queued','running','paused')").fetchone()[0]
            if pending>=self.max_pending:raise OverflowError('QUEUE_FULL')
            now=_stamp(_now());ident=uuid.uuid4().hex
            db.execute('INSERT INTO tasks(task_id,idempotency_key,kind,payload,state,created_at,updated_at,next_attempt_at,retry_of) VALUES(?,?,?,?,?,?,?,?,?)',
                       (ident,key,previous['kind'],previous['payload'],'queued',now,now,now,task_id))
            dependency=db.execute("SELECT depends_on FROM task_dependencies WHERE task_id=?", (task_id,)).fetchone()
            if dependency:
                parent = dependency[0]
                # Follow the parent's explicit retry chain. A new child attempt
                # must still wait for the latest parent attempt to succeed.
                for _ in range(1000):
                    child = db.execute("SELECT task_id FROM tasks WHERE retry_of=?", (parent,)).fetchone()
                    if not child:
                        break
                    parent = child[0]
                else:
                    raise ValueError("TASK_RETRY_CHAIN_LIMIT")
                db.execute("INSERT INTO task_dependencies VALUES(?,?)",(ident,parent))
            db.execute("INSERT INTO task_events(task_id,at,state,code) VALUES(?,?,?,?)",(ident,now,'queued','MANUAL_RETRY'))
            created=db.execute('SELECT * FROM tasks WHERE task_id=?',(ident,)).fetchone()
            return self._public(created),True

    def set_progress(self, task_id, value, attempt=None):
        encoded=json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True)
        if len(encoded.encode())>self.max_payload_bytes: raise ValueError("PROGRESS_LIMIT")
        with self._lock,self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            stamp=_stamp(_now())
            cur=db.execute("UPDATE tasks SET progress=?,updated_at=? WHERE task_id=? AND state='running' AND lease_until>=? AND (? IS NULL OR attempts=?)",(encoded,stamp,task_id,stamp,attempt,attempt))
            return cur.rowcount==1

    def abandon(self, task_id, attempt):
        """Return interrupted work to the queue, preserving a user's cancel request."""
        with self._lock,self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            stamp=_stamp(_now())
            row=db.execute("SELECT cancel_requested,commit_started FROM tasks WHERE task_id=? AND state='running' AND attempts=?",(task_id,attempt)).fetchone()
            if not row:return False
            if row['commit_started']:return False
            state='cancelled' if row['cancel_requested'] else 'queued'
            cur=db.execute("UPDATE tasks SET state=?,lease_until=NULL,commit_started=0,updated_at=?,finished_at=CASE WHEN ?='cancelled' THEN ? ELSE NULL END WHERE task_id=? AND state='running' AND attempts=? AND commit_started=0",(state,stamp,state,stamp,task_id,attempt))
            if cur.rowcount!=1:return False
            db.execute("INSERT INTO task_events(task_id,at,state,code) VALUES(?,?,?,?)",(task_id,stamp,state,'USER_CANCELLED' if state=='cancelled' else 'WORKER_STOPPED'))
            return True

    def events(self, task_id):
        with closing(self._db()) as db:return [dict(r) for r in db.execute("SELECT * FROM task_events WHERE task_id=? ORDER BY event_id",(task_id,))]
