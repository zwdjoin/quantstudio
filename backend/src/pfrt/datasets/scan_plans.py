"""Durable TDX scan previews and execution through the existing operations queue."""
from contextlib import closing
import json
import re
import sqlite3
import uuid

from .day_store import fingerprint
from .tdx_scan import scan_tdx
from pfrt.market.execution import ExecutionResult

ID = re.compile(r'[a-f0-9]{32}\Z')


class ScanPlans:
    def __init__(self, queue):
        self.queue = queue

    @staticmethod
    def _schema(db):
        db.execute("""CREATE TABLE IF NOT EXISTS ops_scan_plans(
            id TEXT PRIMARY KEY, scan_hash TEXT NOT NULL, state TEXT NOT NULL,
            header TEXT NOT NULL, created_at TEXT NOT NULL)""")
        db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS ops_scan_active
            ON ops_scan_plans(scan_hash) WHERE state='ACTIVE'""")
        db.execute("""CREATE TABLE IF NOT EXISTS ops_scan_files(
            plan_id TEXT NOT NULL, file_id TEXT NOT NULL, content TEXT NOT NULL,
            PRIMARY KEY(plan_id,file_id))""")

    @staticmethod
    def _id(ident):
        if not isinstance(ident, str) or not ID.fullmatch(ident):
            raise ValueError('PLAN_ID_INVALID')

    def save(self, scan, context):
        from pfrt.market.execution import LeaseLost, TaskCancelled
        from pfrt.market.task_queue import _now, _stamp
        with closing(self.queue._db()) as db:
            db.execute('BEGIN IMMEDIATE')
            task = db.execute("SELECT state,cancel_requested,attempts,lease_until FROM tasks WHERE task_id=?",
                              (context.task_id,)).fetchone()
            if (not task or task['state'] != 'running' or task['attempts'] != context.generation
                    or not task['lease_until'] or task['lease_until'] < _stamp(_now())):
                raise LeaseLost()
            if task['cancel_requested']:
                raise TaskCancelled()
            self._schema(db)
            row = db.execute("SELECT id FROM ops_scan_plans WHERE scan_hash=? AND state='ACTIVE'",
                             (scan['plan_id'],)).fetchone()
            if row:
                db.commit()
                return row[0]
            ident = uuid.uuid4().hex
            header = {k:v for k,v in scan.items() if k != 'files'}
            header['scan_hash'] = header.pop('plan_id')
            db.execute('INSERT INTO ops_scan_plans VALUES(?,?,?,?,?)',
                       (ident, header['scan_hash'], 'ACTIVE', json.dumps(header), scan['created_at']))
            db.executemany('INSERT INTO ops_scan_files VALUES(?,?,?)',
                           ((ident, item['file_id'], json.dumps(item)) for item in scan['files']))
            db.commit()
            return ident

    def get(self, ident, *, offset=0, limit=100, all_files=False):
        self._id(ident)
        if offset < 0 or not 1 <= limit <= 500:
            raise ValueError('PLAN_PAGE_INVALID')
        with closing(self.queue._db()) as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='ops_scan_plans'").fetchone():
                raise KeyError('PLAN_NOT_FOUND')
            row = db.execute('SELECT state,header FROM ops_scan_plans WHERE id=?', (ident,)).fetchone()
            if not row:
                raise KeyError('PLAN_NOT_FOUND')
            header = json.loads(row['header'])
            sql = 'SELECT content FROM ops_scan_files WHERE plan_id=? ORDER BY file_id'
            args = (ident,)
            if not all_files:
                sql += ' LIMIT ? OFFSET ?'
                args += (limit, offset)
            files = [json.loads(r[0]) for r in db.execute(sql, args)]
            return dict(header, plan_id=ident, state=row['state'], files=files,
                        total=db.execute('SELECT count(*) FROM ops_scan_files WHERE plan_id=?',
                                         (ident,)).fetchone()[0])

    def execution_spec(self, ident, allow_historical):
        if type(allow_historical) is not bool:
            raise ValueError('PLAN_CONFIRMATION_INVALID')
        plan = self.get(ident, all_files=True)
        if plan['state'] != 'ACTIVE' or plan['discovery_warnings']:
            raise PermissionError('PLAN_NOT_ACTIVE')
        files = plan['files']
        if not files or all(f['change'] == 'UNCHANGED' for f in files):
            raise ValueError('PLAN_NO_CHANGES')
        for f in files:
            if (f['change'] not in ('NEW','MODIFIED','UNCHANGED','HISTORICAL_REVISION')
                    or (f['change'] != 'UNCHANGED' and f['quality'] != 'STRUCTURE_OK')
                    or not f['sha256']):
                raise PermissionError('PLAN_REQUIRES_REVIEW')
            if f['change'] == 'HISTORICAL_REVISION' and not allow_historical:
                raise PermissionError('HISTORICAL_CONFIRMATION_REQUIRED')
        hashes = {f['file_id']:f['sha256'] for f in files}
        return dict(baseline=plan['baseline_version'], source_fingerprint=fingerprint(['raw-v2', hashes, {}]))

    def cancel(self, ident, *, raw_root):
        from .catalog import external_root
        self._id(ident)
        # Serialize cancellation with task enqueue and the queue's publication fence.
        with self.queue._lock, closing(self.queue._db()) as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute("SELECT state FROM ops_scan_plans WHERE id=?", (ident,)).fetchone() if db.execute(
                "SELECT 1 FROM sqlite_master WHERE name='ops_scan_plans'").fetchone() else None
            if not row:
                raise KeyError('PLAN_NOT_FOUND')
            if row[0] != 'ACTIVE':
                db.commit()
                return False
            tasks = db.execute("""SELECT task_id,state,commit_started FROM tasks
                WHERE kind='OPS_PLAN_EXECUTE' AND json_extract(payload,'$.plan_id')=?""", (ident,)).fetchall()
            if any(t['state'] == 'succeeded' or t['commit_started'] for t in tasks):
                db.commit()
                return False
            # A crash can occur after Raw commit but before the queue fence commits.
            catalog = external_root(raw_root) / 'tdx-raw' / 'catalog.sqlite'
            if catalog.is_symlink() or catalog.parent.is_symlink():
                raise PermissionError('RAW_CATALOG_UNSAFE')
            if tasks and catalog.is_file():
                with closing(sqlite3.connect(catalog.as_uri() + '?mode=ro', uri=True)) as raw:
                    if raw.execute("SELECT 1 FROM sqlite_master WHERE name='task_publications'").fetchone():
                        for task in tasks:
                            if raw.execute('SELECT 1 FROM task_publications WHERE task_id=?',
                                           (task['task_id'],)).fetchone():
                                db.commit()
                                return False
            from .data_operations import stamp
            from datetime import datetime, timezone
            now = stamp(datetime.now(timezone.utc))
            for task in tasks:
                if task['state'] == 'running':
                    db.execute('UPDATE tasks SET cancel_requested=1,updated_at=? WHERE task_id=?',
                               (now, task['task_id']))
                elif task['state'] in ('queued','paused'):
                    db.execute("UPDATE tasks SET state='cancelled',updated_at=?,finished_at=? WHERE task_id=?",
                               (now, now, task['task_id']))
                    db.execute("INSERT INTO task_events(task_id,at,state,code) VALUES(?,?,'cancelled','USER_CANCELLED')",
                               (task['task_id'], now))
            db.execute("UPDATE ops_scan_plans SET state='CANCELLED' WHERE id=?", (ident,))
            db.commit()
            return True


class ScanHandler:
    def __init__(self, config):
        self.config = config

    def execute(self, request, context):
        from pfrt.market.task_queue import TaskQueue
        queue = TaskQueue(self.config['queue'])
        from .data_operations import authorize, require_source_enabled
        if request != {}:
            return ExecutionResult('failed', code='OPS_REQUEST_INVALID', retryable=False)
        def check():
            context.cancellation_token.raise_if_cancelled()
            context.check_lease()
        def permission():
            require_source_enabled(self.config)
            authorize(self.config)
        try:
            result = scan_tdx(self.config['source'], self.config['raw_root'],
                              authorize=permission, check=check)
            check()
            permission()
            ident = ScanPlans(queue).save(result, context)
            return ExecutionResult('succeeded', dict(plan_id=ident, status=result['status'], counts=result['counts']))
        except PermissionError:
            return ExecutionResult('failed', code='SOURCE_NOT_AUTHORIZED', retryable=False)


class PlannedSyncHandler:
    def __init__(self, config):
        self.config = config

    def execute(self, request, context):
        from pfrt.market.task_queue import TaskQueue
        queue = TaskQueue(self.config['queue'])
        from .data_operations import SyncHandler, authorize
        if not isinstance(request, dict) or set(request) != {'plan_id','allow_historical'}:
            return ExecutionResult('failed', code='OPS_REQUEST_INVALID', retryable=False)
        plans = ScanPlans(queue)
        def permission():
            authorize(self.config)
            return plans.execution_spec(request['plan_id'], request['allow_historical'])
        try:
            spec = permission()
            return SyncHandler(self.config, expected_plan=spec, plan_permission=permission).execute({}, context)
        except PermissionError:
            return ExecutionResult('failed', code='PLAN_NOT_AUTHORIZED', retryable=False)
        except (ValueError, KeyError) as exc:
            code = str(exc)
            if code in ('PLAN_BASE_CHANGED','SOURCE_CHANGED','PLAN_SOURCE_CHANGED'):
                return ExecutionResult('failed', code='PLAN_STALE', retryable=False)
            return ExecutionResult('failed', code='PLAN_INVALID', retryable=False)
