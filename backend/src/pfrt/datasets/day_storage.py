"""Audited lifecycle management for immutable local raw-day Parquet partitions.

This service is the only supported deletion path. It never removes unregistered
files and requires a delayed, hash-bound preview token before unlinking a
partition that remains unreferenced by every published manifest.
"""
from __future__ import annotations

from contextlib import closing
from datetime import datetime, timedelta, timezone
import fcntl
import json
import os
from pathlib import Path
import secrets
import sqlite3

from .catalog import external_root
from .store import digest, fsync_dir


def _now():
    return datetime.now(timezone.utc)


def _stamp(value):
    return value.isoformat(timespec='microseconds')


class DayStorageManager:
    def __init__(self, directory, *, grace_seconds=7 * 86400):
        if type(grace_seconds) is not int or grace_seconds < 86400:
            raise ValueError('STORAGE_GRACE')
        self.root = external_root(directory) / 'tdx-raw'
        self.catalog = self.root / 'catalog.sqlite'
        self.grace_seconds = grace_seconds
        self._tokens = {}
        if self.root.is_symlink() or self.catalog.is_symlink() or not self.catalog.is_file():
            raise ValueError('NO_CATALOG')
        with self._lock():
            with closing(self._db()) as db:
                db.execute('''CREATE TABLE IF NOT EXISTS storage_audit(
                    audit_id TEXT PRIMARY KEY, action TEXT NOT NULL, partition_id TEXT,
                    sha256 TEXT, at TEXT NOT NULL, details TEXT NOT NULL)''')
                db.execute('''CREATE TABLE IF NOT EXISTS orphan_observations(
                    partition_id TEXT PRIMARY KEY, sha256 TEXT NOT NULL, first_seen TEXT NOT NULL)''')
                db.commit()

    def _db(self):
        db = sqlite3.connect(self.catalog, timeout=10, isolation_level='IMMEDIATE')
        db.row_factory = sqlite3.Row
        return db

    def _lock(self):
        path = self.root / 'writer.lock'
        fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        return os.fdopen(fd, 'a+b')

    def _registered(self, db):
        refs = {}
        for version, text in db.execute('SELECT version,manifest FROM day_versions'):
            manifest = json.loads(text)
            for part in manifest.get('parts', {}).values():
                ident = part.get('id')
                if isinstance(ident, str):
                    refs.setdefault(ident, set()).add(version)
        rows = {row['id']: json.loads(row['metadata']) for row in
                db.execute('SELECT id,metadata FROM day_parts')}
        return refs, rows

    def inventory(self):
        """Read-only inventory with registered, referenced, orphan and unregistered files."""
        with self._lock() as lock:
            fcntl.flock(lock, fcntl.LOCK_SH)
            with closing(self._db()) as db:
                refs, registered = self._registered(db)
                versions = self.root / 'versions'
                if versions.is_symlink() or not versions.is_dir():
                    return {'directory_exists': False, 'file_count': 0, 'bytes': 0, 'files': []}
                files = []
                for path in sorted(versions.iterdir()):
                    if path.is_symlink() or not path.is_file() or path.suffix != '.parquet':
                        continue
                    ident = path.stem
                    row = registered.get(ident)
                    files.append({
                        'partition_id': ident,
                        'registered': row is not None,
                        'referenced_versions': sorted(refs.get(ident, ())),
                        'size_bytes': path.stat().st_size,
                        'sha256': digest(path),
                        'modified_at': datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(),
                        'state': 'referenced' if refs.get(ident) else ('orphan' if row else 'unregistered'),
                    })
                return {'directory_exists': True, 'file_count': len(files), 'bytes': sum(f['size_bytes'] for f in files),
                        'files': files}

    def preview_cleanup(self, *, now=None):
        """Create hash-bound deletion previews; no file is removed by this method."""
        now = now or _now()
        plan = []
        with self._lock() as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            with closing(self._db()) as db:
                refs, registered = self._registered(db)
                versions = self.root / 'versions'
                if versions.is_symlink() or not versions.is_dir():
                    return []
                current = set()
                for ident, row in sorted(registered.items()):
                    if refs.get(ident):
                        continue
                    path = self.root / 'versions' / (ident + '.parquet')
                    if path.is_symlink() or not path.is_file():
                        continue
                    checksum = digest(path)
                    if checksum != row.get('checksum'):
                        db.execute('DELETE FROM orphan_observations WHERE partition_id=?', (ident,))
                        continue
                    current.add(ident)
                    observation = db.execute('SELECT sha256,first_seen FROM orphan_observations WHERE partition_id=?', (ident,)).fetchone()
                    if not observation or observation['sha256'] != checksum:
                        db.execute('INSERT OR REPLACE INTO orphan_observations VALUES(?,?,?)', (ident, checksum, _stamp(now)))
                        continue
                    first_seen = datetime.fromisoformat(observation['first_seen'])
                    eligible_at = first_seen + timedelta(seconds=self.grace_seconds)
                    if now < eligible_at:
                        continue
                    token = secrets.token_urlsafe(32)
                    audit_id = secrets.token_hex(16)
                    details = {'eligible_at': _stamp(eligible_at), 'orphan_first_seen': observation['first_seen'], 'size_bytes': path.stat().st_size}
                    db.execute('INSERT INTO storage_audit VALUES(?,?,?,?,?,?)',
                               (audit_id, 'cleanup_preview', ident, checksum, _stamp(now), json.dumps(details)))
                    plan.append({'audit_id': audit_id, 'token': token, 'partition_id': ident,
                                 'sha256': checksum, **details})
                    self._tokens[token] = (audit_id, ident, checksum, _stamp(eligible_at))
                observed = {row[0] for row in db.execute('SELECT partition_id FROM orphan_observations')}
                for ident in observed - current:
                    db.execute('DELETE FROM orphan_observations WHERE partition_id=?', (ident,))
                db.commit()
        return plan

    def delete_previewed(self, token, *, now=None):
        """Recheck references and bytes under exclusive writer lock, then unlink one file."""
        now = now or _now()
        saved = getattr(self, '_tokens', {}).get(token)
        if not saved:
            raise ValueError('CLEANUP_TOKEN')
        audit_id, ident, checksum, eligible_at = saved
        if now < datetime.fromisoformat(eligible_at):
            raise ValueError('CLEANUP_GRACE')
        with self._lock() as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            with closing(self._db()) as db:
                db.execute('BEGIN IMMEDIATE')
                refs, registered = self._registered(db)
                if refs.get(ident) or ident not in registered:
                    raise ValueError('PARTITION_REFERENCED')
                observation = db.execute('SELECT sha256,first_seen FROM orphan_observations WHERE partition_id=?', (ident,)).fetchone()
                if (not observation or observation['sha256'] != checksum or
                        now < datetime.fromisoformat(observation['first_seen']) + timedelta(seconds=self.grace_seconds)):
                    raise ValueError('CLEANUP_GRACE')
                path = self.root / 'versions' / (ident + '.parquet')
                if path.is_symlink() or not path.is_file() or digest(path) != checksum:
                    raise ValueError('PARTITION_CHANGED')
                row = db.execute('SELECT action,sha256 FROM storage_audit WHERE audit_id=?', (audit_id,)).fetchone()
                if not row or row['action'] != 'cleanup_preview' or row['sha256'] != checksum:
                    raise ValueError('CLEANUP_AUDIT')
                db.execute('UPDATE storage_audit SET action=?,at=?,details=? WHERE audit_id=?',
                           ('delete_pending', _stamp(now), json.dumps({'size_bytes': path.stat().st_size}), audit_id))
                db.commit()
                os.unlink(path)
                fsync_dir(path.parent)
                db.execute('BEGIN IMMEDIATE')
                db.execute('UPDATE storage_audit SET action=?,at=?,details=? WHERE audit_id=?',
                           ('deleted', _stamp(now), json.dumps({'size_bytes': 0}), audit_id))
                db.execute('DELETE FROM orphan_observations WHERE partition_id=?', (ident,))
                db.commit()
        del self._tokens[token]
        return {'deleted': ident, 'audit_id': audit_id}
