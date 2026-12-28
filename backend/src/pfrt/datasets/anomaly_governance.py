"""Local, resumable investigation of existing DAY quality evidence."""
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, localcontext, ROUND_HALF_EVEN
import json
import os
import re
import sqlite3

import duckdb

from . import quality_engine as quality
from .day_store import manifest_at, verified_path
from .evidence_registry import Scope

ANALYZER = 'day-anomaly-v1'
RULES = ('OHLC', 'ORDER', 'PRICE_JUMP')
STATES = ('NEW','INVESTIGATING','VERIFIED','FALSE_POSITIVE','CONFIRMED_ERROR','RESOLVED','WAIVED')
TRANSITIONS = {
    'NEW': {'INVESTIGATING','WAIVED'},
    'INVESTIGATING': {'VERIFIED','FALSE_POSITIVE','CONFIRMED_ERROR','WAIVED'},
    'VERIFIED': {'INVESTIGATING','RESOLVED'},
    'FALSE_POSITIVE': {'INVESTIGATING','RESOLVED'},
    'CONFIRMED_ERROR': {'INVESTIGATING','RESOLVED'},
    'WAIVED': {'INVESTIGATING'},
    'RESOLVED': {'INVESTIGATING'},
}


def _store(path):
    from .catalog import external_root
    path = external_root(path)
    if any(parent.name == 'tdx-raw' for parent in path.parents) or (path.parent/'tdx-raw'/'catalog.sqlite').exists():
        raise ValueError('GOVERNANCE_OUTPUT_OVERLAP')
    if path.exists():
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)) as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='investigations'").fetchone():
                raise ValueError('GOVERNANCE_STORE_NOT_DEDICATED')
    return quality._private_catalog(path)


def _schema(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS investigations(id TEXT PRIMARY KEY, body TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS investigation_parts(id TEXT PRIMARY KEY, body TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS investigated_records(id TEXT PRIMARY KEY, part TEXT NOT NULL, body TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS investigated_part ON investigated_records(part);
    CREATE TABLE IF NOT EXISTS investigation_events(id TEXT PRIMARY KEY, record_id TEXT NOT NULL,
      at TEXT NOT NULL, body TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS investigation_event_record ON investigation_events(record_id,at);
    CREATE TABLE IF NOT EXISTS source_comparisons(id TEXT PRIMARY KEY, body TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS investigation_reassessments(id TEXT PRIMARY KEY, body TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS jump_research(id TEXT PRIMARY KEY, body TEXT NOT NULL);
    """)
    for table in ('investigations','investigation_parts','investigated_records',
                  'investigation_events','source_comparisons','investigation_reassessments','jump_research'):
        for action in ('UPDATE','DELETE'):
            db.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_{action.lower()}
                BEFORE {action} ON {table} BEGIN SELECT RAISE(ABORT,'GOVERNANCE_APPEND_ONLY'); END""")


def _read(db, table, ident):
    if not isinstance(ident, str) or not re.fullmatch('[a-f0-9]{64}', ident):
        raise ValueError('GOVERNANCE_ID')
    row = db.execute(f'SELECT body FROM {table} WHERE id=?', (ident,)).fetchone()
    if not row:
        raise KeyError('GOVERNANCE_NOT_FOUND')
    body = json.loads(row[0])
    if quality.identity(body) != ident:
        raise ValueError('GOVERNANCE_INTEGRITY')
    return body


def _save(db, table, body, extra=()):
    ident = quality.identity(body)
    values = (ident, *extra, quality.canonical(body))
    db.execute(f"INSERT OR IGNORE INTO {table} VALUES({','.join('?' for _ in values)})", values)
    return ident


def _rows(reader, path, scope, rules):
    filters = []
    for bound, op in ((scope['start'], '>='), (scope['end'], '<=')):
        if bound is not None:
            filters.append(f'trade_date {op} {int(bound)}')
    selected = ' AND '.join(filters) or 'true'
    predicates = {
        'OHLC': 'least(open_raw,high_raw,low_raw,close_raw)<=0 OR low_raw>high_raw OR open_raw NOT BETWEEN low_raw AND high_raw OR close_raw NOT BETWEEN low_raw AND high_raw',
        'ORDER': 'trade_date <= previous_date',
        'PRICE_JUMP': 'previous_close>0 AND abs(close_raw::DOUBLE/previous_close-1)>0.5',
    }
    expressions = ','.join(f'({predicates[r]}) AS flag_{r}' for r in rules)
    flags = ' OR '.join('flag_'+r for r in rules)
    sql = """WITH ordered AS (
      SELECT *, lag(close_raw) OVER(PARTITION BY symbol ORDER BY source_row) previous_close,
      lag(trade_date) OVER(PARTITION BY symbol ORDER BY source_row) preceding_date,
      max(CASE WHEN try_strptime(cast(trade_date AS VARCHAR),'%Y%m%d') IS NOT NULL
        THEN trade_date END) OVER(PARTITION BY symbol ORDER BY source_row
        ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) previous_date,
      count(*) OVER(PARTITION BY symbol,trade_date) date_count
      FROM read_parquet(?)), flagged AS (SELECT *, """+expressions+""" FROM ordered WHERE """+selected+""")
      SELECT * FROM flagged WHERE """+flags+""" ORDER BY symbol,source_row"""
    cursor = reader.execute(sql, [str(path)])
    names = [c[0] for c in cursor.description]
    while batch := cursor.fetchmany(2000):
        for row in batch:
            yield dict(zip(names, row))


def classify(row, rule):
    """Structural descriptions only. No causal claim follows from a price jump."""
    reasons = []
    o,h,l,c = (row[k+'_raw'] for k in ('open','high','low','close'))
    if rule == 'OHLC':
        if min(o,h,l,c) == 0: reasons.append('ZERO_PRICE')
        if h < o: reasons.append('HIGH_BELOW_OPEN')
        if h < c: reasons.append('HIGH_BELOW_CLOSE')
        if l > o: reasons.append('LOW_ABOVE_OPEN')
        if l > c: reasons.append('LOW_ABOVE_CLOSE')
        if h < l: reasons.append('HIGH_BELOW_LOW')
    elif rule == 'ORDER':
        if row['date_count'] > 1: reasons.append('DUPLICATE_DATE')
        if row['previous_date'] is not None and row['trade_date'] < row['previous_date']:
            reasons.append('DATE_BEFORE_PRIOR_MAX')
    elif rule == 'PRICE_JUMP':
        reasons.append('RAW_CLOSE_UP' if c > row['previous_close'] else 'RAW_CLOSE_DOWN')
    return dict(technical_reasons=reasons, cause='UNKNOWN', state='NEW',
                calendar='UNKNOWN', corporate_action='UNKNOWN', revision='UNKNOWN',
                security_type='UNKNOWN', market_hint=row['symbol'][:2],
                source='tdx-local', price_basis='UNKNOWN')


def analyze(raw_root, quality_path, run_id, output, *, symbols=(), start=None, end=None, rules=RULES,
            check=lambda:None):
    """Read only flagged partitions. Checkpoints and records are written to a separate private catalog."""
    from .catalog import external_root
    output = external_root(output)
    raw_root = external_root(raw_root)
    if output == quality_path.resolve() or output.is_relative_to(raw_root):
        raise ValueError('GOVERNANCE_OUTPUT_OVERLAP')
    if not rules or len(set(rules)) != len(rules) or set(rules)-set(RULES):
        raise ValueError('GOVERNANCE_RULE')
    if any(not re.fullmatch('(sh|sz|bj)[0-9]{6}', s) for s in symbols):
        raise ValueError('GOVERNANCE_SYMBOL')
    from .day_audit import valid_date
    if any(type(d) is not int or not valid_date(d) for d in (start,end) if d is not None) or (
            start is not None and end is not None and start>end):
        raise ValueError('GOVERNANCE_DATE')
    report = quality.get_report(quality_path, run_id)
    if report['scope'] != dict(start=None,end=None):
        raise ValueError('GOVERNANCE_FULL_QUALITY_SCOPE_REQUIRED')
    root, manifest = manifest_at(raw_root, report['version'])
    if report['stale'] or quality.identity(manifest) != report['manifest_id'] or report['executor'] != quality.EXECUTOR:
        raise ValueError('GOVERNANCE_INPUT_CHANGED')
    scope = dict(symbols=sorted(set(symbols)), start=start, end=end, rules=sorted(rules))
    plan = dict(quality_evidence=report['evidence_id'], version=report['version'],
                manifest=report['manifest_id'], analyzer=ANALYZER, scope=scope)
    plan_id = quality.identity(plan)
    with closing(_store(output)) as store, closing(
            sqlite3.connect(quality_path.as_uri()+'?mode=ro', uri=True)) as evidence, duckdb.connect() as reader:
        _schema(store)
        reader.execute('SET threads=2')
        reader.execute("SET memory_limit='256MB'")
        totals = Counter()
        distribution = Counter()
        reasons = Counter()
        parts = {}
        for group, ref in sorted(report['partitions'].items()):
            check()
            result = quality._get(evidence, ref)['result']
            expected = {r:result['counts'].get(r,0) for r in rules}
            if not any(expected.values()):
                continue
            if group not in manifest['parts']:
                raise ValueError('GOVERNANCE_INPUT_CHANGED')
            part_key = quality.identity(dict(plan=plan_id, partition=group, quality_partition=ref))
            row = store.execute('SELECT id FROM investigation_parts WHERE id IN '
                                '(SELECT id FROM investigation_parts WHERE json_extract(body,\'$.key\')=?)',
                                (part_key,)).fetchone()
            if row:
                part = _read(store, 'investigation_parts', row[0])
            else:
                path = verified_path(root, manifest['parts'][group], check)
                counts = {}
                full_counts = {}
                records = []
                bins, why = Counter(), Counter()
                for index, raw in enumerate(_rows(reader, path, dict(start=None,end=None), rules)):
                    if index % 256 == 0:
                        check()
                    for rule in rules:
                        if not raw['flag_'+rule]:
                            continue
                        full_counts[rule] = full_counts.get(rule,0)+1
                        if (symbols and raw['symbol'] not in symbols or start is not None and raw['trade_date']<start
                                or end is not None and raw['trade_date']>end):
                            continue
                        detail = classify(raw,rule)
                        detail.update(symbol=raw['symbol'], source_row=raw['source_row'], date=raw['trade_date'],
                                      previous_date=raw['previous_date'], previous_close=raw['previous_close'],
                                      raw_prices=[raw[k+'_raw'] for k in ('open','high','low','close')], rule=rule,
                                      version=report['version'], partition=group, quality_partition=ref)
                        records.append(detail)
                        price = raw['close_raw']
                        price_bin = 'ZERO' if price == 0 else '10^'+str(len(str(price))-1)
                        bins[quality.canonical([rule, detail['market_hint'], 'UNKNOWN',
                                                str(raw['trade_date'])[:4], price_bin])] += 1
                        why.update(rule+':'+r for r in detail['technical_reasons'])
                        counts[rule] = counts.get(rule,0)+1
                if any(full_counts.get(r,0)!=expected[r] for r in rules):
                    raise ValueError('GOVERNANCE_COUNT_MISMATCH')
                record_ids = [quality.identity(r) for r in records]
                part = dict(key=part_key, partition=group, counts=counts, records=record_ids, distribution=dict(bins), reasons=dict(why))
                check()
                with store:
                    part_id = _save(store,'investigation_parts',part)
                    for record in records:
                        _save(store,'investigated_records',record,(part_id,))
            distribution.update(part['distribution'])
            reasons.update(part['reasons'])
            parts[group] = quality.identity(part)
            for rule, count in part['counts'].items():
                totals[rule] = totals.get(rule,0)+count
        body = dict(plan=plan, partitions=parts, counts=dict(totals), distribution=dict(distribution), reasons=dict(reasons))
        with store:
            ident = _save(store,'investigations',body)
        return dict(id=ident, counts=dict(totals), reasons=dict(reasons), distribution=dict(distribution), partitions=len(parts), cause='UNKNOWN',
                    independent_records=0, publication='BLOCKED')


def record_event(path, record_id, *, state, actor, reason, registry=None, scope=None,
                 cause='UNKNOWN', expires_at=None, recheck=None, raw_root=None, quality_path=None):
    """Append a review. Signed decisions and a new quality run are required for resolution."""
    if state not in STATES or not actor or not reason or cause not in (
            'UNKNOWN','MARKET_MOVE','CORPORATE_ACTION','EX_DIVIDEND','SUSPENSION',
            'SECURITY_STATUS','HISTORICAL_REVISION','UNIT_ERROR','SOURCE_DIFFERENCE','PARSER_ERROR'):
        raise ValueError('GOVERNANCE_DECISION')
    with closing(_store(path)) as db:
        _schema(db)
        db.execute('BEGIN IMMEDIATE')
        record = _read(db, 'investigated_records', record_id)
        last = db.execute('SELECT id,body FROM investigation_events WHERE record_id=? ORDER BY rowid DESC LIMIT 1',
                          (record_id,)).fetchone()
        prior = 'NEW'
        if last:
            event = _read(db, 'investigation_events', last[0])
            prior = event['state']
        if state not in TRANSITIONS.get(prior, set()):
            raise ValueError('GOVERNANCE_TRANSITION')
        if state in ('VERIFIED','FALSE_POSITIVE','CONFIRMED_ERROR','RESOLVED'):
            if registry is None or scope != Scope('TDX_LOCAL','raw',record['version']):
                raise PermissionError('GOVERNANCE_EVIDENCE_REQUIRED')
            proof = registry.verified(scope, 'RAW', 'ANOMALY:'+record_id)
            expected = dict(record_id=record_id, state=state, cause=cause, actor=actor,
                            reason=reason, recheck=recheck)
            if not proof or any(proof['details'].get(k) != v for k,v in expected.items()):
                raise PermissionError('GOVERNANCE_EVIDENCE_REQUIRED')
            support = proof['details'].get('support')
            if not isinstance(support, list) or not support:
                raise PermissionError('GOVERNANCE_EVIDENCE_REQUIRED')
            required_kind = {'MARKET_MOVE':'PRICE','CORPORATE_ACTION':'ACTION','EX_DIVIDEND':'ACTION',
                'SUSPENSION':'RAW','SECURITY_STATUS':'SOURCE','HISTORICAL_REVISION':'RAW',
                'UNIT_ERROR':'SEMANTICS','SOURCE_DIFFERENCE':'PRICE','PARSER_ERROR':'FORMAT'}.get(cause)
            supported_cause = required_kind is None
            for item in support:
                if not isinstance(item, dict) or item.get('kind') not in ('RAW','SOURCE','SEMANTICS','ACTION','PRICE','FORMAT'):
                    raise PermissionError('GOVERNANCE_EVIDENCE_REQUIRED')
                linked = registry.verified(scope, item['kind'], item.get('subject'))
                if not linked or linked['evidence_id'] != item.get('evidence_id') or linked['evidence_id'] == proof['evidence_id']:
                    raise PermissionError('GOVERNANCE_EVIDENCE_REQUIRED')
                from datetime import date
                encoded = str(record['date'])
                observed = date(int(encoded[:4]),int(encoded[4:6]),int(encoded[6:])).isoformat()
                details = linked['details']
                if (item['kind'] == required_kind and details.get('symbol') == record['symbol']
                        and observed in (details.get('date'),details.get('effective_date'))):
                    supported_cause = True
            if not supported_cause:
                raise PermissionError('GOVERNANCE_EVIDENCE_REQUIRED')
            evidence_id = proof['evidence_id']
        else:
            evidence_id = None
        if state == 'WAIVED':
            try:
                expiry = datetime.fromisoformat(expires_at)
                if expiry.tzinfo is None or expiry <= datetime.now(timezone.utc):
                    raise ValueError()
            except (ValueError, TypeError):
                raise ValueError('GOVERNANCE_EXPIRY') from None
        if state == 'RESOLVED':
            if not recheck or not raw_root or not quality_path:
                raise ValueError('GOVERNANCE_RECHECK_REQUIRED')
            new = quality.get_report(quality_path, recheck)
            if new['stale'] or new['version'] == record['version'] or new['scope'] != dict(start=None,end=None):
                raise ValueError('GOVERNANCE_RECHECK_REQUIRED')
            with closing(sqlite3.connect(quality_path.as_uri()+'?mode=ro', uri=True)) as qdb:
                original_inputs = quality._get(qdb, record['quality_partition'])['inputs']
            if (original_inputs['rules'], original_inputs['executor']) != (new['rules_hash'], new['executor']):
                raise ValueError('GOVERNANCE_RECHECK_REQUIRED')
            old_root, old = manifest_at(raw_root, record['version'])
            _, newer = manifest_at(raw_root, new['version'])
            group, rule = record['partition'], record['rule']
            if group not in newer['parts'] or quality.identity(newer) != new['manifest_id']:
                raise ValueError('GOVERNANCE_RECHECK_REQUIRED')
            with closing(sqlite3.connect(quality_path.as_uri()+'?mode=ro', uri=True)) as qdb:
                part = quality._get(qdb, new['partitions'][group])['result']
            if part['counts'].get(rule) != 0:
                raise ValueError('GOVERNANCE_RECHECK_REQUIRED')
            # Verify every affected row in the original partition, including rows outside the sample.
            old_report = dict(version=record['version'], scope=dict(start=None,end=None),
                              rules_hash=new['rules_hash'], executor=new['executor'])
            from .quality_engine import _verify_repair
            _verify_repair(raw_root, old_report, new, dict(partition=group), rule)
        event = dict(record_id=record_id, state=state, previous=prior, actor=actor, reason=reason,
                     cause=cause, evidence_id=evidence_id, expires_at=expires_at, recheck=recheck,
                     at=datetime.now(timezone.utc).isoformat())
        ident = _save(db, 'investigation_events', event, (record_id, event['at']))
        db.commit()
        return dict(id=ident, **event)


FIELDS = ('open','high','low','close','volume','turnover')


def _source(sources, scope, source_id, content_hash):
    declaration = sources.describe(scope, source_id)
    if (not declaration or declaration['verification_status'] != 'VERIFIED'
            or sources.authorized_sources(scope, 'personal_local').get(source_id) != scope.version
            or declaration['content_hash'] != content_hash
            or sources.authorized_sources(scope, 'conversion').get(source_id) != scope.version):
        raise PermissionError('COMPARISON_SOURCE_NOT_AUTHORIZED')
    # The signed declaration covers the additional upstream lineage fields.
    full = sources.declarations[(scope, source_id)]
    upstream = full.get('upstream_ids')
    if not isinstance(upstream, list) or not upstream or not all(isinstance(x,str) and x for x in upstream):
        raise PermissionError('COMPARISON_LINEAGE_UNKNOWN')
    return set(upstream)


def _semantics(registry, scope, subject, symbol):
    proof = registry.verified(scope, 'SEMANTICS', subject+symbol)
    if not proof:
        raise PermissionError('COMPARISON_SEMANTICS_UNKNOWN')
    d = proof['details']
    if (d.get('symbol') != symbol or d.get('source_version') != scope.version
            or d.get('price_basis') != 'RAW' or not d.get('start') or not d.get('end')
            or not d.get('instrument_id') or not d.get('exchange')
            or set(d.get('scales', {})) != set(FIELDS) or set(d.get('units', {})) != set(FIELDS)):
        raise PermissionError('COMPARISON_SEMANTICS_UNKNOWN')
    scales = {k: Decimal(str(v)) for k,v in d['scales'].items()}
    if any(not v.is_finite() or v<=0 for v in scales.values()):
        raise ValueError('COMPARISON_SCALE')
    return d, scales, proof['evidence_id']


def _decimal_compare(raw, scale_a, reference, scale_b, places=None, rounding=None):
    with localcontext() as ctx:
        ctx.prec = 200
        actual, ref = raw*scale_a, reference*scale_b
        if not actual.is_finite() or not ref.is_finite():
            raise ValueError('COMPARISON_NUMBER')
        status = 'MATCH' if actual == ref else 'DIFFERENT'
        if status != 'MATCH' and rounding == 'HALF_EVEN' and type(places) is int and 0 <= places <= 12:
            quantum = Decimal(1).scaleb(-places)*scale_b
            if (actual/quantum).quantize(Decimal(1), rounding=ROUND_HALF_EVEN)*quantum == ref:
                status = 'DISPLAY_MATCH'
        return dict(raw=str(actual), reference=str(ref), delta=str(actual-ref), status=status)


def compare_reference(raw_root, version, symbol, reference_bytes, reference_scope, source_id, registry, sources):
    """Compare an operator-supplied JSON file using signed scope, lineage and unit evidence."""
    from .tdx_real import read_raw_symbol
    from .trust_registry import digest
    import hashlib
    if not isinstance(reference_bytes, bytes) or len(reference_bytes)>16*1024*1024:
        raise ValueError('COMPARISON_REFERENCE')
    raw_scope = Scope('TDX_LOCAL','raw',version)
    if sources.evidence is not registry:
        raise PermissionError('COMPARISON_SOURCE_NOT_AUTHORIZED')
    a = _source(sources, raw_scope, 'TDX_LOCAL', version)
    b = _source(sources, reference_scope, source_id, hashlib.sha256(reference_bytes).hexdigest())
    if a & b or source_id == 'TDX_LOCAL':
        raise PermissionError('COMPARISON_SOURCE_NOT_INDEPENDENT')
    left, scales_a, proof_a = _semantics(registry, raw_scope, 'DAY:', symbol)
    right, scales_b, proof_b = _semantics(registry, reference_scope, 'BAR:', symbol)
    if (left['instrument_id'],left['exchange']) != (right['instrument_id'],right['exchange']):
        raise PermissionError('COMPARISON_IDENTITY_MISMATCH')
    if left['units'] != right['units'] or any(not v or v=='UNKNOWN' for v in left['units'].values()):
        raise PermissionError('COMPARISON_UNIT_MISMATCH')
    reference = json.loads(reference_bytes)
    if (reference.get('symbol') != symbol or reference.get('price_basis') != 'RAW'
            or reference.get('source_id') != source_id or not isinstance(reference.get('rows'), list)
            or not 1 <= len(reference['rows']) <= 100000):
        raise ValueError('COMPARISON_SCOPE')
    rows = read_raw_symbol(raw_root, version, symbol)
    by_date = {}
    for row in rows:
        by_date.setdefault(row['trade_date'], []).append(row)
    seen, results = set(), []
    for row in reference['rows']:
        from .model import day
        date = day(row['date'])
        if date in seen:
            raise ValueError('COMPARISON_DUPLICATE_DATE')
        seen.add(date)
        if not all(d['start'] <= date <= d['end'] for d in (left,right)):
            raise PermissionError('COMPARISON_DATE_SCOPE')
        matches = by_date.get(int(date.replace('-','')), [])
        if len(matches)!=1:
            results.append(dict(date=date, status='NOT_VERIFIED', reason='RAW_DATE_MISSING_OR_DUPLICATE'))
            continue
        raw = matches[0]
        values = {k: Decimal(raw[k+'_raw']) for k in FIELDS[:4]}
        values.update(volume=Decimal(raw['volume_raw']), turnover=Decimal.from_float(raw['amount_raw']))
        fields = {}
        for field in FIELDS:
            try:
                ref = Decimal(str(row[field]))
            except (KeyError, InvalidOperation, TypeError):
                raise ValueError('COMPARISON_NUMBER') from None
            fields[field] = _decimal_compare(values[field], scales_a[field], ref, scales_b[field],
                right.get('display_decimals', {}).get(field), right.get('rounding'))
        from .financial_evidence_audit import float32_ulp
        ulp = float32_ulp(raw['amount_raw'])
        fields['turnover']['raw_float32_ulp'] = str(ulp) if ulp is not None else None
        results.append(dict(date=date, fields=fields, status=('MATCH' if all(
            x['status']=='MATCH' for x in fields.values()) else 'DISPLAY_MATCH' if all(
            x['status'] in ('MATCH','DISPLAY_MATCH') for x in fields.values()) else 'DIFFERENT')))
    body = dict(version=version, symbol=symbol, source=source_id, reference_version=reference_scope.version, raw_source='TDX_LOCAL',
                scope=dict(provider=reference_scope.provider,dataset=reference_scope.dataset),
                instrument_id=left['instrument_id'], exchange=left['exchange'],
                reference_sha256=hashlib.sha256(reference_bytes).hexdigest(), price_basis='RAW',
                units=left['units'], method='decimal_and_explicit_display_v1', evidence=[proof_a,proof_b],
                results=results, independent_lineage='SIGNED_DISJOINT', publication='BLOCKED')
    return dict(id=digest(body), **body)


def save_comparison(path, report):
    body = {k:v for k,v in report.items() if k!='id'}
    if quality.identity(body) != report['id']:
        raise ValueError('COMPARISON_INTEGRITY')
    from .catalog import external_root
    path = external_root(path)
    with closing(_store(path)) as db:
        _schema(db)
        with db:
            return _save(db,'source_comparisons',body)


def investigation(path, ident):
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)) as db:
        return _read(db, 'investigations', ident)


def records(path, ident, *, offset=0, limit=100, rule=None):
    if offset < 0 or not 1 <= limit <= 500 or rule is not None and rule not in RULES:
        raise ValueError('GOVERNANCE_PAGE')
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)) as db:
        report = _read(db, 'investigations', ident)
        result = []
        total = 0
        for part_id in report['partitions'].values():
            part = _read(db, 'investigation_parts', part_id)
            for record_id in part['records']:
                record = _read(db, 'investigated_records', record_id)
                if rule and record['rule'] != rule:
                    continue
                if offset <= total < offset+limit:
                    events = []
                    for row in db.execute('SELECT id FROM investigation_events WHERE record_id=? ORDER BY rowid', (record_id,)):
                        events.append(_read(db, 'investigation_events', row[0]))
                    result.append(dict(id=record_id, **record, events=events,
                                       current_state=events[-1]['state'] if events else 'NEW'))
                total += 1
        return dict(total=total, records=result)


def record(path, ident):
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)) as db:
        return _read(db, 'investigated_records', ident)


def jump_assessment(record, policy, *, registry=None, scope=None):
    """Evaluate an explicitly versioned research threshold only for verified identity."""
    if record.get('rule') != 'PRICE_JUMP' or not policy.get('version'):
        raise ValueError('JUMP_POLICY')
    if registry is None or scope != Scope('TDX_LOCAL','raw',record['version']):
        return dict(status='UNKNOWN', reason='IDENTITY_EVIDENCE_MISSING')
    proof = registry.verified(scope, 'SOURCE', 'IDENTITY:'+record['symbol'])
    if not proof:
        return dict(status='UNKNOWN', reason='IDENTITY_EVIDENCE_MISSING')
    d = proof['details']
    from datetime import date
    encoded = str(record['date'])
    try:
        observed = date(int(encoded[:4]),int(encoded[4:6]),int(encoded[6:])).isoformat()
    except (ValueError, TypeError):
        return dict(status='UNKNOWN', reason='IDENTITY_DATE_UNVERIFIED')
    if not d.get('start') or not d.get('end') or not d['start'] <= observed <= d['end']:
        return dict(status='UNKNOWN', reason='IDENTITY_DATE_UNVERIFIED')
    threshold = policy.get('thresholds', {}).get(d.get('market'), {}).get(d.get('security_type'))
    if threshold is None:
        return dict(status='UNKNOWN', reason='THRESHOLD_NOT_DEFINED')
    threshold = Decimal(str(threshold))
    if not threshold.is_finite() or threshold <= 0 or not record.get('previous_close'):
        raise ValueError('JUMP_THRESHOLD')
    change = abs(Decimal(record['raw_prices'][3])/Decimal(record['previous_close'])-1)
    return dict(status='WARNING' if change>threshold else 'BELOW_THRESHOLD',
                threshold=str(threshold), policy=policy['version'], policy_hash=quality.identity(policy),
                identity_evidence=proof['evidence_id'], cause='UNKNOWN', publication='BLOCKED')


ACTION_FIELDS = ('cash_per_share','bonus_ratio','transfer_ratio','rights_ratio','rights_price')
ACTION_TYPES = ('CASH_DIVIDEND','BONUS','CAPITALIZATION','RIGHTS_ISSUE','SPLIT','REVERSE_SPLIT','COMBINED')


def compare_actions(left_bytes, left_scope, left_source, right_bytes, right_scope, right_source,
                    registry, sources, symbol):
    """Compare independently authorized event histories without calculating adjusted prices."""
    import hashlib
    from .model import day
    if sources.evidence is not registry:
        raise PermissionError('COMPARISON_SOURCE_NOT_AUTHORIZED')
    sets, metadata, origins = [], [], []
    for payload, scope, source in ((left_bytes,left_scope,left_source),(right_bytes,right_scope,right_source)):
        if not isinstance(payload, bytes) or len(payload)>16*1024*1024:
            raise ValueError('ACTION_REFERENCE')
        sha = hashlib.sha256(payload).hexdigest()
        origins.append(_source(sources,scope,source,sha))
        proof = registry.verified(scope,'ACTION','EVENTS:'+symbol)
        if not proof:
            raise PermissionError('ACTION_EVIDENCE_UNKNOWN')
        d = proof['details']
        if (d.get('content_hash')!=sha or d.get('source_version')!=scope.version
                or d.get('symbol')!=symbol or not d.get('instrument_id')
                or d.get('terms_basis')!='PER_OLD_SHARE' or not d.get('currency')
                or not d.get('start') or not d.get('end')):
            raise PermissionError('ACTION_EVIDENCE_UNKNOWN')
        value = json.loads(payload)
        if value.get('symbol')!=symbol or value.get('source_id')!=source or not isinstance(value.get('events'),list):
            raise ValueError('ACTION_REFERENCE')
        indexed = {}
        for event in value['events']:
            when = day(event['ex_date'])
            kind = event['type']
            if kind not in ACTION_TYPES or not d['start'] <= when <= d['end']:
                raise ValueError('ACTION_SCOPE')
            key = (when,kind)
            if key in indexed:
                raise ValueError('ACTION_DUPLICATE_OR_REVISION')
            terms = {}
            for field in ACTION_FIELDS:
                value = event.get(field)
                if value is None:
                    terms[field] = None
                    continue
                try:
                    number = Decimal(str(value))
                except InvalidOperation:
                    raise ValueError('ACTION_NUMBER') from None
                if not number.is_finite() or number<0:
                    raise ValueError('ACTION_NUMBER')
                terms[field] = str(number.normalize())
            indexed[key] = dict(terms=terms, revision=event.get('revision'))
        sets.append(indexed)
        metadata.append(dict(instrument_id=d['instrument_id'],currency=d['currency'],start=d['start'],
                             end=d['end'],complete=d.get('complete') is True,evidence=proof['evidence_id'],
                             source=source,version=scope.version,sha256=sha))
    if origins[0] & origins[1] or left_source == right_source:
        raise PermissionError('COMPARISON_SOURCE_NOT_INDEPENDENT')
    a,b = metadata
    if (a['instrument_id'],a['currency'],a['start'],a['end']) != (b['instrument_id'],b['currency'],b['start'],b['end']):
        raise PermissionError('ACTION_SCOPE')
    results = []
    for key in sorted(sets[0].keys() | sets[1].keys()):
        x,y = sets[0].get(key),sets[1].get(key)
        if x is None or y is None:
            status = 'DIFFERENT' if a['complete'] and b['complete'] else 'UNKNOWN'
        elif any(x['terms'][f] is None or y['terms'][f] is None for f in ACTION_FIELDS):
            conflict = any(x['terms'][f] is not None and y['terms'][f] is not None
                           and x['terms'][f] != y['terms'][f] for f in ACTION_FIELDS)
            status = 'DIFFERENT' if conflict else 'UNKNOWN'
        else:
            status = 'MATCH' if x['terms']==y['terms'] else 'DIFFERENT'
        results.append(dict(ex_date=key[0],type=key[1],left=x,right=y,status=status))
    body = dict(method='event_terms_exact_v1',sources=metadata,results=results,
                coverage='VERIFIED' if a['complete'] and b['complete'] else 'UNKNOWN',
                publication='BLOCKED')
    return dict(id=quality.identity(body), **body)


def reassess(store_path, investigation_id, quality_path, new_run_id):
    """Record a fresh eligibility assessment without changing any quality or Raw evidence."""
    report = investigation(store_path, investigation_id)
    new = quality.get_report(quality_path, new_run_id)
    if new['stale'] or new['scope'] != dict(start=None,end=None):
        raise ValueError('GOVERNANCE_RECHECK_REQUIRED')
    with closing(_store(store_path)) as db:
        _schema(db)
        states = Counter()
        for part_id in report['partitions'].values():
            part = _read(db, 'investigation_parts', part_id)
            for record_id in part['records']:
                row = db.execute('SELECT id FROM investigation_events WHERE record_id=? ORDER BY rowid DESC LIMIT 1',
                                 (record_id,)).fetchone()
                state = _read(db,'investigation_events',row[0])['state'] if row else 'NEW'
                if state == 'RESOLVED':
                    event = _read(db,'investigation_events',row[0])
                    if event['recheck'] != new_run_id:
                        state = 'RECHECK_REQUIRED'
                states[state] += 1
        body = dict(investigation=investigation_id, old_version=report['plan']['version'],
                    new_version=new['version'], quality_evidence=new['evidence_id'],
                    quality_run=new_run_id, states=dict(states), technical=new['technical'],
                    standard=new['standard_gate'], research=new['research_gate'],
                    pit=new['semantic']['PIT'], publication='BLOCKED')
        with db:
            ident = _save(db,'investigation_reassessments',body)
        return dict(id=ident, **body)


def scan_jump_policy(raw_root, version, symbols, start, end, policy, registry):
    """Run a bounded research policy on selected securities, including lower thresholds."""
    from .model import day
    from .tdx_real import read_raw_symbol
    if not symbols or len(symbols)>1000 or len(set(symbols))!=len(symbols) or day(start)>day(end):
        raise ValueError('JUMP_SCOPE')
    if not policy.get('version') or not isinstance(policy.get('thresholds'),dict):
        raise ValueError('JUMP_POLICY')
    scope = Scope('TDX_LOCAL','raw',version)
    snapshot = manifest_at(raw_root,version)
    verified_parts = {}
    result = []
    for symbol in sorted(symbols):
        proof = registry.verified(scope,'SOURCE','IDENTITY:'+symbol) if registry else None
        if not proof:
            result.append(dict(symbol=symbol,status='UNKNOWN',reason='IDENTITY_EVIDENCE_MISSING'))
            continue
        identity = proof['details']
        threshold = policy['thresholds'].get(identity.get('market'),{}).get(identity.get('security_type'))
        if threshold is None or not identity.get('start') or not identity.get('end') or (
                identity['start']>start or identity['end']<end):
            result.append(dict(symbol=symbol,status='UNKNOWN',reason='IDENTITY_OR_THRESHOLD_SCOPE'))
            continue
        threshold = Decimal(str(threshold))
        if not threshold.is_finite() or threshold<=0:
            raise ValueError('JUMP_THRESHOLD')
        rows = read_raw_symbol(raw_root,version,symbol,snapshot=snapshot,verified_parts=verified_parts)
        previous, previous_date, flags, checked = None, None, [], 0
        for row in rows:
            encoded = str(row['trade_date'])
            try:
                date = day(encoded[:4]+'-'+encoded[4:6]+'-'+encoded[6:])
            except ValueError:
                previous = previous_date = None
                continue
            close = row['close_raw']
            if start <= date <= end and previous and close>0 and previous_date<date:
                checked += 1
                change = Decimal(close)/Decimal(previous)-1
                if abs(change)>threshold:
                    flags.append(dict(date=date,source_row=row['source_row'],change=str(change),cause='UNKNOWN'))
            previous, previous_date = close, date
        result.append(dict(symbol=symbol,status='RESEARCH_ONLY',checked=checked,threshold=str(threshold),
                           identity_evidence=proof['evidence_id'],flags=flags))
    body = dict(version=version,scope=dict(start=start,end=end,symbols=sorted(symbols)),
                policy=policy,policy_hash=quality.identity(policy),results=result,
                method='raw_close_ratio_v1',publication='BLOCKED')
    return dict(id=quality.identity(body), **body)


def save_jump_research(path, report):
    body = {k:v for k,v in report.items() if k!='id'}
    if quality.identity(body) != report['id']:
        raise ValueError('JUMP_INTEGRITY')
    with closing(_store(path)) as db:
        _schema(db)
        with db:
            return _save(db,'jump_research',body)


def compare_provider(raw_root, version, symbol, source_scope, source_id, request, access, registry, sources):
    """Read an authorized Provider snapshot and bind its canonical extract to signed evidence."""
    from .registry import DataRequest
    if (not isinstance(request,DataRequest) or request.dataset != source_scope.dataset
            or request.cursor is not None or len(request.instruments)!=1):
        raise ValueError('COMPARISON_PROVIDER_SCOPE')
    semantics, _, _ = _semantics(registry,source_scope,'BAR:',symbol)
    if request.instruments != (semantics['instrument_id'],):
        raise PermissionError('COMPARISON_IDENTITY_MISMATCH')
    declaration = sources.describe(source_scope,source_id)
    if not declaration:
        raise PermissionError('COMPARISON_SOURCE_NOT_AUTHORIZED')
    _source(sources,source_scope,source_id,declaration['content_hash'])
    provider = source_scope.provider
    before = access.registry.source_fingerprint(provider,request,lambda:False)
    rows = []
    for batch in access.batches(provider,request):
        for row in batch.records:
            if row.get('instrument_id') != semantics['instrument_id'] or len(rows)>=100000:
                raise ValueError('COMPARISON_PROVIDER_SCOPE')
            try:
                rows.append(dict(date=row['trade_date'], **{k:str(row[k]) for k in FIELDS}))
            except KeyError:
                raise ValueError('COMPARISON_PROVIDER_SCOPE') from None
    access.registry.confirm_complete(provider,request,len(rows),lambda:False)
    after = access.registry.source_fingerprint(provider,request,lambda:False)
    if before != after:
        raise ValueError('COMPARISON_PROVIDER_CHANGED')
    payload = quality.canonical(dict(symbol=symbol,source_id=source_id,price_basis='RAW',
                                     rows=sorted(rows,key=lambda r:r['date']))).encode()
    report = compare_reference(raw_root,version,symbol,payload,source_scope,source_id,registry,sources)
    body = {k:v for k,v in report.items() if k!='id'}
    body.update(provider_snapshot_fingerprint=before, provider=provider, dataset=request.dataset)
    return dict(id=quality.identity(body), **body)


def compare_versions(raw_root, before, after, symbol, start, end):
    """Compare two local Raw versions by date. This is revision evidence only."""
    from .model import day
    from .tdx_real import read_raw_symbol
    if day(start)>day(end):
        raise ValueError('COMPARISON_DATE_SCOPE')
    def indexed(version):
        result = {}
        for row in read_raw_symbol(raw_root,version,symbol):
            encoded = str(row['trade_date'])
            if len(encoded)!=8:
                continue
            date = encoded[:4]+'-'+encoded[4:6]+'-'+encoded[6:]
            if start <= date <= end:
                result.setdefault(date,[]).append(row)
        return result
    a,b = indexed(before),indexed(after)
    fields = ('open_raw','high_raw','low_raw','close_raw','volume_raw','amount_raw','tail_raw')
    changes = []
    for date in sorted(a.keys() | b.keys()):
        left,right = a.get(date,[]),b.get(date,[])
        if len(left)>1 or len(right)>1:
            changes.append(dict(date=date,status='AMBIGUOUS'))
        elif not left or not right:
            changes.append(dict(date=date,status='ADDED' if not left else 'REMOVED'))
        else:
            # String representations preserve nonfinite raw values without treating them as valid.
            delta = {k:[str(left[0][k]),str(right[0][k])] for k in fields if str(left[0][k])!=str(right[0][k])}
            if delta:
                changes.append(dict(date=date,status='CHANGED',fields=delta))
    body = dict(before=before,after=after,symbol=symbol,scope=dict(start=start,end=end),
                method='raw_date_comparison_v1',changes=changes,independent_lineage=False,
                cause='UNKNOWN',publication='BLOCKED')
    return dict(id=quality.identity(body), **body)
