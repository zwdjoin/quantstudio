"""Read-only TDX discovery and plan previews against the active Raw manifest."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import math
import os
import stat
import struct

from .data_operations import active_manifest
from .day_audit import discover, valid_date
from .day_store import fingerprint, manifest_at
from .tdx import DAY
from .tdx_real import read_raw_symbol

VERSION = 'tdx-scan-v1'
MAX_FILE_BYTES = 64 * 1024**2  # Same bound as DayStore.read_source.


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _inspect(path, check):
    """Hash and inspect in bounded blocks. File metadata is never a content hash."""
    counts = Counter()
    first = last = previous = None
    digest = hashlib.sha256()
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode):
            raise ValueError('SOURCE_NOT_REGULAR')
        if before.st_size > MAX_FILE_BYTES:
            raise ValueError('DAY_FILE_LIMIT')
        remaining = before.st_size
        while remaining:
            check()
            block = stream.read(min(32 * 4096, remaining))
            if not block:
                raise ValueError('SOURCE_CHANGED')
            remaining -= len(block)
            digest.update(block)
            # Truncated files still receive a fingerprint, but cannot be imported.
            if len(block) % DAY.size:
                counts['truncated'] += 1
                continue
            for day, o, h, low, c, amount, volume, tail in DAY.iter_unpack(block):
                counts['records'] += 1
                if not valid_date(day):
                    counts['date_errors'] += 1
                else:
                    if previous is not None and day <= previous:
                        counts['date_order'] += 1
                    previous = day
                    first = day if first is None else min(first, day)
                    last = day if last is None else max(last, day)
                if low == 0 or not low <= o <= h or not low <= c <= h:
                    counts['ohlc_errors'] += 1
                if not math.isfinite(amount) or amount < 0:
                    counts['amount_errors'] += 1
                if not volume or not amount:
                    counts['zero_activity'] += 1
        if (_identity(before) != _identity(os.fstat(stream.fileno()))
                or _identity(before) != _identity(path.lstat())):
            raise ValueError('SOURCE_CHANGED')
    if not before.st_size or before.st_size % DAY.size:
        counts['truncated'] += 1
    return dict(sha256=digest.hexdigest(), counts=dict(counts), start=first, end=last)


def _read_checked(path, expected, check):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_FILE_BYTES:
            raise ValueError('SOURCE_NOT_REGULAR')
        data = bytearray()
        digest = hashlib.sha256()
        while len(data) < before.st_size:
            check()
            block = stream.read(min(128 * 1024, before.st_size - len(data)))
            if not block:
                raise ValueError('SOURCE_CHANGED')
            digest.update(block)
            data.extend(block)
        if (_identity(before) != _identity(os.fstat(stream.fileno()))
                or _identity(before) != _identity(path.lstat()) or digest.hexdigest() != expected):
            raise ValueError('SOURCE_CHANGED')
    return data


def _compare(root, version, symbol, path, expected, check, snapshot, verified_parts):
    before = read_raw_symbol(root, version, symbol, snapshot=snapshot, verified_parts=verified_parts)
    data = _read_checked(path, expected, check)
    fields = ('trade_date', 'open_raw', 'high_raw', 'low_raw', 'close_raw',
              'amount_raw', 'volume_raw', 'tail_raw')
    old = {}
    for row in before:
        day = row['trade_date']
        if not valid_date(day) or day in old or not math.isfinite(row['amount_raw']):
            raise ValueError('RAW_COMPARISON_UNCERTAIN')
        old[day] = tuple(struct.pack('<f', row[k]) if k == 'amount_raw' else row[k] for k in fields)
    latest = max(old, default=0)
    new = {}
    for row in DAY.iter_unpack(data):
        day = row[0]
        if not valid_date(day) or day in new or not math.isfinite(row[5]):
            raise ValueError('SOURCE_COMPARISON_UNCERTAIN')
        new[day] = tuple(struct.pack('<f', value) if i == 5 else value for i, value in enumerate(row))
    revised = sum(new[d] != row for d, row in old.items() if d in new)
    removed = len(old.keys() - new.keys())
    inserted = sum(d <= latest for d in new.keys() - old.keys())
    appended = sum(d > latest for d in new.keys() - old.keys())
    return dict(revised=revised, removed=removed, inserted=inserted, appended=appended)


def scan_tdx(source, raw_root, *, authorize, check=lambda: None):
    """Return a private preview. Callers must supply a live authorization check."""
    authorize()
    previous = active_manifest(raw_root)
    old = previous['hashes'] if previous else {}
    version = previous['summary']['version'] if previous else None
    snapshot = manifest_at(raw_root, version) if version else None
    verified_parts = {}
    discovery = Counter()
    entries = []
    seen = set()
    for symbol, path in discover(source, discovery):
        check()
        if len(seen) % 64 == 0:
            authorize()
        seen.add(symbol)
        prior = old.get(symbol)
        item = dict(file_id=symbol, previous_sha256=prior, sha256=None, start=None, end=None,
                    quality='UNKNOWN', authorization='AUTHORIZED', action='REVIEW', reasons=[])
        try:
            info = _inspect(path, check)
            item.update(info)
            counts = info['counts']
            defects = any(counts.get(k, 0) for k in
                          ('truncated','date_errors','date_order','ohlc_errors','amount_errors','zero_activity'))
            item['quality'] = 'FLAGGED' if defects else 'STRUCTURE_OK'
            if counts.get('truncated'):
                item.update(change='INVALID')
                item['reasons'].append('DAY_TRUNCATED')
            elif info['sha256'] == prior:
                item.update(change='UNCHANGED', action='NONE')
            elif prior is None:
                item.update(change='NEW', action='REVIEW' if defects else 'IMPORT_CANDIDATE')
            else:
                diff = _compare(raw_root, version, symbol, path, info['sha256'], check, snapshot, verified_parts)
                item['comparison'] = diff
                historical = any(diff[k] for k in ('revised','removed','inserted'))
                item.update(change='HISTORICAL_REVISION' if historical else 'MODIFIED',
                            action='REVIEW' if historical or defects else 'IMPORT_CANDIDATE')
                if not historical and not diff['appended']:
                    item.update(change='INVALID', action='REVIEW')
                    item['reasons'].append('CONTENT_CHANGE_WITHOUT_DATE_CHANGE')
            if defects and item['action'] != 'NONE':
                item['reasons'].append('STRUCTURAL_QUALITY_REVIEW')
        except FileNotFoundError:
            if path.exists():
                item.update(change='INVALID', action='REVIEW')
                item['reasons'].append('RAW_OR_SOURCE_UNAVAILABLE')
            else:
                item.update(change='UNSTABLE', action='RESCAN')
                item['reasons'].append('SOURCE_DISAPPEARED')
        except InterruptedError:
            raise
        except (OSError, ValueError) as exc:
            code = str(exc) if isinstance(exc, ValueError) else 'SOURCE_UNREADABLE'
            if code == 'SOURCE_CHANGED':
                item.update(change='UNSTABLE', action='RESCAN')
            else:
                item.update(change='INVALID', action='REVIEW')
            item['reasons'].append(code if code in {
                'SOURCE_CHANGED','SOURCE_UNREADABLE','SOURCE_NOT_REGULAR','DAY_FILE_LIMIT',
                'RAW_COMPARISON_UNCERTAIN','SOURCE_COMPARISON_UNCERTAIN'} else 'FILE_CHECK_FAILED')
        entries.append(item)
    check()
    authorize()
    for symbol in sorted(old.keys() - seen):
        # An ambiguous discovery cannot prove that a previously imported file is absent.
        incomplete = bool(discovery)
        entries.append(dict(file_id=symbol, previous_sha256=old[symbol], sha256=None,
                            start=None, end=None, quality='UNKNOWN', authorization='AUTHORIZED',
                            change='INVALID' if incomplete else 'MISSING', action='REVIEW',
                            reasons=['DISCOVERY_INCOMPLETE' if incomplete else 'SOURCE_MISSING']))
    entries.sort(key=lambda e: e['file_id'])
    counts = Counter(e['change'] for e in entries)
    blocked = bool(discovery or any(e['action'] in ('REVIEW','RESCAN') for e in entries))
    status = 'REVIEW_REQUIRED' if blocked else ('PREVIEW' if any(
        e['action'] == 'IMPORT_CANDIDATE' for e in entries) else 'NO_CHANGES')
    identity = fingerprint([VERSION, 'tdx-local', 'tdx-raw-day', version, entries, dict(discovery)])
    return dict(provider_id='tdx-local', dataset_id='tdx-raw-day', plan_version=VERSION,
                plan_id=identity, baseline_version=version, created_at=datetime.now(timezone.utc).isoformat(),
                status=status, counts=dict(counts), discovery_warnings=dict(discovery), files=entries,
                financial_semantics='NOT_VERIFIED', authorization_scope='tdx-raw-day',
                executable=False)


def public_scan(plan, *, details=False):
    """Default CLI output omits per-file fingerprints and identifiers."""
    result = {k:v for k,v in plan.items() if k not in ('files','plan_id','baseline_version')}
    if details:
        result.update(files=plan['files'], plan_id=plan['plan_id'], baseline_version=plan['baseline_version'])
    return result
