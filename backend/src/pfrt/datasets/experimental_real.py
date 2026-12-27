"""Local-only experimental daily candidates. Never publishes to Center Standard or PIT."""
from contextlib import contextmanager, nullcontext
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
import hashlib
import duckdb
import json
import math
import os
import re
import sqlite3
import struct

from .day_store import manifest_at
from .tdx_real import read_raw_symbol, compare_terminal, compare_terminal_batch, FORMAT

SCOPE = 'LOCAL_REAL_NON_PIT'
SYMBOL = re.compile(r'(sh|sz|bj)[0-9]{6}')
VERSION = re.compile(r'[a-f0-9]{64}')
FIELDS = ('open', 'high', 'low', 'close')


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def day(value):
    if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
        raise ValueError('DATE_INVALID')
    return value


def compare_reference_samples(rows, reference, symbol):
    # Keep the existing batch contract intact. Single samples carry less evidence.
    refs=reference.get('references',[])
    if isinstance(refs,list) and 1<=len(refs)<3:
        if set(reference)!={'source','price_view','display_units','references'} or reference['source']!='THS' or reference['price_view']!='raw':
            raise ValueError('TDX_REFERENCE_BATCH_SCOPE')
        units=reference['display_units']
        if not isinstance(units,dict) or set(units)!={'price','volume','turnover'} or not all(isinstance(v,str) and v.strip() for v in units.values()):
            raise ValueError('TDX_REFERENCE_DISPLAY_UNITS')
        if len({r['trade_date'] for r in refs})!=len(refs): raise ValueError('TDX_REFERENCE_BATCH_DATES')
        comparisons=[{'trade_date':r['trade_date'],**compare_terminal(rows,r,symbol=symbol)} for r in refs]
        return {'comparisons':comparisons,'matches':all(c['matches'] for c in comparisons)}
    return compare_terminal_batch(rows,reference,symbol=symbol)


def candidates(rows, symbol, start=None, end=None):
    """The fixed conversion is a hypothesis, with UNKNOWN semantics retained."""
    accepted, rejected = {}, []
    seen = set()
    previous = None
    for raw in rows:
        value = str(raw['trade_date'])
        try:
            d = date(int(value[:4]), int(value[4:6]), int(value[6:8])).isoformat()
            if len(value) != 8: raise ValueError()
        except (ValueError, TypeError):
            rejected.append({'source_row': raw['source_row'], 'reason': 'INVALID_DATE'})
            continue
        if (start and d < start) or (end and d > end): continue
        reason = 'DATE_ORDER' if previous and d < previous else None
        previous = max(previous or d, d)
        if d in seen:
            reason = 'DUPLICATE_DATE'
            if d in accepted:
                rejected.append({'source_row': accepted.pop(d)['raw']['source_row'], 'reason': reason})
        seen.add(d)
        prices = [raw[k + '_raw'] for k in FIELDS]
        amount = raw['amount_raw']
        if not reason and (not all(type(x) is int and x > 0 for x in prices)
                or not raw['low_raw'] <= min(raw['open_raw'], raw['close_raw']) <= max(raw['open_raw'], raw['close_raw']) <= raw['high_raw']):
            reason = 'OHLC'
        if not reason and (not isinstance(amount, (int, float)) or not math.isfinite(amount) or amount < 0
                or type(raw['volume_raw']) is not int or raw['volume_raw'] < 0
                or raw.get('quality') not in ('VALID', 'UNCHECKED_UNITS')):
            reason = 'RAW_QUALITY'
        if reason:
            rejected.append({'source_row': raw['source_row'], 'reason': reason})
            continue
        accepted[d] = {'symbol': symbol[2:], 'exchange': symbol[:2].upper(), 'trade_date': d,
                       **{k: str(Decimal(raw[k + '_raw']) / 100) for k in FIELDS},
                       'volume': str(raw['volume_raw']), 'turnover': str(Decimal.from_float(float(amount))),
                       'raw': raw}
    return accepted, rejected


class ExperimentalStore:
    """Separate transactional catalog. A committed version is immutable."""
    def __init__(self, root, *, create=False):
        self.root = Path(root).absolute()
        if self.root.is_symlink(): raise ValueError('EXPERIMENTAL_ROOT')
        self.path = self.root / 'experimental.sqlite'
        if self.path.is_symlink(): raise ValueError('EXPERIMENTAL_ROOT')
        if create:
            self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
            with self.db(write=True) as db:
                db.executescript("""
                    CREATE TABLE IF NOT EXISTS versions(id TEXT PRIMARY KEY, manifest TEXT NOT NULL);
                    CREATE TABLE IF NOT EXISTS bars(version TEXT NOT NULL REFERENCES versions(id),
                        symbol TEXT NOT NULL, day TEXT NOT NULL, payload TEXT NOT NULL,
                        PRIMARY KEY(version,symbol,day));
                    CREATE TABLE IF NOT EXISTS active(id INTEGER PRIMARY KEY CHECK(id=1), version TEXT REFERENCES versions(id));
                """)
            os.chmod(self.path, 0o600)

    @contextmanager
    def db(self, write=False):
        if not write and not self.path.is_file(): raise ValueError('EXPERIMENTAL_UNAVAILABLE')
        uri = self.path.as_uri() + ('?mode=rwc' if write else '?mode=ro')
        db = sqlite3.connect(uri, uri=True, timeout=15)
        db.execute('PRAGMA foreign_keys=ON')
        try:
            with db: yield db
        finally: db.close()

    def versions(self):
        with self.db() as db:
            return [json.loads(r[0]) for r in db.execute('SELECT manifest FROM versions ORDER BY rowid DESC')]

    def active(self):
        with self.db() as db:
            r = db.execute('SELECT version FROM active WHERE id=1').fetchone()
            return r[0] if r else None

    def manifest(self, version):
        if not isinstance(version, str) or not VERSION.fullmatch(version): raise ValueError('VERSION_INVALID')
        with self.db() as db:
            r = db.execute('SELECT manifest FROM versions WHERE id=?', (version,)).fetchone()
            if not r: raise ValueError('UNKNOWN_VERSION')
            return json.loads(r[0])

    def select(self, version, expected):
        self.manifest(version)
        with self.db(True) as db:
            db.execute('BEGIN IMMEDIATE')
            r = db.execute('SELECT version FROM active WHERE id=1').fetchone()
            if (r[0] if r else None) != expected: raise ValueError('VERSION_CONFLICT')
            db.execute('INSERT OR REPLACE INTO active VALUES(1,?)', (version,))

    def import_raw(self, raw_root, raw_version, identities, *, start=None, end=None,
                   parent=None, expected=None, context=None, evidence=None, sources=None):
        """identities maps explicitly authorized TDX symbols to local identity evidence."""
        if sources is None:
            sources = {s:(raw_root,raw_version) for s in identities}
            isolate = False
        else:
            isolate = True
        if set(sources) != set(identities): raise ValueError('SOURCE_SCOPE')
        target = self.root.resolve()
        for raw_path, rv in sources.values():
            if not isinstance(rv,str) or not VERSION.fullmatch(rv): raise ValueError('RAW_VERSION_INVALID')
            raw_path = Path(raw_path).resolve()
            if raw_path.is_relative_to(target) or target.is_relative_to(raw_path): raise ValueError('ROOTS_OVERLAP')
        if start: day(start)
        if end: day(end)
        if start and end and start > end: raise ValueError('DATE_RANGE')
        if not isinstance(identities, dict) or not identities or len(identities) > 1000:
            raise ValueError('IDENTITY_REQUIRED')
        for symbol, identity in identities.items():
            if not SYMBOL.fullmatch(symbol) or not isinstance(identity, dict) or set(identity) != {'name','type','evidence'}:
                raise ValueError('IDENTITY_REQUIRED')
            if identity['type'] != 'A_SHARE' or not all(isinstance(v,str) and 0 < len(v) <= 200 for v in identity.values()):
                raise ValueError('IDENTITY_REQUIRED')
        previous = self.manifest(parent) if parent else None
        if previous and (start or end): raise ValueError('INCREMENTAL_REQUIRES_FULL_SYMBOL')
        batch, reports, failures = {}, {}, {}
        evidence = evidence or {}
        if not isinstance(evidence,dict) or set(evidence) - set(identities): raise ValueError('EVIDENCE_SCOPE')
        for i, symbol in enumerate(sorted(identities)):
            if context:
                context.cancellation_token.raise_if_cancelled()
                context.check_lease()
            try:
                raw_root, raw_version = sources[symbol]
                _, raw_manifest = manifest_at(raw_root, raw_version)
                rows = read_raw_symbol(raw_root, raw_version, symbol)
                bars, rejected = candidates(rows, symbol, start, end)
                for bar in bars.values(): bar['raw_version'] = raw_version
                batch[symbol] = bars
                runs = []
                active_run = None
                for raw in rows:
                    value = str(raw['trade_date'])
                    try:
                        d = date(int(value[:4]),int(value[4:6]),int(value[6:])).isoformat()
                        if len(value) != 8: raise ValueError()
                    except ValueError:
                        active_run = None
                        continue
                    if (start and d < start) or (end and d > end):
                        active_run = None
                        continue
                    zero_volume, zero_amount = raw['volume_raw']==0, raw['amount_raw']==0
                    if zero_volume or zero_amount:
                        if active_run is None:
                            active_run = {'start':d,'end':d,'count':0,'zero_volume':0,'zero_turnover':0,'isolated':0}
                            runs.append(active_run)
                        active_run['end']=d
                        active_run['count']+=1
                        active_run['zero_volume']+=int(zero_volume)
                        active_run['zero_turnover']+=int(zero_amount)
                        active_run['isolated']+=int(d not in bars)
                    else:
                        active_run = None
                reports[symbol] = {'source_file':symbol+'.day','zero_volume_runs':runs,'input':len(rows), 'accepted':len(bars), 'rejected':rejected,
                                   'zero_volume':sum(r['zero_volume'] for r in runs),
                                   'raw_fingerprint':raw_manifest['hashes'][symbol], 'raw_version':raw_version,
                                   'first_date':min(bars) if bars else None,'last_date':max(bars) if bars else None,
                                   'duplicates':sum(r['reason']=='DUPLICATE_DATE' for r in rejected),
                                   'missing_dates':'UNKNOWN'}
                if symbol in evidence:
                    ref = evidence[symbol]
                    scales = ('price_divisor','volume_multiplier','amount_multiplier')
                    refs = ref.get('references', [])
                    if any(tuple(r.get(k) for k in scales) != ('100','1','1') for r in refs):
                        raise ValueError('EVIDENCE_SCALE')
                    inspected = []
                    for raw in rows:
                        value = str(raw['trade_date'])
                        if len(value) != 8: continue
                        try: d = date(int(value[:4]),int(value[4:6]),int(value[6:])).isoformat()
                        except ValueError: continue
                        if d not in bars: continue
                        bits = struct.unpack('<I',struct.pack('<f',raw['amount_raw']))[0]
                        inspected.append(dict(raw,trade_date=d,amount_bits=bits,flags=[]))
                    result = compare_reference_samples(inspected,ref,symbol)
                    reports[symbol]['terminal_evidence'] = {
                        'source':'THS','status':'PARTIAL_CROSS_CHECK','display_units':ref['display_units'],
                        'references':refs,'comparisons':result['comparisons'],'matches':result['matches'],
                        'report_digest':hashlib.sha256(encode(ref).encode()).hexdigest()}
            except (ValueError, OSError, KeyError, TypeError, duckdb.Error) as exc:
                if not isolate: raise
                code = str(exc)
                failures[symbol] = code if re.fullmatch(r'[A-Z][A-Z0-9_]{0,63}',code) else 'SOURCE_READ_FAILED'
                batch.pop(symbol,None)
                reports.pop(symbol,None)
            if context: context.progress_reporter({'completed':i+1,'total':len(identities)})
        if not batch: raise ValueError('NO_VALID_SYMBOLS')
        final_reports = {**(previous['reports'] if previous else {}), **reports}
        versions = sorted({r['raw_version'] for r in final_reports.values() if r.get('raw_version')})
        raw_version = versions[0] if len(versions)==1 else None
        spec = {'schema':1, 'scope':SCOPE, 'pit_status':'UNKNOWN', 'source':'TDX_LOCAL',
                'format':FORMAT, 'raw_version':raw_version, 'raw_versions':versions, 'import_failures':failures, 'parent':parent,
                'identities':{**(previous['identities'] if previous else {}), **{s:identities[s] for s in batch}}, 'start':start, 'end':end, 'reports':final_reports,
                'semantics':{'price':'UNKNOWN', 'volume':'UNKNOWN', 'turnover':'UNKNOWN',
                             'availability':'UNKNOWN', 'license':'UNKNOWN'},
                'hypotheses':{'price_divisor':'100','volume_multiplier':'1','amount_multiplier':'1'},
                'quality_status':'EXPERIMENTAL'}
        version = hashlib.sha256(encode(spec).encode()).hexdigest()
        guard = context.before_commit() if context else nullcontext()
        with guard, self.db(True) as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM versions WHERE id=?',(version,)).fetchone():
                return {'version':version,'skipped':True}
            r = db.execute('SELECT version FROM active WHERE id=1').fetchone()
            if (r[0] if r else None) != expected: raise ValueError('VERSION_CONFLICT')
            db.execute('INSERT INTO versions VALUES(?,?)',(version,encode(dict(spec,version=version,imported_at=datetime.now(timezone.utc).isoformat()))))
            if parent:
                db.execute('INSERT INTO bars SELECT ?,symbol,day,payload FROM bars WHERE version=?',(version,parent))
            for symbol, bars in batch.items():
                # Re-imported symbols replace their snapshot, including quarantined dates.
                db.execute('DELETE FROM bars WHERE version=? AND symbol=?',(version,symbol))
                db.executemany('INSERT INTO bars VALUES(?,?,?,?)',
                    ((version,symbol,d,encode(b)) for d,b in bars.items()))
            db.execute('INSERT OR REPLACE INTO active VALUES(1,?)',(version,))
        return {'version':version,'skipped':False}

    def observe(self, version, symbol, start, end, fingerprint=False):
        """Read-only coverage diagnostic, not evidence of complete trading history."""
        self.manifest(version)
        if not SYMBOL.fullmatch(symbol) or day(start)>day(end):raise ValueError('QUERY_INVALID')
        with self.db() as db:
            count,first,last=db.execute(
                'SELECT count(*),min(day),max(day) FROM bars WHERE version=? AND symbol=? AND day BETWEEN ? AND ?',
                (version,symbol,start,end)).fetchone()
            result=dict(records_in_range=count,first=first,last=last,completeness='NOT VERIFIED')
            if fingerprint:
                from .trust_registry import canonical
                h=hashlib.sha256(canonical(['experimental-bars-v1',version,symbol,start,end])+b'\n')
                for (payload,) in db.execute(
                    'SELECT payload FROM bars WHERE version=? AND symbol=? AND day BETWEEN ? AND ? ORDER BY day',
                    (version,symbol,start,end)):
                    h.update(canonical(json.loads(payload))+b'\n')
                result['sha256']=h.hexdigest()
        return result

    def query(self, version, symbol, start='0001-01-01', end='9999-12-31'):
        m = self.manifest(version)
        if not SYMBOL.fullmatch(symbol) or day(start) > day(end): raise ValueError('QUERY_INVALID')
        with self.db() as db:
            rows = [json.loads(r[0]) for r in db.execute(
                'SELECT payload FROM bars WHERE version=? AND symbol=? AND day BETWEEN ? AND ? ORDER BY day',
                (version,symbol,start,end))]
        return [dict(r, source=m['source'], dataset_version=version,
                     quality_status='EXPERIMENTAL', data_scope=SCOPE, pit_status='UNKNOWN') for r in rows]

    def search(self, version, text=''):
        self.manifest(version)
        with self.db() as db:
            symbols = [r[0] for r in db.execute('SELECT DISTINCT symbol FROM bars WHERE version=? ORDER BY symbol',(version,))]
        identities = self.manifest(version)['identities']
        return [{'symbol':s,'name':identities.get(s,{}).get('name',s)} for s in symbols
                if text.lower() in (s+' '+identities.get(s,{}).get('name','')).lower()]

    def backup(self, destination):
        """Create a new independent SQLite backup; never overwrite."""
        destination = Path(destination)
        fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        with self.db() as src, sqlite3.connect(destination) as dest:
            src.backup(dest)
            if dest.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise ValueError('BACKUP_INTEGRITY')

    @classmethod
    def restore(cls, backup, destination):
        """Restore into a new directory only."""
        backup, destination = Path(backup).absolute(), Path(destination).absolute()
        if backup.is_symlink(): raise ValueError('BACKUP_SYMLINK')
        destination.mkdir(mode=0o700, parents=False, exist_ok=False)
        with sqlite3.connect(backup.as_uri()+'?mode=ro', uri=True) as src:
            if src.execute('PRAGMA integrity_check').fetchone()[0] != 'ok': raise ValueError('BACKUP_INTEGRITY')
            path = destination/'experimental.sqlite'
            with sqlite3.connect(path) as dest: src.backup(dest)
            os.chmod(path,0o600)
        store = cls(destination)
        store.versions()
        return store


class ExperimentalImportHandler:
    def __init__(self, store, raw_root, identities, evidence=None, sources=None):
        self.store, self.raw_root, self.identities = store, raw_root, identities
        self.evidence = evidence or {}
        self.sources = sources
        source_config = {s:[str(Path(p).resolve()),v] for s,(p,v) in sources.items()} if sources else None
        self.config_id = hashlib.sha256(encode([str(Path(raw_root).resolve()) if raw_root else None,
            identities, self.evidence, source_config]).encode()).hexdigest()

    def execute(self, request, context):
        from pfrt.market.execution import ExecutionResult, TaskCancelled, LeaseLost
        if not isinstance(request,dict) or set(request) - {'raw_version','symbols','start','end','parent','expected','config_id'}:
            return ExecutionResult('failed',code='IMPORT_REQUEST_INVALID',retryable=False)
        try:
            if request.get('config_id') != self.config_id: raise ValueError('CONFIG_MISMATCH')
            symbols = request['symbols']
            if not isinstance(symbols,list) or len(set(symbols)) != len(symbols): raise ValueError()
            identities = {s:self.identities[s] for s in symbols}
            result = self.store.import_raw(self.raw_root, request['raw_version'], identities,
                **{k:request.get(k) for k in ('start','end','parent','expected')}, context=context,
                evidence={s:self.evidence[s] for s in symbols if s in self.evidence},
                sources={s:self.sources[s] for s in symbols} if self.sources else None)
            return ExecutionResult('succeeded',value=result)
        except TaskCancelled: return ExecutionResult('cancelled',code='TASK_CANCELLED')
        except LeaseLost: raise
        except (ValueError,KeyError,TypeError): return ExecutionResult('failed',code='EXPERIMENTAL_IMPORT_INVALID',retryable=False)
