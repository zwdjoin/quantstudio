"""Local TDX raw observations, never eligible for standardized PIT queries."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing, contextmanager, nullcontext
from datetime import date, datetime, timezone
import hashlib
import json
import math
import fcntl
import os
from pathlib import Path
import re
import sqlite3
import stat
from tempfile import TemporaryDirectory
import uuid

import duckdb

from .catalog import external_root
from .day_audit import discover, valid_date
from .store import Store, digest, fsync_dir
from .tdx import DAY

COLUMNS = ("symbol", "source_row", "trade_date", "open_raw", "high_raw", "low_raw",
           "close_raw", "amount_raw", "volume_raw", "tail_raw", "quality")
TYPES = ("VARCHAR", "BIGINT", *("UINTEGER",)*5, "FLOAT", "UINTEGER", "UINTEGER", "VARCHAR")
SCHEMA = dict(zip(COLUMNS, TYPES))
CATALOG_DDL = (
    'CREATE TABLE IF NOT EXISTS day_versions(version TEXT PRIMARY KEY, manifest TEXT)',
    'CREATE TABLE IF NOT EXISTS day_parts(id TEXT PRIMARY KEY, metadata TEXT)',
    'CREATE TABLE IF NOT EXISTS task_publications(task_id TEXT PRIMARY KEY, version TEXT NOT NULL)',
    'CREATE TABLE IF NOT EXISTS day_active_version(id INTEGER PRIMARY KEY CHECK(id=1), version TEXT NOT NULL)',
    'CREATE TABLE IF NOT EXISTS day_version_events(event_id INTEGER PRIMARY KEY AUTOINCREMENT, version TEXT NOT NULL, task_id TEXT, action TEXT NOT NULL, at TEXT NOT NULL)',
    'CREATE TABLE IF NOT EXISTS day_import_runs(run_id TEXT PRIMARY KEY, task_id TEXT, execution_id TEXT NOT NULL, generation INTEGER, worker_id TEXT, state TEXT NOT NULL, started_at TEXT NOT NULL, updated_at TEXT NOT NULL, source_fingerprint TEXT, version TEXT, details TEXT NOT NULL)',
    'CREATE TABLE IF NOT EXISTS day_import_events(event_id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, task_id TEXT, execution_id TEXT NOT NULL, generation INTEGER, worker_id TEXT, state TEXT NOT NULL, occurred_at TEXT NOT NULL, details TEXT NOT NULL)',
)


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def bucket(symbol):
    return symbol[:2] + str(int(symbol[2:]) % 64)


def read_source(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), 'rb') as stream:
        before = os.fstat(stream.fileno())
        if before.st_size > 64 * 1024**2:
            raise ValueError("DAY_FILE_LIMIT")
        raw = stream.read(before.st_size + 1)
        if len(raw) != before.st_size or before.st_mtime_ns != os.fstat(stream.fileno()).st_mtime_ns:
            raise ValueError("SOURCE_CHANGED")
        return raw


def write_rows(entries, target):
    counts = Counter()
    with target.open('w', encoding='ascii') as stream:
        for symbol, path, expected in entries:
            raw = read_source(path)
            if hashlib.sha256(raw).hexdigest() != expected:
                raise ValueError("SOURCE_CHANGED")
            previous = 0
            for index, row in enumerate(DAY.iter_unpack(raw)):
                day, o, h, low, c, amount, volume, tail = row
                if not valid_date(day) or day <= previous:
                    quality = 'DATE'
                elif low == 0 or not low <= o <= h or not low <= c <= h:
                    quality = 'OHLC'
                elif not math.isfinite(amount) or amount < 0:
                    quality = 'AMOUNT'
                elif not volume or not amount:
                    quality = 'ZERO_ACTIVITY'
                else:
                    quality = 'UNCHECKED_UNITS'
                if valid_date(day):
                    previous = max(previous, day)
                counts[quality] += 1
                stream.write(f'{symbol},{index},{day},{o},{h},{low},{c},{amount},{volume},{tail},{quality}\n')
    return counts


def materialize(store, reader, group, entries):
    identity = fingerprint(['raw-v2', [(s, h) for s, _, h in entries]])
    dest = store.path('versions/' + identity + '.parquet')
    with TemporaryDirectory(dir=store.path('staging')) as tmp:
        csv = Path(tmp)/'rows.csv'
        parquet = Path(tmp)/'rows.parquet'
        counts = write_rows(entries, csv)
        reader.read_csv(str(csv), columns=SCHEMA, header=False).write_parquet(
            str(parquet), compression='zstd')
        if reader.read_parquet(str(parquet)).count('*').fetchone()[0] != sum(counts.values()):
            raise ValueError('PARTITION_COUNT')
        with parquet.open('rb') as stream:
            os.fsync(stream.fileno())
        os.chmod(parquet, 0o600)
        checksum = digest(parquet)
        if dest.exists():
            if digest(dest) != checksum:
                raise ValueError('PARTITION_COLLISION')
        else:
            os.link(parquet, dest)
            fsync_dir(dest.parent)
    return dict(id=identity, group_id=group, checksum=checksum, counts=dict(counts))


def _secure_store(store):
    """Keep newly managed raw data private to the local account."""
    os.chmod(store.root, 0o700)
    for name in ('staging', 'versions'):
        path = store.path(name)
        os.chmod(path, 0o700)
    catalog = store.path('catalog.sqlite')
    if catalog.exists():
        os.chmod(catalog, 0o600)
    for suffix in ('-wal', '-shm'):
        sidecar = store.path('catalog.sqlite'+suffix)
        if sidecar.exists() and not sidecar.is_symlink():
            os.chmod(sidecar, 0o600)
    versions = store.path('versions')
    for entry in os.scandir(versions):
        if entry.is_file(follow_symlinks=False):
            os.chmod(entry.path, 0o600, follow_symlinks=False)


def _create_private_store(root):
    """Create the raw catalog skeleton with private modes before SQLite opens it."""
    if root.is_symlink():
        raise ValueError('ROOT_SYMLINK')
    catalog = root/'catalog.sqlite'
    lock = root/'writer.lock'
    if catalog.exists() and not lock.exists():
        raise ValueError('LEGACY_STORE_LOCK_MIGRATION_REQUIRED')
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(root, 0o700)
    for name in ('staging', 'versions'):
        path = root/name
        if path.is_symlink():
            raise ValueError('DIRECTORY_SYMLINK')
        path.mkdir(exist_ok=True, mode=0o700)
        os.chmod(path, 0o700)
    if catalog.is_symlink():
        raise ValueError('CATALOG_SYMLINK')
    fd = os.open(catalog, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    os.close(fd)
    os.chmod(catalog, 0o600)
    fd = os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    os.close(fd)
    os.chmod(lock, 0o600)


_TRANSITIONS = {
    'RECEIVED': {'RECEIVED', 'PARSED', 'FAILED', 'CANCELLED'},
    'PARSED': {'QUARANTINED', 'FAILED', 'CANCELLED'},
    'QUARANTINED': {'VALIDATED', 'FAILED', 'CANCELLED'},
    'VALIDATED': {'PUBLISHED', 'FAILED', 'CANCELLED'},
    'PUBLISHED': set(), 'FAILED': set(), 'CANCELLED': set(),
}


def _record_state(store, run_id, task_id, execution_id, generation, worker_id,
                  state, details, *, source_fingerprint=None, version=None):
    with closing(store.db()) as db:
        for statement in CATALOG_DDL:
            db.execute(statement)
        db.commit()
        db.execute('BEGIN IMMEDIATE')
        prior = db.execute('SELECT state FROM day_import_runs WHERE run_id=?', (run_id,)).fetchone()
        if prior is None:
            if state != 'RECEIVED':
                raise ValueError('IMPORT_TRANSITION')
            db.execute('INSERT INTO day_import_runs VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                       (run_id, task_id, execution_id, generation, worker_id, state,
                        datetime.now(timezone.utc).isoformat(), datetime.now(timezone.utc).isoformat(),
                        source_fingerprint, version, json.dumps(details, sort_keys=True)))
        else:
            if state not in _TRANSITIONS.get(prior[0], set()):
                raise ValueError('IMPORT_TRANSITION')
            db.execute('UPDATE day_import_runs SET state=?,updated_at=?,source_fingerprint=COALESCE(?,source_fingerprint),version=COALESCE(?,version),details=? WHERE run_id=?',
                       (state, datetime.now(timezone.utc).isoformat(), source_fingerprint,
                        version, json.dumps(details, sort_keys=True), run_id))
        db.execute('INSERT INTO day_import_events(run_id,task_id,execution_id,generation,worker_id,state,occurred_at,details) VALUES(?,?,?,?,?,?,?,?)',
                   (run_id, task_id, execution_id, generation, worker_id, state,
                    datetime.now(timezone.utc).isoformat(), json.dumps(details, sort_keys=True)))
        db.commit()


@contextmanager
def _store_lock(root, *, exclusive=False):
    path = root/'writer.lock'
    if not path.exists() and not path.is_symlink():
        if exclusive:
            raise ValueError('LEGACY_STORE_LOCK_MIGRATION_REQUIRED')
        fd = os.open(root/'catalog.sqlite', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    else:
        flags = (os.O_CREAT | os.O_RDWR) if exclusive else os.O_RDONLY
        fd = os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError('STORE_LOCK_NOT_REGULAR')
        try:
            fcntl.flock(fd, (fcntl.LOCK_EX | fcntl.LOCK_NB) if exclusive else fcntl.LOCK_SH)
        except BlockingIOError:
            raise RuntimeError('DATASET_WRITER_BUSY') from None
        yield
    finally:
        os.close(fd)


def _recover_incomplete_runs(db):
    """Close runs left by a dead process after acquiring the exclusive store lock."""
    active = ('RECEIVED', 'PARSED', 'QUARANTINED', 'VALIDATED')
    db.execute('BEGIN IMMEDIATE')
    rows = db.execute('SELECT run_id,task_id,execution_id,generation,worker_id FROM day_import_runs '
                      'WHERE state IN (?,?,?,?)', active).fetchall()
    now = datetime.now(timezone.utc).isoformat()
    details = json.dumps({'error_code':'WORKER_RESTART_RECOVERED'}, sort_keys=True)
    for run_id, task_id, execution_id, generation, worker_id in rows:
        db.execute("UPDATE day_import_runs SET state='FAILED',updated_at=?,details=? WHERE run_id=?",
                   (now, details, run_id))
        db.execute("INSERT INTO day_import_events(run_id,task_id,execution_id,generation,worker_id,state,occurred_at,details) VALUES(?,?,?,?,?,'FAILED',?,?)",
                   (run_id,task_id,execution_id,generation,worker_id,now,details))
    db.commit()
def _error_code(exc):
    value = getattr(exc, 'error_code', None)
    if not isinstance(value, str):
        value = str(exc) if isinstance(exc, (ValueError, RuntimeError)) else type(exc).__name__
    return value if re.fullmatch(r'[A-Z][A-Z0-9_]{0,63}', value) else 'IMPORT_FAILED'


def ingest(directory, destination, *, task_id=None, execution_id=None, generation=1,
           worker_id=None, cancelled=lambda: False, progress=lambda value: None,
           commit_guard=None, expected_source_fingerprint=None, expected_active_version="UNSET"):
    source, root = external_root(directory), external_root(destination)
    if source == root or source in root.parents or root in source.parents:
        raise ValueError('OVERLAPPING_ROOTS')
    if task_id is not None and (not isinstance(task_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,96}', task_id)):
        raise ValueError('TASK_ID')
    if worker_id is not None and (not isinstance(worker_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,96}', worker_id)):
        raise ValueError('WORKER_ID')
    if task_id is not None and commit_guard is None:
        raise ValueError('COMMIT_GUARD_REQUIRED')
    if commit_guard is None:
        commit_guard = nullcontext
    if type(generation) is not int or generation < 1:
        raise ValueError('GENERATION')
    execution_id = execution_id or uuid.uuid4().hex
    if not isinstance(execution_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,96}', execution_id):
        raise ValueError('EXECUTION_ID')
    run_id = execution_id
    _create_private_store(root/'tdx-raw')
    store = Store(root/'tdx-raw')
    _secure_store(store)
    with _store_lock(store.root, exclusive=True):
        return _ingest_locked(source, store, root, run_id=run_id, task_id=task_id,
                              execution_id=execution_id, generation=generation,
                              worker_id=worker_id, cancelled=cancelled,
                              progress=progress, commit_guard=commit_guard,
                              expected_source_fingerprint=expected_source_fingerprint,
                              expected_active_version=expected_active_version)


def _ingest_locked(source, store, root, *, run_id, task_id, execution_id,
                   generation, worker_id, cancelled, progress, commit_guard,
                   expected_source_fingerprint=None, expected_active_version="UNSET"):
    with closing(store.db()) as db, duckdb.connect() as reader:
        reader.execute("set threads=2")
        reader.execute("set memory_limit='512MB'")
        reader.execute("set temp_directory='';")
        for statement in CATALOG_DDL:
            db.execute(statement)
        _recover_incomplete_runs(db)
        db.execute('BEGIN IMMEDIATE')
        if task_id:
            prior=db.execute('SELECT version FROM task_publications WHERE task_id=?',(task_id,)).fetchone()
            if prior:
                row=db.execute('SELECT manifest FROM day_versions WHERE version=?',(prior[0],)).fetchone()
                if row:
                    db.rollback()
                    return json.loads(row[0])['summary']
        if expected_active_version != "UNSET":
            active = db.execute('SELECT version FROM day_active_version WHERE id=1').fetchone()
            if active is None:
                active = db.execute('SELECT version FROM day_versions ORDER BY rowid DESC LIMIT 1').fetchone()
            if (active[0] if active else None) != expected_active_version:
                db.rollback()
                raise ValueError('PLAN_BASE_CHANGED')
        db.rollback()
        errors = Counter(); groups = defaultdict(list); hashes = {}; parts = {}; counts = Counter()
        try:
            _record_state(store, run_id, task_id, execution_id, generation, worker_id,
                          'RECEIVED', {'source_scan_started':True})
            progress({'phase':'received','files_done':0})
            for symbol, path in discover(source, errors):
                if cancelled(): raise RuntimeError('TASK_CANCELLED')
                raw = read_source(path)
                if not raw or len(raw) % DAY.size:
                    errors['malformed_files'] += 1
                    continue
                checksum = hashlib.sha256(raw).hexdigest()
                hashes[symbol] = checksum
                groups[bucket(symbol)].append((symbol, path, checksum))
                if len(hashes) % 64 == 0:
                    progress({'phase':'received','files_done':len(hashes)})
            if not groups:
                raise ValueError('NO_VALID_INPUTS')
            source_fingerprint = fingerprint(['raw-v2', hashes, errors])
            if expected_source_fingerprint is not None and source_fingerprint != expected_source_fingerprint:
                raise ValueError('SOURCE_CHANGED')
            _record_state(store, run_id, task_id, execution_id, generation, worker_id,
                          'RECEIVED', {'files':len(hashes),'rejected':dict(errors)},
                          source_fingerprint=source_fingerprint)
            with closing(store.db()) as verify_db:
                previous = verify_db.execute('SELECT manifest FROM day_versions ORDER BY rowid DESC LIMIT 1').fetchone()
            if previous and set(json.loads(previous[0])['hashes']) - hashes.keys():
                raise ValueError('SOURCE_REMOVAL_REQUIRES_REVIEW')
            for index, (group, entries) in enumerate(sorted(groups.items()),1):
                if cancelled(): raise RuntimeError('TASK_CANCELLED')
                progress({'phase':'parse','partitions_done':index-1,'partitions_total':len(groups)})
                identity = fingerprint(['raw-v2', [(s, h) for s, _, h in entries]])
                with closing(store.db()) as lookup:
                    old = lookup.execute('SELECT metadata FROM day_parts WHERE id=?', (identity,)).fetchone()
                if old:
                    part = json.loads(old[0]); verified_path(store.root, part)
                else:
                    store.require_space(8 * sum(p.stat().st_size for _, p, _ in entries))
                    part = materialize(store, reader, group, entries)
                parts[group] = part; counts.update(part['counts'])
            record_total = sum(counts.values())
            _record_state(store, run_id, task_id, execution_id, generation, worker_id,
                          'PARSED', {'files':len(hashes),'partitions':len(parts),'records':record_total},
                          source_fingerprint=source_fingerprint)
            quarantined = record_total-counts['UNCHECKED_UNITS']
            _record_state(store, run_id, task_id, execution_id, generation, worker_id,
                          'QUARANTINED', {'records':record_total,'quarantined':quarantined,
                                          'unit_unverified':counts['UNCHECKED_UNITS'],
                                          'quality':dict(counts),'standard_publication_allowed':False},
                          source_fingerprint=source_fingerprint)
            for entries in groups.values():
                for _, path, checksum in entries:
                    if digest(path) != checksum:
                        raise ValueError('SOURCE_CHANGED')
            for part in parts.values(): verified_path(store.root, part)
            version = source_fingerprint
            result = dict(version=version, files=len(hashes), partitions=len(parts),
                          records=record_total, quarantined=quarantined,
                          unit_unverified=counts['UNCHECKED_UNITS'],
                          quality=dict(counts), rejected=dict(errors))
            _record_state(store, run_id, task_id, execution_id, generation, worker_id,
                          'VALIDATED', {'records':record_total,'partitions':len(parts),
                                        'unit_unverified':counts['UNCHECKED_UNITS'],
                                        'source_unchanged':True,'partition_hashes_checked':True,
                                        'field_units':'UNKNOWN','strict_pit_eligible':False,
                                        'standard_publication_allowed':False},
                          source_fingerprint=source_fingerprint)
            manifest = dict(summary=result, hashes=hashes, parts=parts,
                            ingested_at=datetime.now(timezone.utc).isoformat(),
                            source_fingerprint=source_fingerprint,
                            implementation_version='raw-day-store-v2',
                            quality_gate=dict(policy='raw-candidate-v1', technical=(
                                'FAIL' if any(counts[k] for k in ('DATE','OHLC','AMOUNT'))
                                else 'WARNING' if counts['ZERO_ACTIVITY'] else 'PASS'),
                                raw_candidate_allowed=True, standard_allowed=False,
                                research_allowed=False, semantic_status='UNKNOWN'),
                            standard_dataset_published=False)
            db.execute('BEGIN IMMEDIATE')
            with commit_guard():
                if cancelled(): raise RuntimeError('TASK_CANCELLED')
                for group, part in parts.items():
                    db.execute('INSERT OR IGNORE INTO day_parts VALUES (?,?)',
                               (part['id'], json.dumps(part)))
                db.execute('INSERT OR IGNORE INTO day_versions VALUES (?,?)', (version, json.dumps(manifest)))
                db.execute('INSERT OR REPLACE INTO day_active_version VALUES(1,?)',(version,))
                db.execute('INSERT INTO day_version_events(version,task_id,action,at) VALUES(?,?,?,?)',
                           (version,task_id,'PUBLISHED',datetime.now(timezone.utc).isoformat()))
                if task_id:
                    db.execute('INSERT OR IGNORE INTO task_publications(task_id,version) VALUES (?,?)', (task_id,version))
                now=datetime.now(timezone.utc).isoformat()
                details={'version':version,'records':record_total,'partitions':len(parts),
                         'standard_dataset_published':False}
                db.execute('UPDATE day_import_runs SET state=?,updated_at=?,version=?,details=? WHERE run_id=?',
                           ('PUBLISHED',now,version,json.dumps(details,sort_keys=True),run_id))
                db.execute('INSERT INTO day_import_events(run_id,task_id,execution_id,generation,worker_id,state,occurred_at,details) VALUES(?,?,?,?,?,?,?,?)',
                           (run_id,task_id,execution_id,generation,worker_id,'PUBLISHED',now,json.dumps(details,sort_keys=True)))
                db.commit()
            fsync_dir(store.root)
            progress({'phase':'complete','files_done':len(hashes),'files_total':len(hashes),
                      'partitions_done':len(parts),'partitions_total':len(parts)})
            return result
        except BaseException as exc:
            try:
                db.rollback()
            except sqlite3.Error:
                pass
            with closing(store.db()) as state_db:
                state_row=state_db.execute('SELECT state FROM day_import_runs WHERE run_id=?',(run_id,)).fetchone()
            if state_row and state_row[0] not in ('PUBLISHED','FAILED','CANCELLED'):
                terminal='CANCELLED' if _error_code(exc)=='TASK_CANCELLED' else 'FAILED'
                _record_state(store,run_id,task_id,execution_id,generation,worker_id,
                              terminal,{'error_code':_error_code(exc)},
                              source_fingerprint=locals().get('source_fingerprint'))
            raise


def verified_path(root, part, check=lambda:None):
    if not re.fullmatch('[a-f0-9]{64}', part['id']):
        raise ValueError('PARTITION_ID')
    path = root/'versions'/(part['id']+'.parquet')
    if path.parent.is_symlink() or path.is_symlink() or digest(path,check=check) != part['checksum']:
        raise ValueError('PARTITION_INTEGRITY')
    return path


def manifest_at(directory, version=None):
    root = external_root(directory)/'tdx-raw'
    catalog = root/'catalog.sqlite'
    if root.is_symlink() or catalog.is_symlink() or not catalog.is_file():
        raise ValueError('NO_CATALOG')
    with _store_lock(root), closing(sqlite3.connect(catalog.as_uri()+'?mode=ro', uri=True)) as db:
        if version is None and db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='day_active_version'").fetchone():
            active=db.execute('SELECT version FROM day_active_version WHERE id=1').fetchone()
            if active:version=active[0]
        row = db.execute('SELECT manifest FROM day_versions WHERE ? IS NULL OR version=? '
                         'ORDER BY rowid DESC LIMIT 1', (version, version)).fetchone()
        if not row:
            raise ValueError('NO_VERSION')
        return root, json.loads(row[0])


def storage_inventory(directory):
    """Inspect registered raw parts and local files without deleting anything."""
    root = external_root(directory)/'tdx-raw'
    catalog = root/'catalog.sqlite'
    if root.is_symlink() or catalog.is_symlink() or not catalog.is_file():
        raise ValueError('NO_CATALOG')
    with _store_lock(root):
        with closing(sqlite3.connect(catalog.as_uri()+'?mode=ro', uri=True)) as db:
            if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise ValueError('CATALOG_INTEGRITY')
            manifests = [json.loads(row[0]) for row in
                         db.execute('SELECT manifest FROM day_versions ORDER BY rowid')]
            registered = {row[0] for row in db.execute('SELECT id FROM day_parts')}
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='provider_raw_versions'").fetchone():
                for row in db.execute('SELECT manifest FROM provider_raw_versions'):
                    raw=json.loads(row[0])
                    manifests.append({'parts':{p['id']:p for p in raw['parts']}})
                    registered.update(p['id'] for p in raw['parts'])
        references = {}
        for manifest in manifests:
            for part in manifest.get('parts', {}).values():
                ident = part.get('id')
                if not isinstance(ident, str) or not re.fullmatch('[a-f0-9]{64}', ident):
                    raise ValueError('PARTITION_ID')
                prior = references.get(ident)
                if prior is not None and prior != part.get('checksum'):
                    raise ValueError('PARTITION_REFERENCE_CONFLICT')
                references[ident] = part.get('checksum')
        versions_dir = root/'versions'
        if versions_dir.is_symlink() or not versions_dir.is_dir():
            raise ValueError('VERSIONS_DIRECTORY')
        files = {}
        unexpected = 0
        for entry in os.scandir(versions_dir):
            if entry.is_symlink() or not entry.is_file(follow_symlinks=False):
                unexpected += 1
                continue
            match = re.fullmatch(r'([a-f0-9]{64})\.parquet', entry.name)
            if not match:
                unexpected += 1
                continue
            files[match.group(1)] = (entry.stat(follow_symlinks=False).st_size, entry.path)
        missing = sorted(set(references)-set(files))
        corrupt = []
        for ident in set(references) & set(files):
            part = {'id': ident, 'checksum': references[ident]}
            try:
                verified_path(root, part)
            except (OSError, ValueError):
                corrupt.append(ident)
        orphan_ids = set(files)-set(references)
        metadata_orphans = registered-set(references)
        inventory = {
            'status': 'CLEAN' if not missing and not corrupt and not orphan_ids and not unexpected and not metadata_orphans else 'REVIEW_REQUIRED',
            'versions': len(manifests),
            'referenced_parts': len(references),
            'orphan_parts': len(orphan_ids),
            'orphan_bytes': sum(files[x][0] for x in orphan_ids),
            'referenced_bytes': sum(files[x][0] for x in set(references) & set(files)),
            'missing_parts': len(missing),
            'corrupt_parts': len(corrupt),
            'unexpected_entries': unexpected,
            'metadata_parts_without_version_reference': len(metadata_orphans),
            'automatic_deletion': False,
        }
        return inventory


def import_history(directory, limit=100):
    """Return append-only, path-free import lifecycle records for the local UI."""
    if type(limit) is not int or not 1 <= limit <= 500:
        raise ValueError('IMPORT_HISTORY_LIMIT')
    root = external_root(directory)/'tdx-raw'
    catalog = root/'catalog.sqlite'
    if root.is_symlink() or catalog.is_symlink() or not catalog.is_file():
        raise ValueError('NO_CATALOG')
    with _store_lock(root):
        with closing(sqlite3.connect(catalog.as_uri()+'?mode=ro', uri=True)) as db:
            db.row_factory = sqlite3.Row
            try:
                runs = [dict(row) for row in db.execute(
                    'SELECT run_id,task_id,execution_id,generation,worker_id,state,started_at,updated_at,source_fingerprint,version,details '
                    'FROM day_import_runs ORDER BY started_at DESC LIMIT ?', (limit,))]
            except sqlite3.OperationalError as exc:
                if 'no such table' in str(exc).lower():
                    return {'runs': [], 'history_status': 'NOT_RECORDED_LEGACY', 'external_release_allowed': False}
                raise
            for run in runs:
                run['details'] = json.loads(run['details'])
                run['events'] = [dict(event) for event in db.execute(
                    'SELECT state,occurred_at,details FROM day_import_events WHERE run_id=? ORDER BY event_id',
                    (run['run_id'],))]
                for event in run['events']:
                    event['details'] = json.loads(event['details'])
    return {'runs': runs, 'history_status': 'AVAILABLE', 'external_release_allowed': False}


def summary(directory):
    return manifest_at(directory)[1]['summary']


def sample(directory, version, symbol):
    if not re.fullmatch(r'(sh|sz|bj)[0-9]{6}', symbol) or not re.fullmatch('[a-f0-9]{64}', version):
        raise ValueError('QUERY_INVALID')
    try:
        root, manifest = manifest_at(directory, version)
    except ValueError as exc:
        if str(exc) == 'NO_VERSION':
            raise KeyError('VERSION_NOT_FOUND') from None
        raise
    if symbol not in manifest['hashes']:
        return []
    for part in manifest['parts'].values():
        verified_path(root, part)
    path = verified_path(root, manifest['parts'][bucket(symbol)])
    with duckdb.connect() as db:
        rows = db.execute("SELECT trade_date,open_raw,high_raw,low_raw,close_raw,volume_raw "
                          "FROM read_parquet(?) WHERE symbol=? AND quality='UNCHECKED_UNITS' "
                          "ORDER BY trade_date DESC LIMIT 20", [str(path), symbol])
        return [dict(zip([x[0] for x in rows.description], row)) for row in rows.fetchall()]


def query_history(directory, version, symbol, *, start=None, end=None, limit=500, offset=0):
    """Page one symbol from an immutable Raw DayStore version.

    Values remain in their original decoded representation. This query does
    not convert units, infer suspension, or emit standardized records.
    """
    if not re.fullmatch(r'(sh|sz|bj)[0-9]{6}', symbol or ''):
        raise ValueError('QUERY_INVALID')
    if not re.fullmatch(r'[a-f0-9]{64}', version or ''):
        raise ValueError('QUERY_INVALID')
    if type(limit) is not int or not 1 <= limit <= 500:
        raise ValueError('QUERY_INVALID')
    if type(offset) is not int or not 0 <= offset <= 5_000_000:
        raise ValueError('QUERY_INVALID')
    def day_value(value, default):
        if value is None:
            return default
        if not isinstance(value, str):
            raise ValueError('QUERY_INVALID')
        try:
            parsed = date.fromisoformat(value)
        except ValueError:
            raise ValueError('QUERY_INVALID') from None
        if parsed.isoformat() != value:
            raise ValueError('QUERY_INVALID')
        return int(parsed.strftime('%Y%m%d'))
    start_day = day_value(start, 10101)
    end_day = day_value(end, 99991231)
    if start_day > end_day:
        raise ValueError('QUERY_INVALID')
    try:
        root, manifest = manifest_at(directory, version)
    except ValueError as exc:
        if str(exc) == 'NO_VERSION':
            raise KeyError('VERSION_NOT_FOUND') from None
        raise
    file_hash = manifest['hashes'].get(symbol)
    if file_hash is None:
        raise KeyError('SYMBOL_NOT_FOUND')
    part = manifest['parts'].get(bucket(symbol))
    if part is None:
        raise ValueError('PARTITION_MISSING')
    path = verified_path(root, part)
    with duckdb.connect() as db:
        db.execute("SET threads=2")
        db.execute("SET memory_limit='256MB'")
        total = db.execute('SELECT count(*) FROM read_parquet(?) WHERE symbol=? AND trade_date BETWEEN ? AND ?',
                           [str(path), symbol, start_day, end_day]).fetchone()[0]
        cursor = db.execute('SELECT source_row,trade_date,open_raw,high_raw,low_raw,close_raw,amount_raw,volume_raw,tail_raw,quality '
                            'FROM read_parquet(?) WHERE symbol=? AND trade_date BETWEEN ? AND ? '
                            'ORDER BY trade_date,source_row LIMIT ? OFFSET ?',
                            [str(path), symbol, start_day, end_day, limit, offset])
        rows = [dict(zip([column[0] for column in cursor.description], row)) for row in cursor.fetchall()]
    return {'scope':'LOCAL_REAL_RAW','dataset_layer':'RAW','symbol':symbol,
            'source_file_hash':file_hash,'source_version':version,
            'imported_at':manifest['ingested_at'],'price_basis':'ORIGINAL_FILE_CANDIDATE; adjustment status UNKNOWN',
            'field_semantics':'UNKNOWN','standard_allowed':False,'strict_pit_allowed':False,
            'total':total,'limit':limit,'offset':offset,'rows':rows}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source')
    parser.add_argument('destination')
    args = parser.parse_args()
    print(json.dumps(ingest(args.source, args.destination)))
