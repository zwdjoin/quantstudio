"""Partitioned technical checks and immutable evidence for local DAY Raw versions."""
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
import sqlite3
import stat

import duckdb

from .day_store import fingerprint, manifest_at, verified_path

RULESET = 'tdx-day-quality-v1'
EXECUTOR = 'duckdb-day-v2'
# SQL predicates operate on raw values. They do not establish financial units.
RULES = (
    ('FILE_INTEGRITY', '分区指纹', 'file', 'ERROR', None, '校验不可变分区内容指纹'),
    ('DATE', '日期合法', 'record', 'ERROR', 'NOT valid_date', '非法日期'),
    ('ORDER', '日期顺序', 'record', 'ERROR', 'trade_date <= previous_date', '日期重复或乱序'),
    ('DUPLICATE', '重复日期', 'record', 'ERROR', 'date_count>1', '证券日期重复'),
    ('PRICE_JUMP', '价格跳变提示', 'record', 'WARNING',
     'previous_close>0 AND abs(close_raw::DOUBLE/previous_close-1)>0.5', '超过 50% 的变化需要复核，原因未知'),
    ('OHLC', '价格结构', 'record', 'ERROR',
     'least(open_raw,high_raw,low_raw,close_raw)<=0 OR low_raw>high_raw OR open_raw NOT BETWEEN low_raw AND high_raw OR close_raw NOT BETWEEN low_raw AND high_raw', '价格结构异常'),
    ('AMOUNT', '金额表示', 'record', 'ERROR', 'NOT isfinite(amount_raw) OR amount_raw<0', '金额非有限或为负'),
    ('ACTIVITY', '零量额', 'record', 'WARNING', 'volume_raw=0 OR amount_raw=0', '零量额需要复核'),
    ('CLOSURE_HINT', '计划休市提示', 'calendar_hint', 'WARNING', None, '代码前缀和计划日历仅提供复核线索'),
    ('IDENTITY', '证券身份', 'semantic', 'ERROR', None, '需要独立历史身份依据'),
    ('UNITS', '字段单位', 'semantic', 'ERROR', None, '需要独立字段及单位证据'),
    ('CALENDAR', '交易日历', 'semantic', 'ERROR', None, '需要适用市场日历证据'),
    ('ACTIONS', '公司行为', 'semantic', 'ERROR', None, '需要公司行为覆盖证据'),
    ('PIT', '历史可用时间', 'temporal', 'ERROR', None, '需要历史发布时间及版本证据'),
    ('AUTHORIZATION', '用途授权', 'source', 'ERROR', None, '需要独立用途授权证据'),
)


def rules():
    return [dict(id='DAY_'+key, name=name, version='1', dataset='tdx-raw-day',
                 markets=['XSHG','XSHE','XBSE'], fields={
                     'DATE':['trade_date'], 'ORDER':['symbol','source_row','trade_date'],
                     'DUPLICATE':['symbol','trade_date'], 'PRICE_JUMP':['close_raw'],
                     'OHLC':['open_raw','high_raw','low_raw','close_raw'],
                     'AMOUNT':['amount_raw'], 'ACTIVITY':['volume_raw','amount_raw']
                 }.get(key, [key.lower()]), category=category,
                 severity=severity, logic=sql, parameters={}, threshold=0.5 if key=='PRICE_JUMP' else 0,
                 enabled=True, explanation=description)
            for key, name, category, severity, sql, description in RULES]


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def identity(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def schema(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS day_quality_objects(id TEXT PRIMARY KEY, body TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS day_quality_cache(key TEXT PRIMARY KEY, object_id TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS day_quality_runs(id TEXT PRIMARY KEY, version TEXT NOT NULL,
      body TEXT NOT NULL, created_at TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS day_quality_version ON day_quality_runs(version,created_at);
    CREATE TABLE IF NOT EXISTS day_quality_issue_events(id TEXT PRIMARY KEY, issue_id TEXT NOT NULL,
      body TEXT NOT NULL, created_at TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS day_quality_issue ON day_quality_issue_events(issue_id,created_at);
    """)
    for table in ('day_quality_objects', 'day_quality_cache', 'day_quality_runs', 'day_quality_issue_events'):
        for action in ('UPDATE', 'DELETE'):
            db.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_{action.lower()}
                BEFORE {action} ON {table} BEGIN SELECT RAISE(ABORT,'QUALITY_APPEND_ONLY'); END""")


def _get(db, ident):
    row = db.execute('SELECT body FROM day_quality_objects WHERE id=?', (ident,)).fetchone()
    if not row:
        return None
    body = json.loads(row[0])
    if identity(body) != ident:
        raise ValueError('QUALITY_EVIDENCE_INTEGRITY')
    return body


def _put(db, body):
    ident = identity(body)
    db.execute('INSERT OR IGNORE INTO day_quality_objects VALUES(?,?)', (ident, canonical(body)))
    if _get(db, ident) != body:
        raise ValueError('QUALITY_EVIDENCE_INTEGRITY')
    return ident


def calendar_hints():
    """Legacy planned closures are hints only, with unverified symbol prefixes."""
    from .official_calendar import NOTICES
    result = {}
    for prefix, exchange in (('sh','XSHG'),('sz','XSHE'),('bj','XBSE')):
        days = set()
        for notice in NOTICES:
            if notice.exchange == exchange:
                for row in notice.query(str(notice.year)+'-01-01', str(notice.year)+'-12-31'):
                    if row['state'] in ('PLANNED_HOLIDAY','PLANNED_WEEKEND'):
                        days.add(int(row['date'].replace('-','')))
        result[prefix] = sorted(days)
    return result


def _private_catalog(path):
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
            raise ValueError('QUALITY_CATALOG_UNSAFE')
        os.fchmod(fd, 0o600)
    finally:
        os.close(fd)
    return sqlite3.connect(path, timeout=10)


def _partition(db, path, start, end, check, hints):
    clauses = []
    for bound, op in ((start, '>='), (end, '<=')):
        if bound is not None:
            clauses.append('trade_date '+op+' '+str(bound))
    scope = ' AND '.join(clauses) or 'true'
    predicates = [(key, sql) for key, _, _, _, sql, _ in RULES if sql]
    for prefix, days in hints.items():
        if days:
            predicates.append(('CLOSURE_'+prefix, "substr(symbol,1,2)='"+prefix+
                "' AND trade_date IN ("+','.join(map(str, days))+")"))
    expressions = ','.join('count(*) FILTER (WHERE '+sql+')' for _, sql in predicates)
    query = """WITH ordered AS (
      SELECT *, lag(close_raw) OVER(PARTITION BY symbol ORDER BY source_row) previous_close,
      count(*) OVER(PARTITION BY symbol,trade_date) date_count,
      max(CASE WHEN try_strptime(cast(trade_date AS VARCHAR),'%Y%m%d') IS NOT NULL
               THEN trade_date END) OVER(PARTITION BY symbol ORDER BY source_row
               ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) previous_date,
      try_strptime(cast(trade_date AS VARCHAR),'%Y%m%d') IS NOT NULL valid_date
      FROM read_parquet(?))
      SELECT count(*), min(trade_date), max(trade_date), count(*)-count(DISTINCT (symbol,trade_date)), """+expressions+ ' FROM ordered WHERE '+scope
    check()
    row = db.execute(query, [str(path)]).fetchone()
    check()
    counts = {key: row[i+4] for i, (key, _) in enumerate(predicates)}
    samples = {}
    ordered = """WITH ordered AS (
      SELECT *, lag(close_raw) OVER(PARTITION BY symbol ORDER BY source_row) previous_close,
      count(*) OVER(PARTITION BY symbol,trade_date) date_count,
      max(CASE WHEN try_strptime(cast(trade_date AS VARCHAR),'%Y%m%d') IS NOT NULL
               THEN trade_date END) OVER(PARTITION BY symbol ORDER BY source_row
               ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) previous_date,
      try_strptime(cast(trade_date AS VARCHAR),'%Y%m%d') IS NOT NULL valid_date
      FROM read_parquet(?)) SELECT symbol,source_row,trade_date,open_raw,high_raw,low_raw,close_raw,
      amount_raw,volume_raw FROM ordered WHERE """
    for key, sql in predicates:
        if counts[key]:
            check()
            samples[key] = [list(r[:3])+[str(v) for v in r[3:]] for r in db.execute(
                ordered + '('+scope+') AND ('+sql+') ORDER BY symbol,source_row LIMIT 10',
                [str(path)]).fetchall()]
    return dict(records=row[0], first=row[1], last=row[2], duplicate_excess=row[3], counts=counts, samples=samples)


def run(config, version=None, *, start=None, end=None, check=lambda:None, full=False):
    """Reuse verified partition results. Full mode reruns and compares results."""
    for value in (start, end):
        if value is not None:
            from .day_audit import valid_date
            if type(value) is not int or not valid_date(value):
                raise ValueError('QUALITY_DATE')
    if start is not None and end is not None and start > end:
        raise ValueError('QUALITY_DATE')
    root, manifest = manifest_at(config['raw_root'], version)
    version = manifest['summary']['version']
    if (manifest.get('source_fingerprint') != version or
            fingerprint(['raw-v2', manifest['hashes'], manifest['summary']['rejected']]) != version):
        raise ValueError('QUALITY_MANIFEST_INTEGRITY')
    started = datetime.now(timezone.utc).isoformat()
    hints = calendar_hints()
    rule_hash = identity(dict(rules=rules(), calendar_hints=hints))
    parts = {}
    with closing(_private_catalog(config['queue'])) as catalog:
        schema(catalog)
        with duckdb.connect() as reader:
            reader.execute("SET threads=2")
            reader.execute("SET memory_limit='256MB'")
            for group, part in sorted(manifest['parts'].items()):
                check()
                # Verify bytes even when reusing the cached result.
                path = verified_path(root, part, check)
                inputs = dict(checksum=part['checksum'], partition=part['id'],
                              rules=rule_hash, executor=EXECUTOR, start=start, end=end)
                key = identity(inputs)
                cached = catalog.execute('SELECT object_id FROM day_quality_cache WHERE key=?', (key,)).fetchone()
                ref = _get(catalog, cached[0]) if cached else None
                if cached and (ref is None or ref['inputs'] != inputs):
                    raise ValueError('QUALITY_CACHE_INVALID')
                if ref is None or full:
                    result = _partition(reader, path, start, end, check, hints)
                    body = dict(inputs=inputs, result=result)
                    # Cache index is itself content-addressed through the stored result.
                    if ref is not None and ref != body:
                        raise ValueError('QUALITY_REPLAY_CONFLICT')
                    content_id = _put(catalog, body)
                    catalog.execute('INSERT OR IGNORE INTO day_quality_cache VALUES(?,?)', (key, content_id))
                else:
                    content_id = cached[0]
                catalog.commit()
                parts[group] = content_id
    return _finish(config, version, parts, rule_hash, start, end, started, identity(manifest))


def publication_gate(technical, semantic):
    """Raw evidence cannot grant Standard or research admission."""
    blockers = [key for key, status in semantic.items() if status != 'VERIFIED']
    if technical not in ('PASS', 'WARNING'):
        blockers.insert(0, 'TECHNICAL_'+technical)
    # Independent admission and authorization remain the responsibility of their existing gates.
    return dict(raw_candidate=True, standard='BLOCKED', research='BLOCKED',
                blockers=blockers or ['INDEPENDENT_ADMISSION_REQUIRED'])


def _finish(config, version, parts, rule_hash, start, end, started, manifest_id):
    import sqlite3
    with closing(sqlite3.connect(config['queue'], timeout=10)) as db:
        schema(db)
        counts = Counter()
        records = 0
        duplicate_excess = 0
        issues = []
        for group, ref in parts.items():
            body = _get(db, ref)
            result = body['result']
            records += result['records']
            duplicate_excess += result['duplicate_excess']
            counts.update(result['counts'])
            for rule, count in result['counts'].items():
                if count:
                    issue = dict(version=version, partition=group, partition_evidence=ref,
                                 rule='DAY_'+rule, count=count,
                                 severity='WARNING' if rule in ('ACTIVITY','PRICE_JUMP') or rule.startswith('CLOSURE_') else 'ERROR',
                                 state='NEW', record_reference='partition_evidence', samples=result['samples'].get(rule, []))
                    issues.append(dict(id=identity(issue), **issue))
        failures = sum(n for k,n in counts.items() if k not in ('ACTIVITY','PRICE_JUMP') and not k.startswith('CLOSURE_'))
        warnings = counts['ACTIVITY'] + counts['PRICE_JUMP'] + sum(n for k,n in counts.items() if k.startswith('CLOSURE_'))
        technical = 'UNKNOWN' if not records else 'FAIL' if failures else 'WARNING' if warnings else 'PASS'
        outcomes = {'DAY_CLOSURE_HINT': 'WARNING' if any(n for k,n in counts.items() if k.startswith('CLOSURE_')) else 'NOT_APPLICABLE'}
        for rule in rules():
            key = rule['id'][4:]
            if key == 'FILE_INTEGRITY':
                outcomes[rule['id']] = 'PASS'
                continue
            if key == 'CLOSURE_HINT':
                continue
            if key in counts:
                outcomes[rule['id']] = ('UNKNOWN' if not records else
                    'WARNING' if counts[key] and rule['severity']=='WARNING' else
                    'FAIL' if counts[key] else 'PASS')
            else:
                outcomes[rule['id']] = 'BLOCKED'
        semantic = {k:'UNKNOWN' for k in ('IDENTITY','UNITS','CALENDAR','ACTIONS','PIT','AUTHORIZATION')}
        gate = publication_gate(technical, semantic)
        report = dict(version=version, dataset='tdx-raw-day', provider='tdx-local',
                      ruleset=RULESET, rules_hash=rule_hash, executor=EXECUTOR, manifest_id=manifest_id,
                      scope=dict(start=start, end=end), partitions=parts, records=records, duplicate_excess=duplicate_excess,
                      counts=dict(counts), outcomes=outcomes, issues=issues, technical=technical,
                      file_integrity='PASS',
                      semantic=semantic, gate=gate,
                      standard_gate=gate['standard'], research_gate=gate['research'],
                      reason='Independent evidence and authorization required')
        evidence_id = _put(db, report)
        finished = datetime.now(timezone.utc).isoformat()
        run_id = identity(dict(evidence=evidence_id, started=started, finished=finished))
        db.execute('INSERT OR IGNORE INTO day_quality_runs VALUES(?,?,?,?)',
                   (run_id, version, canonical(dict(evidence_id=evidence_id, started=started,
                                                    finished=finished)), finished))
        db.commit()
        return dict(run_id=run_id, evidence_id=evidence_id, started=started, finished=finished, **report)


def get_report(path, run_id):
    import sqlite3
    import re
    if not isinstance(run_id, str) or not re.fullmatch('[a-f0-9]{64}', run_id):
        raise ValueError('QUALITY_RUN_ID')
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)) as db:
        row = db.execute('SELECT body FROM day_quality_runs WHERE id=?', (run_id,)).fetchone()
        if not row:
            raise KeyError('QUALITY_RUN_NOT_FOUND')
        meta = json.loads(row[0])
        if identity(dict(evidence=meta['evidence_id'], started=meta['started'], finished=meta['finished'])) != run_id:
            raise ValueError('QUALITY_EVIDENCE_INTEGRITY')
        report = _get(db, meta['evidence_id'])
        if report is None:
            raise ValueError('QUALITY_EVIDENCE_INTEGRITY')
        current = identity(dict(rules=rules(), calendar_hints=calendar_hints()))
        return dict(run_id=run_id, stale=(report['rules_hash'] != current or report['executor'] != EXECUTOR),
                    **meta, **report)


def list_runs(path, version, limit=50):
    import sqlite3
    if not 1 <= limit <= 100:
        raise ValueError('QUALITY_LIMIT')
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='day_quality_runs'").fetchone():
            return []
        return [dict(id=r[0], created_at=r[1]) for r in db.execute(
            'SELECT id,created_at FROM day_quality_runs WHERE version=? ORDER BY created_at DESC LIMIT ?',
            (version, limit))]


def issue_event(path, run_id, issue_id, *, state, actor, reason, expires_at=None, recheck_run_id=None, raw_root=None):
    """Append an operator decision. Decisions never alter checks or publication gates."""
    import sqlite3
    report = get_report(path, run_id)
    if not any(i['id'] == issue_id for i in report['issues']):
        raise ValueError('QUALITY_ISSUE_NOT_FOUND')
    if state not in ('REVIEW', 'CONFIRMED', 'FIXED', 'WAIVED', 'CLOSED'):
        raise ValueError('QUALITY_ISSUE_STATE')
    if not isinstance(actor, str) or not actor.strip() or not isinstance(reason, str) or not reason.strip():
        raise ValueError('QUALITY_ISSUE_REASON')
    if state in ('FIXED', 'CLOSED'):
        if not recheck_run_id or recheck_run_id == run_id:
            raise ValueError('QUALITY_RECHECK_REQUIRED')
        recheck = get_report(path, recheck_run_id)
        issue = next(i for i in report['issues'] if i['id'] == issue_id)
        if (recheck['scope'] != report['scope'] or issue['partition'] not in recheck['partitions']):
            raise ValueError('QUALITY_RECHECK_REQUIRED')
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)) as db:
            result = _get(db, recheck['partitions'][issue['partition']])['result']
        rule = issue['rule'][4:]
        remaining = (sum(n for k,n in result['counts'].items() if k.startswith('CLOSURE_'))
                     if rule.startswith('CLOSURE_') else result['counts'].get(rule))
        if remaining != 0:
            raise ValueError('QUALITY_RECHECK_REQUIRED')
        if recheck['version'] == report['version']:
            if (recheck['rules_hash'], recheck['executor']) == (report['rules_hash'], report['executor']):
                raise ValueError('QUALITY_RECHECK_REQUIRED')
        else:
            if raw_root is None or rule.startswith('CLOSURE_'):
                raise ValueError('QUALITY_RECHECK_REQUIRED')
            _verify_repair(raw_root, report, recheck, issue, rule)
    if state == 'WAIVED':
        try:
            expiry = datetime.fromisoformat(expires_at)
            if expiry.tzinfo is None or expiry <= datetime.now(timezone.utc):
                raise ValueError()
        except (TypeError, ValueError):
            raise ValueError('QUALITY_WAIVER_EXPIRY') from None
    now = datetime.now(timezone.utc).isoformat()
    event = dict(run_id=run_id, issue_id=issue_id, state=state, actor=actor, reason=reason,
                 expires_at=expires_at, recheck_run_id=recheck_run_id, at=now)
    ident = identity(event)
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        db.execute('INSERT OR IGNORE INTO day_quality_issue_events VALUES(?,?,?,?)',
                   (ident, issue_id, canonical(event), now))
    return dict(id=ident, **event)


def _verify_repair(raw_root, original, recheck, issue, rule):
    """Require every affected source row to remain present and pass in the new version."""
    predicates = {key: sql for key, _, _, _, sql, _ in RULES if sql}
    if (rule not in predicates or original['rules_hash'] != recheck['rules_hash']
            or original['executor'] != recheck['executor']):
        raise ValueError('QUALITY_RECHECK_REQUIRED')
    root, old = manifest_at(raw_root, original['version'])
    _, new = manifest_at(raw_root, recheck['version'])
    group = issue['partition']
    if group not in old['parts'] or group not in new['parts']:
        raise ValueError('QUALITY_RECHECK_REQUIRED')
    old_path = verified_path(root, old['parts'][group])
    new_path = verified_path(root, new['parts'][group])
    scope = 'true'
    for bound, op in ((original['scope']['start'], '>='), (original['scope']['end'], '<=')):
        if bound is not None:
            scope += ' AND trade_date '+op+' '+str(bound)
    def ordered(table):
        return """SELECT *,
          lag(close_raw) OVER(PARTITION BY symbol ORDER BY source_row) previous_close,
          count(*) OVER(PARTITION BY symbol,trade_date) date_count,
          max(CASE WHEN try_strptime(cast(trade_date AS VARCHAR),'%Y%m%d') IS NOT NULL
            THEN trade_date END) OVER(PARTITION BY symbol ORDER BY source_row
            ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) previous_date,
          try_strptime(cast(trade_date AS VARCHAR),'%Y%m%d') IS NOT NULL valid_date
          FROM read_parquet("""+table+")"
    sql = ("WITH a AS ("+ordered('?')+"), b AS ("+ordered('?')+"), "
           "bad AS (SELECT symbol,source_row FROM a WHERE ("+scope+") AND ("+predicates[rule]+")), "
           "good AS (SELECT symbol,source_row FROM b WHERE ("+scope+") AND NOT ("+predicates[rule]+")) "
           "SELECT count(*) FROM bad LEFT JOIN good USING(symbol,source_row) WHERE good.symbol IS NULL")
    with duckdb.connect() as db:
        db.execute("SET threads=2")
        db.execute("SET memory_limit='256MB'")
        missing = db.execute(sql, [str(old_path), str(new_path)]).fetchone()[0]
    if missing:
        raise ValueError('QUALITY_RECHECK_REQUIRED')


def list_issues(path, run_id, *, offset=0, limit=100, rule=None):
    import sqlite3
    if offset < 0 or not 1 <= limit <= 500:
        raise ValueError('QUALITY_PAGE')
    report = get_report(path, run_id)
    items = [i for i in report['issues'] if rule is None or i['rule'] == rule]
    return dict(total=len(items), issues=items[offset:offset+limit])


def issue_history(path, run_id, issue_id):
    import sqlite3
    report = get_report(path, run_id)
    if not any(i['id'] == issue_id for i in report['issues']):
        raise KeyError('QUALITY_ISSUE_NOT_FOUND')
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)) as db:
        rows = db.execute('SELECT id,body FROM day_quality_issue_events WHERE issue_id=? ORDER BY created_at,id',
                          (issue_id,)).fetchall()
    result = []
    for ident, body in rows:
        event = json.loads(body)
        if identity(event) != ident:
            raise ValueError('QUALITY_EVIDENCE_INTEGRITY')
        result.append(dict(id=ident, **event))
    return result
