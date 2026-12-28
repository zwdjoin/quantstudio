"""Local operations on existing DayStore and Worker. Configuration is operator-owned."""
from collections import Counter
from contextlib import closing, contextmanager
from dataclasses import replace
from datetime import datetime, timedelta, time, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pfrt.market.execution import ExecutionResult
from pfrt.market.task_queue import TaskQueue
from pfrt.market.worker import Worker
from .catalog import external_root
from .center_backup import LocalBackupHandler, separate_roots, inventory as backup_inventory
from .day_audit import discover
from .day_store import fingerprint, manifest_at, read_source
from .local_source_policy import load_scoped_registry, require_raw
from .tdx import DAY
from .tdx_real import read_raw_symbol, verify_original
from .update_handler import LocalDayUpdateHandler, LocalActivationHandler

UTC = timezone.utc
KINDS = frozenset({"OPS_SCAN", "OPS_PLAN_EXECUTE", "OPS_SYNC", "LOCAL_QUALITY", "LOCAL_INVESTIGATE", "LOCAL_ACTIVATE", "LOCAL_BACKUP", "LOCAL_RESTORE"})
GAP_REQUIREMENTS = {
    "IDENTITY": "Historical identity and effective-date evidence",
    "CALENDAR": "Exchange calendar with date coverage and revisions",
    "BAR_SEMANTICS": "Scoped independent field and unit evidence",
    "ACTION": "Corporate action coverage for the requested interval",
    "SUSPENSION": "Suspension and resumption evidence for the interval",
    "AVAILABILITY": "Historical publication and availability evidence",
    "AUTHORIZATION": "Independently verified permission for the intended use",
}


def private_config(path):
    path = external_root(path)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "r", encoding="utf-8") as f:
        st = os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077 or st.st_size > 65536:
            raise PermissionError("OPERATIONS_CONFIG_PRIVATE")
        value = json.load(f)
    required = {"source", "raw_root", "queue", "raw_grant"}
    optional = {"backup_root", "restore_root", "evidence_bundle", "evidence_policy", "evidence_root", "provider_management_db", "governance_store"}
    if not isinstance(value, dict) or not required <= set(value) or set(value) - required - optional:
        raise ValueError("OPERATIONS_CONFIG")
    config = {k: external_root(v) for k, v in value.items()}
    separate_roots(config["source"], config["raw_root"], config.get("backup_root"), config.get("restore_root"))
    for protected in (path, config["raw_grant"], config.get("evidence_bundle"),
                      config.get("evidence_policy"), config.get("evidence_root"), config.get("governance_store")):
        separate_roots(config["queue"], protected)
    for key in ("queue", "raw_grant", "evidence_bundle", "evidence_policy", "evidence_root", "provider_management_db", "governance_store"):
        if key in config:
            separate_roots(config[key], config["source"], config["raw_root"], config.get("backup_root"),
                           config.get("restore_root"))
    if config.get("governance_store"):
        for key in ("raw_grant", "evidence_bundle", "evidence_policy", "evidence_root", "provider_management_db"):
            separate_roots(config["governance_store"], config.get(key))
    if config.get("restore_root") and not config.get("backup_root"):
        raise ValueError("BACKUP_ROOT_REQUIRED")
    evidence = {"evidence_bundle", "evidence_policy", "evidence_root"} & set(config)
    if evidence and len(evidence) != 3:
        raise ValueError("EVIDENCE_CONFIG_INCOMPLETE")
    return config


def authorize(config):
    if config.get("provider_management_db"):
        from .provider_management import ProviderManagement
        manager = ProviderManagement(config["provider_management_db"], tdx_source=config["source"])
        if not manager.allowed("tdx-local"):
            raise PermissionError("PROVIDER_DISABLED")
    return require_raw(load_scoped_registry(config["raw_grant"], config["source"]))


def require_source_enabled(config):
    """Read the queue's source switch without opening a write transaction."""
    path = config["queue"]
    if not path.exists():
        return
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True)) as db:
        row = db.execute("SELECT accept_new_tasks FROM source_settings WHERE source_id='tdx-local'").fetchone()
    if row and not row[0]:
        raise PermissionError("SOURCE_DISABLED")


def active_manifest(root):
    try:
        return manifest_at(root)[1]
    except ValueError as exc:
        if str(exc) in ("NO_CATALOG", "NO_VERSION"):
            return None
        raise


def inventory(root):
    """Read committed metadata only. No source paths or file hashes in the projection."""
    root = external_root(root) / "tdx-raw"
    dbpath = root / "catalog.sqlite"
    if root.is_symlink() or dbpath.is_symlink():
        raise ValueError("NO_CATALOG")
    if not dbpath.is_file():
        return {"available": False, "datasets": []}
    if active_manifest(root.parent) is None:
        return {"available": False, "datasets": []}
    from .center_catalog import versions
    page = versions(root.parent, limit=100)
    active = next((v for v in page["items"] if v["active"]), None)
    if active is None:
        _, manifest = manifest_at(root.parent)
        active = manifest["summary"]
    with closing(sqlite3.connect(dbpath.as_uri()+"?mode=ro", uri=True)) as db:
        sizes = {}
        for row in db.execute("SELECT metadata FROM day_parts"):
            part = json.loads(row[0])
            ident = part["id"]
            if len(ident) != 64 or any(c not in "0123456789abcdef" for c in ident):
                raise ValueError("PARTITION_ID")
            p = root / "versions" / (ident + ".parquet")
            if p.is_symlink():
                raise ValueError("PARTITION_SYMLINK")
            sizes[ident] = p.stat().st_size if p.is_file() else None
    return dict(available=True, datasets=[dict(
        source="tdx-local", dataset="tdx-raw-day", version=page["active_version"],
        versions=page["total"], files=active["files"], records=active["records"],
        partitions=active["partitions"], quality=active["quality"],
        updated_at=active.get("ingested_at"), storage_bytes=sum(n for n in sizes.values() if n is not None),
        missing_parts=sum(n is None for n in sizes.values()), units="UNKNOWN", authorization="NOT_ASSESSED",
        evidence="NOT_VERIFIED", research="BLOCKED")],
        version_page=page)


def plan_incremental(source, root, *, check=lambda: None):
    """Read-only comparison. Revision counts compare raw record positions conservatively."""
    from collections import Counter
    previous = active_manifest(root)
    old = previous["hashes"] if previous else {}
    hashes, paths, errors = {}, {}, Counter()
    for symbol, path in discover(source, errors):
        check()
        data = read_source(path)
        if not data or len(data) % DAY.size:
            errors["malformed_files"] += 1
            continue
        hashes[symbol] = hashlib.sha256(data).hexdigest()
        if hashes[symbol] != old.get(symbol):
            paths[symbol] = path
    added = set(hashes)-set(old)
    changed = set(paths)-added
    removed = set(old)-set(hashes)
    new_dates = revised = removed_rows = 0
    for symbol in added:
        new_dates += len(read_source(paths[symbol])) // DAY.size
    for symbol in sorted(changed):
        check()
        before = read_raw_symbol(root, previous["summary"]["version"], symbol)
        data = read_source(paths[symbol])
        if hashlib.sha256(data).hexdigest() != hashes[symbol]:
            raise ValueError("SOURCE_CHANGED")
        after = list(DAY.iter_unpack(data))
        fields = ("trade_date", "open_raw", "high_raw", "low_raw", "close_raw",
                  "amount_raw", "volume_raw", "tail_raw")
        def same(a, b):
            # Float32 NaNs remain unverified and compare unequal.
            return all(a[k] == v for k, v in zip(fields, b))
        revised += sum(not same(a, b) for a, b in zip(before, after))
        last_date = max((r["trade_date"] for r in before), default=0)
        new_dates += sum(row[0] > last_date for row in after)
        removed_rows += max(0, len(before)-len(after))
    return dict(previous_version=previous["summary"]["version"] if previous else None,
                files=len(hashes), added=len(added), changed=len(changed), removed=len(removed),
                unchanged=len(set(hashes)&set(old)-changed), appended_rows=new_dates,
                revised_positions=revised, removed_rows=removed_rows, errors=dict(errors),
                previous_rejected=previous["summary"].get("rejected", {}) if previous else {},
                changed_symbols=sorted(paths), source_hashes=hashes, source_paths=paths,
                source_fingerprint=fingerprint(["raw-v2", hashes, dict(errors)]))


def public_plan(plan):
    return {k:v for k,v in plan.items() if k not in
            ("changed_symbols", "source_hashes", "source_paths", "source_fingerprint")}


class SyncHandler:
    def __init__(self, config, *, expected_plan=None, plan_permission=None):
        self.config = config
        self.expected_plan = expected_plan
        self.plan_permission = plan_permission

    def execute(self, request, context):
        if request != {}:
            return ExecutionResult("failed", code="OPS_REQUEST_INVALID")
        c = self.config
        # A source may have been disabled after the task was enqueued.
        if not TaskQueue(c["queue"]).source_settings()["accept_new_tasks"]:
            return ExecutionResult("failed", code="SOURCE_DISABLED", retryable=False)
        def permission():
            require_source_enabled(c)
            authorize(c)
            if self.plan_permission:
                self.plan_permission()
        try:
            permission()
        except PermissionError:
            return ExecutionResult("failed", code="SOURCE_NOT_AUTHORIZED", retryable=False)
        def check():
            context.cancellation_token.raise_if_cancelled()
            context.check_lease()
        # Publication may have committed before the worker acknowledged its task.
        # In that case verify the published version rather than treating it as a no-op.
        catalog = c["raw_root"] / "tdx-raw" / "catalog.sqlite"
        prior = None
        if catalog.is_file() and not catalog.is_symlink() and not catalog.parent.is_symlink():
            with closing(sqlite3.connect(catalog.as_uri()+"?mode=ro", uri=True)) as db:
                row = db.execute("SELECT version FROM task_publications WHERE task_id=?", (context.task_id,)).fetchone()
                prior = row[0] if row else None
        if prior:
            _, published = manifest_at(c["raw_root"], prior)
            paths = dict(discover(c["source"], Counter()))
            try:
                for symbol, checksum in published["hashes"].items():
                    check()
                    verify_original(read_source(paths[symbol]), checksum, read_raw_symbol(c["raw_root"], prior, symbol))
            except (KeyError, ValueError, OSError, StopIteration):
                return ExecutionResult("failed", code="RAW_POSTCHECK_FAILED", retryable=False)
            return ExecutionResult("succeeded", dict(operation="REPLAY_VERIFIED", version=prior,
                independently_checked_files=len(published["hashes"]), verification="PASS", standard_allowed=False))
        plan = plan_incremental(c["source"], c["raw_root"], check=check)
        if self.expected_plan and (plan["previous_version"] != self.expected_plan["baseline"]
                or plan["source_fingerprint"] != self.expected_plan["source_fingerprint"]):
            raise ValueError("PLAN_SOURCE_CHANGED")
        if plan["removed"] or plan["errors"] != plan["previous_rejected"]:
            return ExecutionResult("failed", code="SOURCE_REQUIRES_REVIEW", retryable=False)
        if not plan["added"] and not plan["changed"] and plan["previous_version"]:
            return ExecutionResult("succeeded", dict(operation="NO_CHANGE", **public_plan(plan)))
        result = LocalDayUpdateHandler(c["source"], c["raw_root"], authorize=permission,
            expected_source_fingerprint=plan["source_fingerprint"],
            expected_active_version=self.expected_plan["baseline"] if self.expected_plan else "UNSET").execute(
            {"mode":"incremental"}, context)
        if result.status != "succeeded":
            return result
        version = result.value["version"]
        verified = failed = 0
        for symbol in plan["changed_symbols"]:
            try:
                path = plan["source_paths"][symbol]
                data = read_source(path)
                verify_original(data, plan["source_hashes"][symbol], read_raw_symbol(c["raw_root"], version, symbol))
                verified += 1
            except (ValueError, OSError, StopIteration):
                failed += 1
        if failed:
            # Raw publication is immutable. Do not report a successful verification
            # or silently roll back the active reference after a failed post-check.
            return ExecutionResult("failed", code="RAW_POSTCHECK_FAILED", retryable=False)
        return ExecutionResult("succeeded", dict(operation="SYNC", version=version, **public_plan(plan),
            independently_checked_files=verified, verification_failures=failed,
            verification="PASS" if not failed else "FAIL", standard_allowed=False))


def backup_authorize(config):
    from .evidence_registry import Scope
    from .evidence_registry import load_local_evidence
    if not all(k in config for k in ("evidence_bundle", "evidence_policy", "evidence_root")):
        raise PermissionError("BACKUP_AUTHORIZATION_UNKNOWN")
    _, sources, _ = load_local_evidence(config["evidence_bundle"], config["evidence_policy"], config["evidence_root"])
    dbpath = config["raw_root"] / "tdx-raw" / "catalog.sqlite"
    with closing(sqlite3.connect(dbpath.as_uri()+"?mode=ro", uri=True)) as db:
        versions = [r[0] for r in db.execute("SELECT version FROM day_versions")]
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='provider_raw_versions'").fetchone():
            versions.extend(r[0] for r in db.execute("SELECT version FROM provider_raw_versions"))
    if not versions or not sources:
        raise PermissionError("BACKUP_AUTHORIZATION_UNKNOWN")
    for version in versions:
        if "TDX_LOCAL" not in sources.authorized_sources(Scope("TDX_LOCAL", "raw", version), "backup"):
            raise PermissionError("BACKUP_AUTHORIZATION_UNKNOWN")


class AuthorizedBackup:
    def __init__(self, config, restore=False):
        self.config, self.restore = config, restore

    def execute(self, request, context):
        try:
            backup_authorize(self.config)
        except PermissionError:
            return ExecutionResult("failed", code="BACKUP_AUTHORIZATION_UNKNOWN", retryable=False)
        original = context.commit_guard
        @contextmanager
        def authorized_commit():
            with original():
                backup_authorize(self.config)
                yield
        context = replace(context, commit_guard=authorized_commit)
        c = self.config
        return LocalBackupHandler(c["raw_root"], c["backup_root"], c.get("restore_root"),
                                  restore=self.restore).execute(request, context)


class QualityCheckedSync:
    """Check the committed Raw version after the existing sync and source reconciliation."""
    def __init__(self, config, handler):
        self.config, self.handler = config, handler

    def execute(self, request, context):
        result = self.handler.execute(request, context)
        if result.status != "succeeded":
            return result
        version = result.value.get("version") or result.value.get("previous_version")
        if not version:
            return result
        def check():
            context.cancellation_token.raise_if_cancelled()
            context.check_lease()
            authorize(self.config)
        from .quality_engine import run
        report = run(self.config, version, check=check)
        return ExecutionResult("succeeded", dict(result.value, quality_run=report["run_id"],
            quality_status=report["technical"], standard_allowed=False))


class QualityHandler:
    def __init__(self, config):
        self.config = config

    def execute(self, request, context):
        authorize(self.config)
        if not isinstance(request, dict) or set(request) - {"version", "start", "end", "full"}:
            return ExecutionResult("failed", code="QUALITY_REQUEST_INVALID", retryable=False)
        context.cancellation_token.raise_if_cancelled()
        context.check_lease()
        from .quality_engine import run
        def check():
            context.cancellation_token.raise_if_cancelled()
            context.check_lease()
            authorize(self.config)
        report = run(self.config, request.get("version"), start=request.get("start"), end=request.get("end"),
                     full=request.get("full", False), check=check)
        return ExecutionResult("succeeded", dict(run_id=report["run_id"], evidence_id=report["evidence_id"],
            technical=report["technical"], records=report["records"], counts=report["counts"],
            duplicate_keys=report["duplicate_excess"], summary={"version":report["version"]},
            unit_status="UNVERIFIED", pit_eligible=False, standard_allowed=False))


def investigation_request(payload):
    from .anomaly_governance import RULES
    from .day_audit import valid_date
    if not isinstance(payload, dict) or set(payload)-{'run_id','symbols','start','end','rules'}:
        raise ValueError('GOVERNANCE_REQUEST')
    if not isinstance(payload.get('run_id'), str) or not re.fullmatch('[a-f0-9]{64}', payload['run_id']):
        raise ValueError('GOVERNANCE_REQUEST')
    symbols, rules = payload.get('symbols', []), payload.get('rules', list(RULES))
    if (not isinstance(symbols,list) or len(symbols)>1000 or
            not all(isinstance(s,str) and re.fullmatch('(sh|sz|bj)[0-9]{6}',s) for s in symbols) or
            not isinstance(rules,list) or not rules or not all(isinstance(r,str) for r in rules) or len(set(rules))!=len(rules) or set(rules)-set(RULES)):
        raise ValueError('GOVERNANCE_REQUEST')
    if any(type(payload[k]) is not int or not valid_date(payload[k])
           for k in ('start','end') if k in payload) or (
           'start' in payload and 'end' in payload and payload['start']>payload['end']):
        raise ValueError('GOVERNANCE_REQUEST')
    return payload


class InvestigationHandler:
    def __init__(self, config):
        self.config = config

    def execute(self, request, context):
        if not self.config.get('governance_store'):
            return ExecutionResult('failed', code='GOVERNANCE_DISABLED', retryable=False)
        authorize(self.config)
        request = investigation_request(request)
        def check():
            context.cancellation_token.raise_if_cancelled()
            context.check_lease()
            authorize(self.config)
        from .anomaly_governance import analyze
        result = analyze(self.config['raw_root'], self.config['queue'], request['run_id'],
                         self.config['governance_store'], symbols=request.get('symbols',()),
                         start=request.get('start'), end=request.get('end'),
                         rules=request.get('rules',('OHLC','ORDER','PRICE_JUMP')), check=check)
        return ExecutionResult('succeeded', {k:result[k] for k in ('id','counts','partitions','publication')})


class OperationsPermission:
    """Importable authorization check for spawned worker processes."""
    def __init__(self, config):
        self.config = config

    def __call__(self):
        authorize(self.config)


def make_worker(config, queue, *, max_runtime_seconds=3600):
    permission = OperationsPermission(config)
    with closing(queue._db()) as db:
        kinds = {r[0] for r in db.execute("SELECT DISTINCT kind FROM tasks WHERE state IN ('queued','running','paused')")}
    if kinds - KINDS:
        raise ValueError("OPERATIONS_QUEUE_MUST_BE_DEDICATED")
    from .scan_plans import ScanHandler, PlannedSyncHandler
    handlers = {"OPS_SCAN":ScanHandler(config), "OPS_PLAN_EXECUTE":QualityCheckedSync(config, PlannedSyncHandler(config)),
                "OPS_SYNC":QualityCheckedSync(config, SyncHandler(config)), "LOCAL_QUALITY":QualityHandler(config),
                "LOCAL_ACTIVATE":LocalActivationHandler(config["raw_root"], permission)}
    if config.get("governance_store"):
        handlers["LOCAL_INVESTIGATE"] = InvestigationHandler(config)
    if config.get("backup_root"):
        handlers["LOCAL_BACKUP"] = AuthorizedBackup(config)
    if config.get("restore_root"):
        handlers["LOCAL_RESTORE"] = AuthorizedBackup(config, restore=True)
    return Worker(queue, handlers, max_runtime_seconds=max_runtime_seconds, isolate_handlers=True)


def next_daily(now, hhmm, zone):
    """Next local occurrence, skipping nonexistent DST times and using the first fold."""
    try:
        tz = ZoneInfo(zone)
    except (ZoneInfoNotFoundError, ValueError, TypeError) as exc:
        raise ValueError("SCHEDULE_ZONE") from exc
    t = time.fromisoformat(hhmm)
    local = now.astimezone(tz)
    for offset in range(370):
        day = local.date() + timedelta(days=offset)
        candidate = datetime.combine(day, t, tzinfo=tz).replace(fold=0)
        utc = candidate.astimezone(UTC)
        if utc.astimezone(tz).replace(tzinfo=None) != candidate.replace(tzinfo=None):
            continue
        if utc > now:
            return utc
    raise ValueError("SCHEDULE_TIME")


def stamp(value):
    return value.astimezone(UTC).isoformat(timespec="microseconds")


class Scheduler:
    """Daily schedules share the task database. Crash replay uses a stable enqueue key."""
    def __init__(self, queue):
        self.queue = queue
        with closing(queue._db()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS ops_schedules (id TEXT PRIMARY KEY, time TEXT NOT NULL, zone TEXT NOT NULL, enabled INTEGER NOT NULL, due TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS ops_schedule_scan_modes (id TEXT PRIMARY KEY, scan_only INTEGER NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS ops_runtime (id TEXT PRIMARY KEY, heartbeat TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS ops_evidence_gaps (version TEXT NOT NULL, dependency TEXT NOT NULL, status TEXT NOT NULL, requirement TEXT NOT NULL, checked_at TEXT NOT NULL, PRIMARY KEY(version,dependency))")
            db.execute("CREATE TABLE IF NOT EXISTS ops_notification_ack (event_id INTEGER PRIMARY KEY, acknowledged_at TEXT NOT NULL)")

    def set_daily(self, hhmm, zone, enabled=True, now=None, *, scan_only=False):
        import re
        if not isinstance(hhmm, str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", hhmm):
            raise ValueError("SCHEDULE_TIME")
        if type(enabled) is not bool or type(scan_only) is not bool:
            raise ValueError("SCHEDULE_ENABLED")
        now = now or datetime.now(UTC)
        due = stamp(next_daily(now, hhmm, zone))
        with closing(self.queue._db()) as db, db:
            db.execute("INSERT INTO ops_schedules VALUES ('daily',?,?,?,?) ON CONFLICT(id) DO UPDATE SET time=excluded.time,zone=excluded.zone,enabled=excluded.enabled,due=excluded.due",
                       (hhmm, zone, int(enabled), due))
            db.execute("INSERT INTO ops_schedule_scan_modes VALUES ('daily',?) ON CONFLICT(id) DO UPDATE SET scan_only=excluded.scan_only",
                       (int(scan_only),))
        return self.status(now)

    def status(self, now=None):
        now = now or datetime.now(UTC)
        with closing(self.queue._db()) as db:
            rows = [dict(r) for r in db.execute("""SELECT s.*,coalesce(m.scan_only,0) AS scan_only
                FROM ops_schedules s LEFT JOIN ops_schedule_scan_modes m ON s.id=m.id""")]
            beats = [dict(r) for r in db.execute("SELECT * FROM ops_runtime")]
        return dict(schedules=rows, workers=[dict(heartbeat=r["heartbeat"],
            recent=(now-datetime.fromisoformat(r["heartbeat"])).total_seconds() < 90) for r in beats])

    def heartbeat(self, worker_id, now=None):
        with closing(self.queue._db()) as db, db:
            db.execute("INSERT INTO ops_runtime VALUES (?,?) ON CONFLICT(id) DO UPDATE SET heartbeat=excluded.heartbeat",
                       (worker_id, stamp(now or datetime.now(UTC))))

    def tick(self, now=None):
        now = now or datetime.now(UTC)
        with closing(self.queue._db()) as db:
            rows = [dict(r) for r in db.execute("""SELECT s.*,coalesce(m.scan_only,0) AS scan_only
                FROM ops_schedules s LEFT JOIN ops_schedule_scan_modes m ON s.id=m.id
                WHERE s.enabled=1 AND s.due<=?""", (stamp(now),))]
        for row in rows:
            if not self.queue.source_settings()["accept_new_tasks"]:
                continue
            key = "ops-daily-" + hashlib.sha256(row["due"].encode()).hexdigest()
            def guard(db):
                current = db.execute("""SELECT s.*,coalesce(m.scan_only,0) AS scan_only
                    FROM ops_schedules s LEFT JOIN ops_schedule_scan_modes m ON s.id=m.id
                    WHERE s.id='daily'""").fetchone()
                if not current or any(current[k] != row[k] for k in ("due", "time", "zone", "enabled", "scan_only")):
                    raise ValueError("SCHEDULE_CHANGED")
            try:
                if row["scan_only"]:
                    self.queue.enqueue("OPS_SCAN", {}, "scan-" + key, guard=guard)
                else:
                    sync, _ = self.queue.enqueue("OPS_SYNC", {}, key, guard=guard)
                    self.queue.enqueue("LOCAL_QUALITY", {}, "ops-quality-" + hashlib.sha256(row["due"].encode()).hexdigest(),
                                       depends_on=sync["task_id"], guard=guard)
            except ValueError as exc:
                if str(exc) == "SCHEDULE_CHANGED":
                    continue
                raise
            due = stamp(next_daily(now, row["time"], row["zone"]))
            with closing(self.queue._db()) as db, db:
                db.execute("UPDATE ops_schedules SET due=? WHERE id='daily' AND due=? AND enabled=1 AND time=? AND zone=? AND coalesce((SELECT scan_only FROM ops_schedule_scan_modes WHERE id='daily'),0)=?",
                           (due, row["due"], row["time"], row["zone"], row["scan_only"]))


class Operations:
    def __init__(self, config):
        self.config = config
        queue_path = config["queue"]
        if queue_path.exists():
            # TaskQueue initializes and migrates its database. Never point that
            # writer at an unrelated existing database.
            try:
                with closing(sqlite3.connect(queue_path.as_uri()+"?mode=ro", uri=True)) as db:
                    marker = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ops_schedules'").fetchone()
                if not marker:
                    raise ValueError("OPERATIONS_QUEUE_NOT_DEDICATED")
            except sqlite3.DatabaseError as exc:
                raise ValueError("OPERATIONS_QUEUE_NOT_DEDICATED") from exc
        self.queue = TaskQueue(config["queue"])
        self.scheduler = Scheduler(self.queue)

    def enqueue(self, kind, payload, key):
        if kind not in KINDS:
            raise ValueError("OPS_KIND")
        if not isinstance(payload, dict):
            raise ValueError("OPS_PAYLOAD")
        version = lambda v: isinstance(v, str) and re.fullmatch(r"[a-f0-9]{64}", v)
        if kind in ("OPS_SYNC", "OPS_SCAN", "LOCAL_BACKUP") and payload:
            raise ValueError("OPS_PAYLOAD")
        if kind == "OPS_PLAN_EXECUTE":
            from .scan_plans import ScanPlans
            if set(payload) != {"plan_id", "allow_historical"}:
                raise ValueError("OPS_PAYLOAD")
            ScanPlans(self.queue).execution_spec(payload["plan_id"], payload["allow_historical"])
            if key != "plan-" + payload["plan_id"]:
                raise ValueError("PLAN_IDEMPOTENCY_KEY")
        if kind == "LOCAL_INVESTIGATE":
            if not self.config.get("governance_store"):
                raise PermissionError("GOVERNANCE_DISABLED")
            investigation_request(payload)
        if kind == "LOCAL_QUALITY":
            from .day_audit import valid_date
            if (set(payload) - {"version", "start", "end", "full"} or
                    "version" in payload and not version(payload["version"]) or
                    "full" in payload and type(payload["full"]) is not bool or
                    any(type(payload[k]) is not int or not valid_date(payload[k])
                        for k in ("start", "end") if k in payload) or
                    "start" in payload and "end" in payload and payload["start"] > payload["end"]):
                raise ValueError("OPS_PAYLOAD")
        if kind == "LOCAL_ACTIVATE" and (set(payload) != {"version", "expected_active_version"} or
                not all(version(v) for v in payload.values())):
            raise ValueError("OPS_PAYLOAD")
        if kind == "LOCAL_RESTORE" and (set(payload) != {"backup_id"} or
                not isinstance(payload["backup_id"], str) or not re.fullmatch(r"[a-f0-9]{32}", payload["backup_id"])):
            raise ValueError("OPS_PAYLOAD")
        if kind in ("OPS_SYNC", "OPS_SCAN", "OPS_PLAN_EXECUTE"):
            if not self.queue.source_settings()["accept_new_tasks"]:
                raise PermissionError("SOURCE_DISABLED")
            authorize(self.config)
        elif kind in ("LOCAL_ACTIVATE", "LOCAL_QUALITY", "LOCAL_INVESTIGATE"):
            authorize(self.config)
        elif kind in ("LOCAL_BACKUP", "LOCAL_RESTORE"):
            if not self.config.get("backup_root") or kind == "LOCAL_RESTORE" and not self.config.get("restore_root"):
                raise PermissionError("BACKUP_DISABLED")
            backup_authorize(self.config)
        return self.queue.enqueue(kind, payload, key)

    def status(self):
        fields = ("task_id","kind","state","attempts","created_at","updated_at","error_code","progress","result","retry_of")
        tasks = [{k:t[k] for k in fields} for t in self.queue.list(100) if t["kind"] in KINDS]
        assets = inventory(self.config["raw_root"])
        with closing(self.queue._db()) as db:
            gaps = [dict(r) for r in db.execute("SELECT * FROM ops_evidence_gaps WHERE version=? ORDER BY dependency",
                    (assets["datasets"][0]["version"],))] if assets["datasets"] else []
            notices = [dict(r) for r in db.execute("""SELECT e.event_id,e.task_id,e.at,e.code
                FROM task_events e LEFT JOIN ops_notification_ack a ON a.event_id=e.event_id
                WHERE e.state='failed' AND a.event_id IS NULL ORDER BY e.event_id DESC LIMIT 100""")]
        return dict(enabled=True, assets=assets, tasks=tasks, evidence_gaps=gaps,
            notifications=notices,
            source=self.queue.source_settings(), scheduling=self.scheduler.status(),
            backups=backup_inventory(self.config.get("backup_root")),
            backup_enabled=bool(self.config.get("backup_root")), restore_enabled=bool(self.config.get("restore_root")))

    def acknowledge(self, event_id):
        if type(event_id) is not int or event_id < 1:
            raise ValueError("NOTIFICATION_ID")
        with closing(self.queue._db()) as db, db:
            cur = db.execute("""INSERT OR IGNORE INTO ops_notification_ack
                SELECT event_id,? FROM task_events WHERE event_id=? AND state='failed'""",
                (stamp(datetime.now(UTC)), event_id))
            return bool(cur.rowcount)

    def recheck_gaps(self):
        """Create conservative follow-up tasks. Only verified rights can resolve authorization."""
        assets = inventory(self.config["raw_root"])["datasets"]
        if not assets:
            return {"tasks": []}
        version = assets[0]["version"]
        authorization = "NOT VERIFIED"
        if self.config.get("evidence_bundle"):
            from .evidence_registry import load_local_evidence
            from .operation_authorization import require_operation
            _, sources, _ = load_local_evidence(self.config["evidence_bundle"],
                self.config["evidence_policy"], self.config["evidence_root"])
            try:
                require_operation(sources, "raw", version, "personal_local", "persistence", "conversion")
                authorization = "VERIFIED"
            except PermissionError:
                pass
        now = stamp(datetime.now(UTC))
        with closing(self.queue._db()) as db, db:
            for dependency, requirement in GAP_REQUIREMENTS.items():
                status = authorization if dependency == "AUTHORIZATION" else "NOT VERIFIED"
                db.execute("INSERT INTO ops_evidence_gaps VALUES (?,?,?,?,?) ON CONFLICT(version,dependency) DO UPDATE SET status=excluded.status,requirement=excluded.requirement,checked_at=excluded.checked_at",
                    (version, dependency, status, requirement, now))
            rows = [dict(r) for r in db.execute("SELECT * FROM ops_evidence_gaps WHERE version=? ORDER BY dependency", (version,))]
        return {"tasks": rows}

    def control(self, task_id, action):
        task = self.queue.get(task_id)
        if not task or task["kind"] not in KINDS:
            raise ValueError("OPS_TASK_UNKNOWN")
        methods = {"pause":self.queue.pause, "resume":self.queue.resume,
                   "cancel":self.queue.cancel, "retry":self.queue.retry}
        if action not in methods:
            raise ValueError("OPS_ACTION")
        if action in ("resume", "retry") and task["kind"] in ("OPS_SYNC", "OPS_SCAN", "OPS_PLAN_EXECUTE", "LOCAL_ACTIVATE"):
            authorize(self.config)
            if task["kind"] == "OPS_PLAN_EXECUTE":
                from .scan_plans import ScanPlans
                ScanPlans(self.queue).execution_spec(task["payload"]["plan_id"], task["payload"]["allow_historical"])
        return methods[action](task_id)
