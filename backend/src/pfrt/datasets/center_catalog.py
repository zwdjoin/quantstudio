"""Read-only product views of committed Raw DayStore metadata."""
from contextlib import closing
import json
import sqlite3
from datetime import datetime, timezone
import re

from .catalog import external_root
from .day_store import _store_lock, manifest_at, verified_path, CATALOG_DDL
from .store import fsync_dir


class ActiveVersionConflict(ValueError):
    pass


def versions(directory, *, offset=0, limit=25):
    if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError('CATALOG_PAGE')
    root = external_root(directory) / 'tdx-raw'
    catalog = root / 'catalog.sqlite'
    if root.is_symlink() or catalog.is_symlink() or not catalog.is_file():
        raise ValueError('NO_CATALOG')
    with _store_lock(root), closing(sqlite3.connect(catalog.as_uri()+'?mode=ro', uri=True)) as db:
        db.execute('BEGIN')
        total = db.execute('SELECT count(*) FROM day_versions').fetchone()[0]
        active=None
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='day_active_version'").fetchone():
            row=db.execute('SELECT version FROM day_active_version WHERE id=1').fetchone()
            if row:active=row[0]
        if active is None:
            row=db.execute('SELECT version FROM day_versions ORDER BY rowid DESC LIMIT 1').fetchone()
            if row:active=row[0]
        has_events=bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='day_version_events'").fetchone())
        rows = db.execute('SELECT version,manifest FROM day_versions ORDER BY rowid DESC LIMIT ? OFFSET ?',
                          (limit, offset)).fetchall()
        result = []
        for version, encoded in rows:
            manifest = json.loads(encoded)
            summary = manifest['summary']
            if summary['version'] != version:
                raise ValueError('MANIFEST_VERSION')
            tasks = [row[0] for row in db.execute('SELECT task_id FROM task_publications WHERE version=?', (version,))]
            events=[dict(action=r[0],task_id=r[1],at=r[2]) for r in db.execute(
                'SELECT action,task_id,at FROM day_version_events WHERE version=? ORDER BY event_id DESC LIMIT 20',(version,))] if has_events else []
            result.append(dict(summary, active=version==active, ingested_at=manifest.get('ingested_at'),
                               task_ids=tasks, events=events, dataset_id='tdx-raw-day',
                               standard_published=False, pit_eligible=False))
        return dict(items=result, total=total, offset=offset, limit=limit, active_version=active)


def compare(directory, before, after):
    """Compare immutable manifests without reading or changing raw records."""
    _, left = manifest_at(directory, before)
    _, right = manifest_at(directory, after)
    a = {part['id'] for part in left['parts'].values()}
    b = {part['id'] for part in right['parts'].values()}
    return dict(before=before, after=after, added_partitions=len(b-a),
                removed_partitions=len(a-b), shared_partitions=len(a & b),
                record_delta=right['summary']['records']-left['summary']['records'])


def activate(directory, version, expected_active_version, context, authorize):
    """Switch only the Raw read reference after validating immutable files."""
    if not all(isinstance(v,str) and re.fullmatch('[a-f0-9]{64}',v) for v in (version,expected_active_version)):
        raise ValueError('VERSION_INVALID')
    root=external_root(directory)/'tdx-raw'
    catalog=root/'catalog.sqlite'
    if root.is_symlink() or catalog.is_symlink() or not catalog.is_file():raise ValueError('NO_CATALOG')
    with _store_lock(root,exclusive=True), closing(sqlite3.connect(catalog)) as db:
        for statement in CATALOG_DDL:db.execute(statement)
        db.commit()
        prior=db.execute('SELECT version FROM task_publications WHERE task_id=?',(context.task_id,)).fetchone()
        if prior:
            if prior[0]!=version:raise ValueError('ACTIVATION_CONFLICT')
            return {'version':version}
        row=db.execute('SELECT manifest FROM day_versions WHERE version=?',(version,)).fetchone()
        if not row:raise ValueError('NO_VERSION')
        manifest=json.loads(row[0])
        if manifest['summary']['version']!=version:raise ValueError('MANIFEST_VERSION')
        for part in manifest['parts'].values():
            context.cancellation_token.raise_if_cancelled();context.check_lease()
            verified_path(root,part)
        db.execute('BEGIN IMMEDIATE')
        with context.before_commit():
            authorize()
            active=db.execute('SELECT version FROM day_active_version WHERE id=1').fetchone()
            if active is None:active=db.execute('SELECT version FROM day_versions ORDER BY rowid DESC LIMIT 1').fetchone()
            if not active or active[0]!=expected_active_version:raise ActiveVersionConflict('ACTIVE_VERSION_CONFLICT')
            db.execute('INSERT OR REPLACE INTO day_active_version VALUES(1,?)',(version,))
            db.execute('INSERT INTO task_publications VALUES(?,?)',(context.task_id,version))
            db.execute('INSERT INTO day_version_events(version,task_id,action,at) VALUES(?,?,?,?)',
                       (version,context.task_id,'ACTIVATED',datetime.now(timezone.utc).isoformat()))
            db.commit()
        fsync_dir(root)
    return {'version':version}


def lineage(directory, version):
    """Return bounded, path-free provenance for a committed Raw version."""
    if not isinstance(version,str) or not re.fullmatch('[a-f0-9]{64}',version):
        raise ValueError('VERSION_INVALID')
    root=external_root(directory)/'tdx-raw'
    catalog=root/'catalog.sqlite'
    if root.is_symlink() or catalog.is_symlink() or not catalog.is_file():
        raise ValueError('NO_CATALOG')
    with _store_lock(root), closing(sqlite3.connect(catalog.as_uri()+'?mode=ro',uri=True)) as db:
        db.row_factory=sqlite3.Row
        db.execute('BEGIN')
        row=db.execute('SELECT manifest FROM day_versions WHERE version=?',(version,)).fetchone()
        if not row:raise ValueError('NO_VERSION')
        manifest=json.loads(row[0])
        if manifest['summary']['version']!=version:raise ValueError('MANIFEST_VERSION')
        tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        runs=[]
        total=0
        if 'day_import_runs' in tables:
            total=db.execute('SELECT count(*) FROM day_import_runs WHERE version=?',(version,)).fetchone()[0]
            runs=[dict(r) for r in db.execute(
                'SELECT run_id,task_id,execution_id,generation,state,started_at,updated_at '
                'FROM day_import_runs WHERE version=? ORDER BY started_at DESC,run_id DESC LIMIT 50',(version,))]
        return dict(version=version,dataset_id='tdx-raw-day',
                    source_fingerprint=manifest.get('source_fingerprint'),
                    implementation_version=manifest.get('implementation_version'),
                    ingested_at=manifest.get('ingested_at'),quality=manifest['summary']['quality'],
                    import_runs=runs,import_run_count=total,unit_status='UNVERIFIED',
                    pit_eligible=False,standard_published=False)
