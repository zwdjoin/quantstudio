"""Streaming, local-only structural anomaly aggregates for candidate TDX .day records."""
from collections import Counter
from datetime import date
import json
import math
import os
from pathlib import Path
import re
import stat

from .catalog import external_root
from .tdx import DAY, MARKETS
from .day_audit import save_report as _safe_save_report

CHUNK_RECORDS = 4096
LABELS = ('invalid_date', 'duplicate_date', 'non_monotonic_date', 'zero_price',
          'negative_price', 'high_below_low', 'open_outside_range',
          'close_outside_range', 'invalid_amount', 'zero_volume', 'zero_amount', 'nonzero_opaque_tail')


def _valid_date(value):
    try:
        date(value // 10000, value // 100 % 100, value % 100)
        return True
    except ValueError:
        return False


def _classify(record, previous):
    day, op, hi, lo, close, amount, volume, tail = record
    labels = set()
    valid = _valid_date(day)
    if not valid:
        labels.add('invalid_date')
    elif day == previous:
        labels.add('duplicate_date')
    elif previous and day < previous:
        labels.add('non_monotonic_date')
    prices = (op, hi, lo, close)
    if any(v == 0 for v in prices): labels.add('zero_price')
    if any(v < 0 for v in prices): labels.add('negative_price')
    if hi < lo: labels.add('high_below_low')
    if not lo <= op <= hi: labels.add('open_outside_range')
    if not lo <= close <= hi: labels.add('close_outside_range')
    if not math.isfinite(amount) or amount < 0: labels.add('invalid_amount')
    if volume == 0: labels.add('zero_volume')
    if amount == 0: labels.add('zero_amount')
    if tail: labels.add('nonzero_opaque_tail')
    return labels, day if valid else previous


def _files(root, result):
    seen = {}
    def fail(_): result['complete'] = False; result['file_classes']['discovery_error'] += 1
    for folder, dirs, names in os.walk(root, followlinks=False, onerror=fail):
        parent = Path(folder)
        for d in dirs:
            if (parent/d).is_symlink():
                result['complete'] = False
                result['file_classes']['directory_symlink'] += 1
        dirs[:] = [d for d in dirs if not (parent/d).is_symlink() and
                   ((parent == root and d in MARKETS) or (parent.parent == root and d == 'lday'))]
        for name in names:
            if not name.endswith('.day'): continue
            path = parent/name
            key = path.relative_to(root).as_posix().replace('\\', '/')
            m = re.fullmatch(r'(?:(sh|sz|bj)/lday/)?(sh|sz|bj)([0-9]{6})\.day', key)
            if not m or m[1] not in (None, m[2]) or path.is_symlink() or not path.is_file():
                result['complete'] = False
                result['file_classes']['rejected'] += 1; continue
            seen.setdefault((m[2], m[3]), []).append(path)
    for _, paths in sorted(seen.items()):
        if len(paths) != 1:
            result['complete'] = False
            result['file_classes']['duplicate_aliases'] += len(paths); continue
        yield paths[0]


def _open_relative(root_fd, relative):
    """Open a path beneath root_fd without following any directory or leaf symlink."""
    parts = Path(relative).parts
    if not parts or any(part in ('', '.', '..') for part in parts):
        raise OSError('UNSAFE_RELATIVE_PATH')
    parent_fd = os.dup(root_fd)
    try:
        for part in parts[:-1]:
            child_fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd)
            os.close(parent_fd)
            parent_fd = child_fd
        return os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent_fd)
    finally:
        os.close(parent_fd)



def analyze(directory):
    """Isolate each file transaction; failed or changing observations never merge."""
    root = external_root(directory)
    if not root.is_dir(): raise ValueError('DIRECTORY_REQUIRED')
    # Discovery is reused without interpreting a second binary layout.
    state = {'complete': True, 'file_classes': Counter()}
    paths = list(_files(root, state))
    report = {'schema_version': 3, 'complete': state['complete'], 'files': [],
              'records': 0, 'records_valid': 0, 'records_anomalous': 0,
              'anomalous_records': 0, 'label_hits': Counter(),
              'file_classes': state['file_classes'], 'tail_zero_nonzero': Counter(),
              'zero_volume_ohlc': Counter(), 'zero_activity_by_year': Counter(),
              'field_semantics': {k: 'UNKNOWN' for k in ('all', 'tail_meaning', 'price_unit', 'volume_unit', 'amount_unit', 'PIT')},
              'privacy': {'paths': False, 'symbols': False, 'raw_rows': False,
                          'external_release_allowed': False}}
    import hashlib
    salt = os.urandom(32)
    root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for path in paths:
            item = {'file_id': hashlib.blake2b(path.relative_to(root).as_posix().encode(), key=salt).hexdigest(),
                    'records_seen': 0, 'records_valid': 0, 'records_anomalous': 0,
                    'records_expected': None, 'records_unparsed': 0,
                    'records_rejected': 0, 'parse_errors': 0, 'file_status': 'FAILED'}
            counts = Counter(); tail = Counter(); zero = Counter(); by_year = Counter(); previous = 0
            bins = [0] * 256; top = Counter()
            runs = {kind: {'count': 0, 'records': 0, 'longest': 0,
                           'longest_start': None, 'longest_end': None,
                           'active': 0, 'active_start': None, 'active_end': None}
                    for kind in ('zero_volume_nonzero_ohlc', 'zero_volume_zero_ohlc', 'zero_amount')}
            zero_records = 0; adjacent_repeats = 0; previous_tail = None
            tail_min = tail_max = None
            try:
                relative = path.relative_to(root)
                with os.fdopen(_open_relative(root_fd, relative), 'rb') as stream:
                    initial = os.fstat(stream.fileno())
                    if not stat.S_ISREG(initial.st_mode): raise OSError('NOT_REGULAR')
                    if not initial.st_size:
                        item['file_status'] = 'EMPTY'
                    elif initial.st_size % DAY.size:
                        item['file_status'] = 'UNALIGNED'
                        item['unparsed_bytes'] = initial.st_size
                    else:
                        item['records_expected'] = initial.st_size // DAY.size
                        while True:
                            chunk = stream.read(CHUNK_RECORDS * DAY.size)
                            if not chunk: break
                            if len(chunk) % DAY.size: raise OSError('SHORT_READ')
                            for row in DAY.iter_unpack(chunk):
                                labels, previous = _classify(row, previous)
                                item['records_seen'] += 1
                                item['records_anomalous' if labels else 'records_valid'] += 1
                                counts.update(labels)
                                tail['nonzero' if row[7] else 'zero'] += 1
                                bins[row[7] >> 24] += 1
                                tail_min = row[7] if tail_min is None else min(tail_min, row[7])
                                tail_max = row[7] if tail_max is None else max(tail_max, row[7])
                                adjacent_repeats += int(previous_tail == row[7])
                                previous_tail = row[7]
                                if row[7] in top or len(top) < 64: top[row[7]] += 1
                                else:
                                    for key in list(top):
                                        top[key] -= 1
                                        if not top[key]: del top[key]
                                valid_day = _valid_date(row[0])
                                report_year = str(row[0] // 10000) if valid_day else 'INVALID_DATE'
                                if not row[6] or row[5] == 0:
                                    zero_records += 1
                                if not row[6]:
                                    category = 'zero_volume_zero_ohlc' if not any(row[1:5]) else 'zero_volume_nonzero_ohlc'
                                    zero[category] += 1
                                kinds = []
                                if not row[6]:
                                    kinds.append('zero_volume_zero_ohlc' if not any(row[1:5]) else 'zero_volume_nonzero_ohlc')
                                if row[5] == 0: kinds.append('zero_amount')
                                for kind, stat_row in runs.items():
                                    if kind in kinds:
                                        stat_row['records'] += 1
                                        stat_row['active'] += 1
                                        if stat_row['active'] == 1:
                                            stat_row['count'] += 1
                                            stat_row['active_start'] = report_year
                                        stat_row['active_end'] = report_year
                                        if stat_row['active'] > stat_row['longest']:
                                            stat_row['longest'] = stat_row['active']
                                            stat_row['longest_start'] = stat_row['active_start']
                                            stat_row['longest_end'] = stat_row['active_end']
                                    else:
                                        stat_row['active'] = 0
                                        stat_row['active_start'] = stat_row['active_end'] = None
                                if not row[6] or row[5] == 0:
                                    by_year[report_year] += 1
                        item['file_status'] = 'SUCCEEDED'
                    final = os.fstat(stream.fileno())
                after_fd = _open_relative(root_fd, relative)
                try:
                    after = os.fstat(after_fd)
                finally:
                    os.close(after_fd)
                identity = lambda st: (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns)
                if not identity(initial) == identity(final) == identity(after):
                    item['file_status'] = 'CHANGED'
            except OSError:
                item['file_status'] = 'FAILED'
                item['parse_errors'] += 1
            if item['file_status'] == 'SUCCEEDED':
                report['records'] += item['records_seen']
                report['records_valid'] += item['records_valid']
                report['records_anomalous'] += item['records_anomalous']
                report['label_hits'].update(counts)
                report['tail_zero_nonzero'].update(tail)
                report['zero_volume_ohlc'].update(zero)
                report['zero_activity_by_year'].update(by_year)
            else:
                report['complete'] = False
                item['records_rejected'] = item['records_expected'] or item['records_seen']
                if item['records_expected'] is not None:
                    item['records_unparsed'] = max(0, item['records_expected'] - item['records_seen'])
                item['records_valid'] = item['records_anomalous'] = 0
                item['quarantined_partial_statistics'] = True
                zero_records = 0
                runs = {kind: {'count': 0, 'records': 0, 'longest': 0,
                               'longest_start': None, 'longest_end': None}
                        for kind in runs}
                bins = [0] * 256
                tail_min = tail_max = None
                adjacent_repeats = 0
                top = Counter()
                by_year = Counter()
            item['zero_activity'] = {'records': zero_records,
                                     'run_summaries': {k: {name: value for name, value in v.items() if name != 'active'}
                                                       for k, v in runs.items()},
                                     'meaning': 'per-file consecutive record positions; dates are labels, not verified sessions; no cross-file merging'}
            quantiles = {}
            n = sum(bins)
            for q in (0.25, 0.5, 0.75, 0.95):
                cumulative = 0
                for index, count in enumerate(bins):
                    cumulative += count
                    if n and cumulative >= math.ceil(q * n):
                        quantiles[str(q)] = {'lower': index << 24, 'upper': ((index + 1) << 24) - 1}
                        break
            item['tail_summary'] = {'histogram_256_uint32_bins': bins, 'negative': 0,
                                    'minimum_bin': None if tail_min is None else tail_min >> 24,
                                    'maximum_bin': None if tail_max is None else tail_max >> 24,
                                    'adjacent_repeats': adjacent_repeats,
                                    'duplicate_occurrences_bounds': {'lower': adjacent_repeats, 'upper': max(0, n - 1)},
                                    'quantile_intervals': quantiles,
                                    'quantile_error': 'exact empirical quantile lies within bin; width 2**24; no rank approximation',
                                    'negative_explanation': 'unsigned candidate field',
                                    'heavy_hitter_lower_count_buckets': sorted((v // max(1, item['records_seen'] // 100) for v in top.values()), reverse=True)[:64],
                                    'algorithm': 'Misra-Gries capacity 64, additive frequency error <= N/65; histogram width 2**24; no exact quantiles'}
            item['record_accounting'] = {
                'records_expected': item['records_expected'],
                'records_seen': item['records_seen'],
                'records_valid': item['records_valid'],
                'records_anomalous': item['records_anomalous'],
                'records_rejected': item['records_rejected'],
                'records_unparsed': item['records_unparsed'],
                'meaning': 'expected records derive only from aligned initial byte length; read failures quarantine the whole file',
            }
            report['files'].append(item)
            report['file_classes'][item['file_status'].lower()] += 1
        report['anomalous_records'] = report['records_anomalous']
        skipped = sum(state['file_classes'].get(k, 0) for k in ('rejected', 'duplicate_aliases'))
        success = sum(x['file_status'] == 'SUCCEEDED' for x in report['files'])
        report['file_totals'] = {'total': len(paths) + skipped, 'succeeded': success,
                                'failed': len(paths) - success, 'skipped': skipped}
    finally:
        os.close(root_fd)
    report['status'] = 'COMPLETE' if report['complete'] else 'PARTIAL'
    report['format_candidates'] = {
        'aligned_candidate_layout': sum(x['file_status'] == 'SUCCEEDED' for x in report['files']),
        'unaligned_or_truncated_unknown': report['file_classes'].get('unaligned', 0),
    }
    report['header_status'] = 'NOT_INFERRED_NO_HEADER_CONTRACT'
    report['historical_format_status'] = 'UNKNOWN_ALIGNMENT_IS_NOT_VERSION_EVIDENCE'
    report['scan_accounting'] = {
        'files_seen': report['file_totals']['total'],
        'files_succeeded': report['file_totals']['succeeded'],
        'files_failed': report['file_totals']['failed'],
        'files_skipped': report['file_totals']['skipped'],
        'file_invariant': 'files_seen == files_succeeded + files_failed + files_skipped; counts only discovered candidate entries',
        'discovery_complete': state['complete'],
        'source_directory_total_known': state['complete'],
        'records_included': report['records'],
        'records_valid': report['records_valid'],
        'records_anomalous': report['records_anomalous'],
        'record_invariant': 'records_included == records_valid + records_anomalous',
    }
    return report


def save_report(value, output, source):
    return _safe_save_report(value, output, source)


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source_directory')
    parser.add_argument('--output', required=True, help='new private report path outside source and repository')
    parser.add_argument('--format', choices=('json',), default='json')
    parser.add_argument('--scope', choices=('all',), default='all')
    args = parser.parse_args()
    try:
        report = analyze(args.source_directory)
        save_report(report, args.output, args.source_directory)
        print(json.dumps({'report_created': True, 'complete': report['complete'], 'external_release_allowed': False}))
        return 0 if report['complete'] else 2
    except (OSError, ValueError):
        print(json.dumps({'report_created': False, 'complete': False, 'code': 'ANALYSIS_FAILED'}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
