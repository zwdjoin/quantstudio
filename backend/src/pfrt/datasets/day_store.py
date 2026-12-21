"""Local TDX raw observations, never eligible for standardized PIT queries."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import math
import fcntl
import os
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory

import duckdb

from .catalog import external_root
from .day_audit import discover, valid_date
from .store import Store, digest, fsync_dir
from .tdx import DAY

COLUMNS = ("symbol", "source_row", "trade_date", "open_raw", "high_raw", "low_raw",
           "close_raw", "amount_raw", "volume_raw", "tail_raw", "quality")
TYPES = ("VARCHAR", "BIGINT", *("UINTEGER",)*5, "FLOAT", "UINTEGER", "UINTEGER", "VARCHAR")
SCHEMA = dict(zip(COLUMNS, TYPES))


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
    identity = fingerprint(['raw-v1', [(s, h) for s, _, h in entries]])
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
        checksum = digest(parquet)
        if dest.exists():
            if digest(dest) != checksum:
                raise ValueError('PARTITION_COLLISION')
        else:
            os.link(parquet, dest)
            fsync_dir(dest.parent)
    return dict(id=identity, group_id=group, checksum=checksum, counts=dict(counts))


def ingest(directory, destination, *, cancelled=lambda:False, progress=lambda value:None, commit_guard=lambda:True, task_id=None):
    source, root = external_root(directory), external_root(destination)
    if source == root or source in root.parents or root in source.parents:
        raise ValueError('OVERLAPPING_ROOTS')
    store = Store(root/'tdx-raw')
    lock_fd = os.open(store.root/'writer.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(lock_fd, 'a+b') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError('DATASET_WRITER_BUSY') from None
        return _ingest_locked(source, store, root, cancelled=cancelled, progress=progress, commit_guard=commit_guard, task_id=task_id)


def _ingest_locked(source, store, root, *, cancelled=lambda:False, progress=lambda value:None, commit_guard=lambda:True, task_id=None):
    with closing(store.db()) as db, duckdb.connect() as reader:
        reader.execute("set threads=2")
        reader.execute("set memory_limit='512MB'")
        reader.execute("set temp_directory='';")
        db.execute('CREATE TABLE IF NOT EXISTS day_versions(version TEXT PRIMARY KEY, manifest TEXT)')
        db.execute('CREATE TABLE IF NOT EXISTS day_parts(id TEXT PRIMARY KEY, metadata TEXT)')
        db.execute('CREATE TABLE IF NOT EXISTS task_publications(task_id TEXT PRIMARY KEY,version TEXT NOT NULL)')
        # Take the writer lock before checking the task's publication record.  The
        # version manifest, part metadata and idempotency record then share one
        # SQLite transaction and one durable commit point.
        db.execute('BEGIN IMMEDIATE')
        if task_id:
            prior=db.execute('SELECT version FROM task_publications WHERE task_id=?',(task_id,)).fetchone()
            if prior:
                row=db.execute('SELECT manifest FROM day_versions WHERE version=?',(prior[0],)).fetchone()
                if row:
                    db.rollback()
                    return json.loads(row[0])['summary']
        errors = Counter()
        groups = defaultdict(list)
        hashes = {}
        scanned=0
        discovered=list(discover(source, errors))
        for symbol, path in discovered:
            if cancelled(): raise RuntimeError('TASK_CANCELLED')
            raw = read_source(path)
            scanned+=1
            if scanned%64==0: progress({'phase':'scan','files_done':scanned,'files_total':len(discovered)})
            if not raw or len(raw) % DAY.size:
                errors['malformed_files'] += 1
                continue
            checksum = hashlib.sha256(raw).hexdigest()
            hashes[symbol] = checksum
            groups[bucket(symbol)].append((symbol, path, checksum))
        if not groups:
            raise ValueError('NO_VALID_INPUTS')
        previous = db.execute('SELECT manifest FROM day_versions ORDER BY rowid DESC LIMIT 1').fetchone()
        if previous and set(json.loads(previous[0])['hashes']) - hashes.keys():
            raise ValueError('SOURCE_REMOVAL_REQUIRES_REVIEW')
        version = fingerprint(['raw-v1', hashes, errors])
        parts = {}
        counts = Counter()
        for index, (group, entries) in enumerate(sorted(groups.items()),1):
            if cancelled(): raise RuntimeError('TASK_CANCELLED')
            progress({'phase':'partition','partitions_done':index-1,'partitions_total':len(groups)})
            identity = fingerprint(['raw-v1', [(s, h) for s, _, h in entries]])
            old = db.execute('SELECT metadata FROM day_parts WHERE id=?', (identity,)).fetchone()
            if old:
                part = json.loads(old[0])
                verified_path(store.root, part)
            else:
                store.require_space(8 * sum(p.stat().st_size for _, p, _ in entries))
                part = materialize(store, reader, group, entries)
                db.execute('INSERT INTO day_parts VALUES (?,?)', (identity, json.dumps(part)))
            parts[group] = part
            counts.update(part['counts'])
        if cancelled(): raise RuntimeError('TASK_CANCELLED')
        for entries in groups.values():
            for _, path, checksum in entries:
                if digest(path) != checksum:
                    raise ValueError('SOURCE_CHANGED')
        result = dict(version=version, files=len(hashes), partitions=len(parts),
                      records=sum(counts.values()), quarantined=sum(counts.values())-counts['UNCHECKED_UNITS'],
                      quality=dict(counts), rejected=dict(errors))
        manifest = dict(summary=result, hashes=hashes, parts=parts,
                        ingested_at=datetime.now(timezone.utc).isoformat())
        db.execute('INSERT OR IGNORE INTO day_versions VALUES (?,?)', (version, json.dumps(manifest)))
        if cancelled(): raise RuntimeError('TASK_CANCELLED')
        if not commit_guard(): raise RuntimeError('TASK_COMMIT_REJECTED')
        if task_id: db.execute('INSERT INTO task_publications VALUES (?,?)',(task_id,version))
        db.commit()
        fsync_dir(store.root)
        progress({'phase':'complete','files_done':len(hashes),'files_total':len(hashes),'partitions_done':len(parts),'partitions_total':len(parts)})
        return result


def verified_path(root, part):
    if not re.fullmatch('[a-f0-9]{64}', part['id']):
        raise ValueError('PARTITION_ID')
    path = root/'versions'/(part['id']+'.parquet')
    if path.parent.is_symlink() or path.is_symlink() or digest(path) != part['checksum']:
        raise ValueError('PARTITION_INTEGRITY')
    return path


def manifest_at(directory, version=None):
    root = external_root(directory)/'tdx-raw'
    catalog = root/'catalog.sqlite'
    if root.is_symlink() or catalog.is_symlink() or not catalog.is_file():
        raise ValueError('NO_CATALOG')
    lock_path=root/'writer.lock'
    lock = open(lock_path,'rb') if lock_path.exists() else open(catalog,'rb')
    with lock, closing(sqlite3.connect(catalog.as_uri()+'?mode=ro', uri=True)) as db:
        fcntl.flock(lock, fcntl.LOCK_SH)
        row = db.execute('SELECT manifest FROM day_versions WHERE ? IS NULL OR version=? '
                         'ORDER BY rowid DESC LIMIT 1', (version, version)).fetchone()
        if not row:
            raise ValueError('NO_VERSION')
        return root, json.loads(row[0])


def summary(directory):
    return manifest_at(directory)[1]['summary']


def sample(directory, version, symbol):
    if not re.fullmatch(r'(sh|sz|bj)[0-9]{6}', symbol) or not re.fullmatch('[a-f0-9]{64}', version):
        raise ValueError('QUERY_INVALID')
    root, manifest = manifest_at(directory, version)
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


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source')
    parser.add_argument('destination')
    args = parser.parse_args()
    print(json.dumps(ingest(args.source, args.destination)))
