"""Private, read-only TDX inventory and resumable Raw-only batch orchestration.

The private ledger contains source names and hashes. Never export it. Each batch
has its own immutable DayStore and durable queue; the ledger links their versions.
"""
from collections import Counter
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import hashlib
import fcntl
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import tempfile
import uuid

from .catalog import external_root
from .day_anomaly import _classify, _open_relative, _valid_date
from .day_store import manifest_at, verified_path
from .tdx import DAY

LAYOUT = re.compile(r'(?:(sh|sz|bj)/lday/)?(sh|sz|bj)([0-9]{6})\.day')
PARSER = 'tdx-candidate-little-endian-v1'


def now():
    return datetime.now(timezone.utc).isoformat()


def identity(s):
    return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)


@contextmanager
def opened(root, relative):
    relative=Path(relative)
    if relative.is_absolute() or not relative.parts or '..' in relative.parts:
        raise ValueError('UNSAFE_RELATIVE_PATH')
    rootfd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        with os.fdopen(_open_relative(rootfd, relative), 'rb') as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError('NOT_REGULAR')
            yield stream
    finally:
        os.close(rootfd)


def scan_file(root, relative, parse=True):
    """Bound reads to the initial size and discard observations on change."""
    with opened(root, relative) as stream:
        before = os.fstat(stream.fileno())
        remaining = before.st_size
        h = hashlib.sha256()
        labels, tails = Counter(), Counter()
        # Fixed-size histogram, not a collection of raw values.
        bins = [0] * 256
        dates = bytearray((10000*372+7)//8)
        detail=Counter(); years=Counter(); frequent=Counter()
        previous_tail=None; active_start=longest_start=longest_end=None
        seen = anomalous = zero = runs = longest = active = previous = 0
        first = last = None
        aligned = parse and remaining > 0 and remaining % DAY.size == 0
        while remaining:
            block = stream.read(min(remaining, DAY.size * 4096))
            if not block:
                raise ValueError('SOURCE_CHANGED')
            remaining -= len(block)
            h.update(block)
            if aligned:
                if len(block) % DAY.size:
                    raise ValueError('SHORT_READ')
                for row in DAY.iter_unpack(block):
                    tags, previous = _classify(row, previous)
                    # An opaque nonzero tail is an observation, not an
                    # established anomaly or financial error.
                    tags.discard('nonzero_opaque_tail')
                    day=row[0]
                    if _valid_date(day):
                        slot=(day//10000)*372+((day//100)%100-1)*31+day%100-1
                        byte,bit=divmod(slot,8)
                        if dates[byte] & (1<<bit): tags.add('duplicate_date')
                        dates[byte] |= 1<<bit
                    seen += 1
                    if tags:
                        anomalous += 1
                        labels.update(tags)
                    if tags & {'zero_price','negative_price','high_below_low',
                               'open_outside_range','close_outside_range'}:
                        detail['ohlc_records']+=1
                    if tags & {'invalid_date','duplicate_date','non_monotonic_date'}:
                        detail['date_anomaly_records']+=1
                    from .day_audit import valid_date
                    if valid_date(day):
                        first = day if first is None else min(first, day)
                        last = day if last is None else max(last, day)
                    if row[6] == 0:
                        zero += 1
                        detail['zero_volume_nonzero_ohlc' if any(row[1:5]) else 'zero_volume_zero_ohlc']+=1
                        years[str(day//10000) if _valid_date(day) else 'INVALID_DATE']+=1
                        if not active: runs += 1;active_start=day
                        active += 1
                        if active>longest:
                            longest=active;longest_start=active_start;longest_end=day
                    else:
                        active = 0
                    if row[5]==0: detail['zero_amount_records']+=1
                    if previous_tail==row[7]:detail['tail_adjacent_repeats']+=1
                    previous_tail=row[7]
                    if row[7] in frequent or len(frequent)<64:frequent[row[7]]+=1
                    else:
                        for key in list(frequent):
                            frequent[key]-=1
                            if not frequent[key]:del frequent[key]
                    bins[row[7] >> 24] += 1
                    tails['zero' if row[7] == 0 else 'nonzero'] += 1
        if stream.read(1) or identity(before) != identity(os.fstat(stream.fileno())):
            raise ValueError('SOURCE_CHANGED')
    with opened(root, relative) as stream:
        if identity(before) != identity(os.fstat(stream.fileno())):
            raise ValueError('SOURCE_CHANGED')
    return dict(sha256=h.hexdigest(), size=before.st_size, identity=json.dumps(identity(before)),
                records=seen, anomalous=anomalous, first_day=first, last_day=last,
                labels=json.dumps(labels, sort_keys=True), zero_volume=zero,
                zero_runs=runs, longest_zero_run=longest,
                tail=json.dumps(dict(counts=tails, histogram_uint32_high8=bins), sort_keys=True),
                details=json.dumps(dict(counts=detail,zero_volume_by_year=years,
                    longest_zero_run_dates=[longest_start,longest_end],
                    tail_frequency_lower_counts=sorted(frequent.values(),reverse=True),
                    tail_frequency_error_bound=seen/65,
                    tail_algorithm='Misra-Gries capacity 64; unsigned candidate; semantics UNKNOWN'),sort_keys=True),
                status='READY' if aligned else 'EMPTY' if not before.st_size else 'UNALIGNED')


def private_dir(path):
    path=Path(path).expanduser()
    if not path.is_absolute() or '..' in path.parts or any(p.is_symlink() for p in (path,*path.parents)):
        raise ValueError('LINKED_OUTPUT_PATH')
    path = external_root(path)
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.is_symlink() or not path.is_dir() or path.stat().st_uid!=os.getuid() or stat.S_IMODE(path.stat().st_mode) & 0o077:
        raise ValueError('PRIVATE_DIRECTORY_REQUIRED')
    return path


def validate_tree(root):
    def fail(exc): raise exc
    for folder,dirs,files in os.walk(root,followlinks=False,onerror=fail):
        for name in dirs+files:
            st=(Path(folder)/name).lstat()
            if st.st_uid!=os.getuid() or not (stat.S_ISDIR(st.st_mode) or stat.S_ISREG(st.st_mode)):
                raise ValueError('UNSAFE_OUTPUT_ENTRY')


def source_names(source):
    names=set()
    def fail(exc): raise exc
    for folder,dirs,files in os.walk(source,followlinks=False,onerror=fail):
        parent=Path(folder)
        for d in list(dirs):
            if (parent/d).is_symlink():
                names.add((parent/d).relative_to(source).as_posix());dirs.remove(d)
        names.update((parent/n).relative_to(source).as_posix() for n in files if n.lower().endswith('.day'))
    return names


def db_open(run):
    path = run / 'ledger.sqlite'
    if path.is_symlink() or not path.is_file(): raise ValueError('LEDGER_REQUIRED')
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    return db


@contextmanager
def run_lock(run):
    run=Path(run)
    if not run.is_dir(): raise ValueError('RUN_REQUIRED')
    run = private_dir(run)
    fd = os.open(run/'operation.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode): raise ValueError('LOCK_NOT_REGULAR')
        try: fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: raise RuntimeError('RUN_BUSY') from None
        validate_tree(run)
        yield run
    finally:
        os.close(fd)


def inventory(source, output_root):
    source = external_root(source)
    if not source.is_dir(): raise ValueError('SOURCE_REQUIRED')
    out = external_root(output_root)
    if source == out or source in out.parents or out in source.parents:
        raise ValueError('OVERLAPPING_ROOTS')
    out = private_dir(output_root)
    run = Path(tempfile.mkdtemp(prefix='tdx-inventory-', dir=out))
    ledger = run / 'ledger.sqlite'
    fd = os.open(ledger, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    os.close(fd)
    with closing(db_open(run)) as db:
        db.executescript("""
          CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
          CREATE TABLE files(relative TEXT PRIMARY KEY,symbol TEXT,sha256 TEXT,size INTEGER,
            identity TEXT,records INTEGER DEFAULT 0,anomalous INTEGER DEFAULT 0,
            first_day INTEGER,last_day INTEGER,labels TEXT,zero_volume INTEGER DEFAULT 0,
            zero_runs INTEGER DEFAULT 0,longest_zero_run INTEGER DEFAULT 0,tail TEXT,
            status TEXT NOT NULL, batch INTEGER, version TEXT, task_id TEXT,
            records_rejected INTEGER, imported_at TEXT, details TEXT);
          CREATE TABLE batches(id INTEGER PRIMARY KEY,state TEXT NOT NULL,version TEXT,
            task_id TEXT,records INTEGER,error TEXT);
        """)
        db.executemany('INSERT INTO meta VALUES (?,?)',
                       [('source',str(source)),('created_at',now()),('parser',PARSER),('provider','tdx-local'),('run_id',uuid.uuid4().hex),('complete','false')])
        db.commit()
        def walk_error(error):
            db.execute("INSERT OR REPLACE INTO meta VALUES ('discovery_error','true')")
        for folder, dirs, names in os.walk(source, followlinks=False, onerror=walk_error):
            parent = Path(folder)
            for d in list(dirs):
                p = parent / d
                if p.is_symlink():
                    rel = p.relative_to(source).as_posix()
                    db.execute('INSERT INTO files(relative,status) VALUES (?,?)',(rel,'SYMLINK'))
                    dirs.remove(d)
            for name in names:
                if not name.lower().endswith('.day'): continue
                path = parent / name
                rel = path.relative_to(source).as_posix()
                # Some local archives contain literal Windows separators in
                # flat filenames. Normalize only the logical layout, never
                # the path used for opening or the stored source identity.
                match = LAYOUT.fullmatch(rel.replace(chr(92),'/'))
                if path.is_symlink():
                    db.execute('INSERT INTO files(relative,status) VALUES (?,?)',(rel,'SYMLINK')); continue
                if not match or match[1] not in (None, match[2]):
                    try:
                        item=scan_file(source,rel,parse=False)
                        item.update(status='REJECTED_NAME',records=None,anomalous=None,zero_volume=None,
                                    zero_runs=None,longest_zero_run=None,labels=None,tail=None)
                        cols=list(item)
                        db.execute('INSERT INTO files(relative,'+','.join(cols)+') VALUES ('+
                                   ','.join('?' for _ in range(len(cols)+1))+')',[rel]+[item[k] for k in cols])
                    except (OSError,ValueError):
                        db.execute('INSERT INTO files(relative,status) VALUES (?,?)',(rel,'READ_FAILED_OR_CHANGED'))
                    continue
                symbol = match[2] + match[3]
                try:
                    item = scan_file(source, rel)
                except (OSError, ValueError):
                    db.execute('INSERT INTO files(relative,symbol,status) VALUES (?,?,?)',
                               (rel,symbol,'READ_FAILED_OR_CHANGED')); continue
                cols = list(item)
                db.execute('INSERT INTO files(relative,symbol,'+','.join(cols)+') VALUES ('+
                           ','.join('?' for _ in range(len(cols)+2))+')',
                           [rel,symbol]+[item[k] for k in cols])
                if item['status']=='READY':
                    db.execute('UPDATE files SET records_rejected=0 WHERE relative=?',(rel,))
            db.commit()
        db.execute("""UPDATE files SET status='DUPLICATE_ALIAS' WHERE symbol IN
                      (SELECT symbol FROM files WHERE symbol IS NOT NULL GROUP BY symbol HAVING count(*)>1)""")
        discovery_failed = db.execute("SELECT 1 FROM meta WHERE key='discovery_error'").fetchone()
        db.execute("INSERT OR REPLACE INTO meta VALUES ('complete',?)",('false' if discovery_failed else 'true',))
        db.execute("INSERT OR REPLACE INTO meta VALUES ('finished_at',?)",(now(),))
        db.commit()
    return run


def _plan(run, batch_size=1024):
    if type(batch_size) is not int or not 1 <= batch_size <= 2048:
        raise ValueError('BATCH_SIZE')
    with closing(db_open(run)) as db:
        if dict(db.execute('SELECT key,value FROM meta')).get('complete') != 'true':
            raise ValueError('INCOMPLETE_INVENTORY')
        if db.execute('SELECT count(*) FROM batches').fetchone()[0]: return
        rows = db.execute("SELECT relative FROM files WHERE status='READY' ORDER BY relative").fetchall()
        # First batch is deliberately small for the local acceptance gate.
        chunks = [rows[:min(4,len(rows))]] if rows else []
        chunks += [rows[i:i+batch_size] for i in range(4,len(rows),batch_size)]
        for i, chunk in enumerate(chunks):
            db.execute("INSERT INTO batches(id,state) VALUES (?,'PLANNED')",(i,))
            db.executemany('UPDATE files SET batch=? WHERE relative=?',[(i,r[0]) for r in chunk])
        db.commit()


def copy_checked(source, relative, target, expected, size, expected_identity):
    h = hashlib.sha256()
    with opened(source, relative) as src:
        before = os.fstat(src.fileno())
        if list(identity(before)) != json.loads(expected_identity): raise ValueError('SOURCE_CHANGED')
        with target.open('xb') as dst:
            os.fchmod(dst.fileno(),0o600)
            remaining = size
            while remaining:
                block = src.read(min(1024*1024,remaining))
                if not block: raise ValueError('SOURCE_CHANGED')
                dst.write(block); h.update(block); remaining -= len(block)
            if src.read(1) or identity(before) != identity(os.fstat(src.fileno())):
                raise ValueError('SOURCE_CHANGED')
            dst.flush(); os.fsync(dst.fileno())
    if h.hexdigest() != expected: raise ValueError('SOURCE_HASH')
    with opened(source, relative) as src:
        if identity(os.fstat(src.fileno())) != identity(before): raise ValueError('SOURCE_CHANGED')


def check_source(source, row):
    h=hashlib.sha256()
    with opened(source,row['relative']) as src:
        before=os.fstat(src.fileno())
        if list(identity(before))!=json.loads(row['identity']): raise ValueError('SOURCE_CHANGED')
        remaining=row['size']
        while remaining:
            block=src.read(min(1024*1024,remaining))
            if not block: raise ValueError('SOURCE_CHANGED')
            h.update(block);remaining-=len(block)
        if src.read(1) or identity(before)!=identity(os.fstat(src.fileno())):
            raise ValueError('SOURCE_CHANGED')
    with opened(source,row['relative']) as src:
        if identity(before)!=identity(os.fstat(src.fileno())): raise ValueError('SOURCE_CHANGED')
    if h.hexdigest()!=row['sha256']: raise ValueError('SOURCE_HASH')


def check_staged(inputs, rows):
    expected={r['symbol']+'.day':r for r in rows}
    if {p.name for p in inputs.iterdir()}!=set(expected):
        raise ValueError('STAGED_SCOPE')
    for name,row in expected.items():
        h=hashlib.sha256()
        with opened(inputs,name) as stream:
            before=os.fstat(stream.fileno())
            if before.st_size!=row['size']: raise ValueError('STAGED_HASH')
            remaining=row['size']
            while remaining:
                block=stream.read(min(1024*1024,remaining))
                if not block: raise ValueError('STAGED_HASH')
                h.update(block);remaining-=len(block)
            if stream.read(1) or identity(before)!=identity(os.fstat(stream.fileno())):
                raise ValueError('STAGED_HASH')
        if h.hexdigest()!=row['sha256']: raise ValueError('STAGED_HASH')


def _execute(run, *, acknowledge=False, grant_path=None, batch_limit=None):
    """Run sequential batches. A failed or leased batch is never marked successful."""
    if acknowledge is not True: raise PermissionError('LOCAL_RAW_CONSENT_REQUIRED')
    from pfrt.market.task_queue import TaskQueue
    from pfrt.market.worker import Worker
    from .update_handler import LocalDayUpdateHandler
    from .local_source_policy import load_scoped_registry, require_raw
    from .store import digest
    run = private_dir(run)
    with closing(db_open(run)) as db:
        meta = dict(db.execute('SELECT key,value FROM meta'))
        if meta.get('complete') != 'true': raise ValueError('INCOMPLETE_INVENTORY')
        source = external_root(meta['source'])
        load_scoped_registry(grant_path, source)
        batches = db.execute("SELECT * FROM batches WHERE state!='SUCCEEDED' ORDER BY id").fetchall()
        if not db.execute('SELECT count(*) FROM batches').fetchone()[0]:
            raise ValueError('PLAN_REQUIRED')
        if batches and batches[0]['id'] != 0:
            if not meta.get('source_rechecked_at'):
                raise ValueError('FIRST_BATCH_VERIFICATION_REQUIRED')
        if batch_limit is not None:
            if type(batch_limit) is not int or batch_limit < 1: raise ValueError('BATCH_LIMIT')
            batches = batches[:batch_limit]
        for batch in batches:
            i = batch['id']; folder = run / ('batch-%06d' % i)
            if i:
                exists=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='verifications'").fetchone()
                if not exists or not db.execute("SELECT 1 FROM verifications WHERE batch=0 AND state='PASS'").fetchone():
                    raise ValueError('FIRST_BATCH_VERIFICATION_REQUIRED')
            db.execute("DELETE FROM meta WHERE key='source_rechecked_at'");db.commit()
            folder.mkdir(mode=0o700,exist_ok=True)
            inputs = folder/'source'; inputs.mkdir(mode=0o700,exist_ok=True)
            rows = db.execute('SELECT * FROM files WHERE batch=? ORDER BY relative',(i,)).fetchall()
            try:
                for row in rows:
                    match=LAYOUT.fullmatch(row['relative'].replace(chr(92),'/'))
                    if not match or match[1] not in (None,match[2]) or row['symbol']!=match[2]+match[3]:
                        raise ValueError('LEDGER_SCOPE')
                expected_names={r['symbol']+'.day' for r in rows}
                if any(p.name not in expected_names for p in inputs.iterdir()):
                    raise ValueError('STAGED_SCOPE')
                for row in rows:
                    load_scoped_registry(grant_path, source)
                    target = inputs/(row['symbol']+'.day')
                    if target.exists():
                        check_source(source,row)
                        if target.is_symlink() or not target.is_file() or digest(target)!=row['sha256']:
                            raise ValueError('STAGED_HASH')
                    else:
                        # Copy to a unique private staging name; publish without replacement.
                        fd, name = tempfile.mkstemp(prefix='.copy-',dir=folder)
                        os.close(fd); tmp = Path(name); tmp.unlink()
                        try:
                            copy_checked(source,row['relative'],tmp,row['sha256'],row['size'],row['identity'])
                            load_scoped_registry(grant_path, source)
                            os.link(tmp,target)
                        finally:
                            tmp.unlink(missing_ok=True)
                def authorize():
                    require_raw(load_scoped_registry(grant_path, source))
                    check_staged(inputs,rows)
                    for row in rows:
                        check_source(source,row)
                queue = TaskQueue(folder/'tasks.sqlite')
                task,_ = queue.enqueue('LOCAL_FULL',{'mode':'full'},'bulk-'+str(i))
                while task['state']=='failed':
                    task,_ = queue.retry(task['task_id'])
                db.execute("UPDATE batches SET state='RUNNING',task_id=?,error=NULL WHERE id=?",
                           (task['task_id'],i))
                db.execute('UPDATE files SET task_id=? WHERE batch=?',(task['task_id'],i));db.commit()
                if task['state'] != 'succeeded':
                    Worker(queue,{'LOCAL_FULL':LocalDayUpdateHandler(inputs,folder/'store',authorize=authorize)},
                           max_attempts=1).run_once()
                result = queue.get(task['task_id'])
                if result['state'] != 'succeeded':
                    raise ValueError('TASK_NOT_COMPLETE')
                version = result['result']['version']
                root, manifest = manifest_at(folder/'store',version)
                if manifest['hashes'] != {r['symbol']:r['sha256'] for r in rows}:
                    raise ValueError('MANIFEST_SCOPE')
                if manifest['summary']['records'] != sum(r['records'] for r in rows):
                    raise ValueError('RECORD_COUNT')
                for part in manifest['parts'].values(): verified_path(root,part)
                db.execute("UPDATE batches SET state='SUCCEEDED',version=?,records=? WHERE id=?",
                           (version,manifest['summary']['records'],i))
                db.execute("UPDATE files SET status='IMPORTED',version=?,imported_at=? WHERE batch=?",(version,now(),i))
                db.commit()
            except (OSError, ValueError, RuntimeError, PermissionError) as exc:
                db.execute("UPDATE batches SET state='FAILED',error=? WHERE id=?",
                           (type(exc).__name__,i));db.commit()
                raise
    return summary(run)


def plan(run,batch_size=1024):
    with run_lock(run) as run: return _plan(run,batch_size)


def execute(run, *, acknowledge=False,grant_path=None,batch_limit=None):
    with run_lock(run) as run:
        return _execute(run,acknowledge=acknowledge,grant_path=grant_path,batch_limit=batch_limit)


def verify(run, *, grant_path=None):
    with run_lock(run) as run: return _verify(run,grant_path=grant_path)


def summary(run):
    with closing(db_open(run)) as db:
        meta=dict(db.execute('SELECT key,value FROM meta'))
        states=dict(db.execute('SELECT state,count(*) FROM batches GROUP BY state'))
        has_verifications=db.execute("SELECT 1 FROM sqlite_master WHERE name='verifications'").fetchone()
        verified=db.execute("SELECT count(*) FROM verifications WHERE state='PASS'").fetchone()[0] if has_verifications else 0
        files=dict(db.execute('SELECT status,count(*) FROM files GROUP BY status'))
        partitions=published_records=quarantined=0
        for batch in db.execute("SELECT id,version FROM batches WHERE state='SUCCEEDED'"):
            _,manifest=manifest_at(run/('batch-%06d' % batch['id'])/'store',batch['version'])
            partitions+=len(manifest['parts'])
            published_records+=manifest['summary']['records']
            quarantined+=manifest['summary']['quarantined']
        labels=Counter()
        for row in db.execute('SELECT labels FROM files WHERE labels IS NOT NULL'):
            labels.update(json.loads(row[0]))
        quality_exists=db.execute("SELECT 1 FROM sqlite_master WHERE name='quality_reviews'").fetchone()
        latest_quality=db.execute('SELECT state FROM quality_reviews ORDER BY rowid DESC LIMIT 1').fetchone() if quality_exists else None
        processed=bool(latest_quality and latest_quality[0]=='COMPLETE' and meta.get('complete')=='true' and states and set(states)=={'SUCCEEDED'}
                       and verified==sum(states.values()) and meta.get('source_rechecked_at'))
        return dict(complete=bool(processed and set(files)=={'IMPORTED'}),processing_complete=processed,
                    verified_batches=verified,source_rechecked=bool(meta.get('source_rechecked_at')),
                    files=files,
                    raw_partitions=partitions,raw_records=published_records,
                    raw_quality_quarantined=quarantined,label_hits=labels,
                    batches=dict(db.execute('SELECT state,count(*) FROM batches GROUP BY state')),
                    records=db.execute('SELECT coalesce(sum(records),0) FROM files').fetchone()[0],
                    anomalous=db.execute('SELECT coalesce(sum(anomalous),0) FROM files').fetchone()[0],
                    zero_volume=db.execute('SELECT coalesce(sum(zero_volume),0) FROM files').fetchone()[0],
                    versions=db.execute('SELECT count(DISTINCT version) FROM batches').fetchone()[0],
                    duplicate_content_groups=db.execute('SELECT count(*) FROM (SELECT sha256 FROM files WHERE sha256 IS NOT NULL GROUP BY sha256 HAVING count(*)>1)').fetchone()[0],
                    size_distribution=dict(db.execute("SELECT CASE WHEN size=0 THEN 'empty' WHEN size<1024 THEN 'under_1KiB' WHEN size<1048576 THEN 'under_1MiB' ELSE 'at_least_1MiB' END,count(*) FROM files WHERE size IS NOT NULL GROUP BY 1")))


def _verify(run, *, grant_path=None):
    """Back up and restore each successful batch into fresh independent stores."""
    import duckdb
    from .day_backup import backup, restore, _validated
    from .local_source_policy import load_scoped_registry
    from .day_store import COLUMNS, storage_inventory
    run = private_dir(run)
    with closing(db_open(run)) as db:
        source=external_root(dict(db.execute('SELECT key,value FROM meta'))['source'])
        def check_grant():
            load_scoped_registry(grant_path,source)
        check_grant()
        batches = db.execute("SELECT * FROM batches WHERE state='SUCCEEDED' ORDER BY id").fetchall()
        if not batches: raise ValueError('NO_SUCCESSFUL_BATCH')
        db.execute("DELETE FROM meta WHERE key='source_rechecked_at'");db.commit()
        db.execute("""CREATE TABLE IF NOT EXISTS verifications(
                      batch INTEGER PRIMARY KEY, state TEXT NOT NULL, checked_at TEXT, details TEXT)""")
        db.execute('DELETE FROM verifications')
        db.commit()
        for batch in batches:
            i = batch['id']; folder = run / ('batch-%06d' % i)
            store, saved, restored = folder/'store', folder/'backup', folder/'restored'
            if not (saved/'tdx-raw').exists(): backup(store, saved, check=check_grant)
            if not (restored/'tdx-raw').exists(): restore(saved, restored, check=check_grant)
            original_root, manifest = manifest_at(store,batch['version'])
            backup_root = saved/'tdx-raw'
            restored_root, restored_manifest = manifest_at(restored,batch['version'])
            if manifest != restored_manifest: raise ValueError('RESTORED_MANIFEST')
            if _validated(original_root) != _validated(backup_root) or _validated(original_root) != _validated(restored_root):
                raise ValueError('RESTORED_CATALOG')
            if storage_inventory(store)['status'] != 'CLEAN': raise ValueError('STORE_INVENTORY')
            checks = []
            with duckdb.connect() as query:
                query.execute("SET threads=2")
                query.execute("SET memory_limit='512MB'")
                for group, part in sorted(manifest['parts'].items()):
                    sql = 'SELECT count(*), bit_xor(hash('+','.join(COLUMNS)+')) FROM read_parquet(?)'
                    values = [query.execute(sql,[str(verified_path(root,part))]).fetchone()
                              for root in (original_root,backup_root,restored_root)]
                    if values[0] != values[1] or values[0] != values[2]:
                        raise ValueError('RESTORED_QUERY')
                    checks.append(values[0][0])
            if sum(checks) != batch['records']: raise ValueError('RESTORED_COUNT')
            db.execute("INSERT OR REPLACE INTO verifications VALUES (?,'PASS',?,?)",
                       (i,now(),json.dumps(dict(records=sum(checks),partitions=len(checks),
                                               query_fingerprint_matches=True))))
            db.commit()
        source=external_root(dict(db.execute('SELECT key,value FROM meta'))['source'])
        if source_names(source)!={row[0] for row in db.execute('SELECT relative FROM files')}:
            raise ValueError('SOURCE_INVENTORY_CHANGED')
        for row in db.execute('SELECT * FROM files WHERE sha256 IS NOT NULL'):
            check_source(source,row)
        if source_names(source)!={row[0] for row in db.execute('SELECT relative FROM files')}:
            raise ValueError('SOURCE_INVENTORY_CHANGED')
        db.execute("INSERT OR REPLACE INTO meta VALUES ('source_rechecked_at',?)",(now(),))
        db.commit()
    return summary(run)


def quality_review(run, *, acknowledge=False):
    """Append a read-only quality review; keep prior reviews and source files."""
    if acknowledge is not True: raise PermissionError('LOCAL_READ_CONSENT_REQUIRED')
    with run_lock(run) as run, closing(db_open(run)) as db:
        meta=dict(db.execute('SELECT key,value FROM meta'))
        if meta.get('complete')!='true':raise ValueError('INCOMPLETE_INVENTORY')
        db.executescript("""
            CREATE TABLE IF NOT EXISTS quality_reviews(id TEXT PRIMARY KEY,state TEXT,started TEXT,finished TEXT);
            CREATE TABLE IF NOT EXISTS quality_files(review_id TEXT,relative TEXT,details TEXT,
                PRIMARY KEY(review_id,relative));
        """)
        review=uuid.uuid4().hex
        db.execute("DELETE FROM meta WHERE key='source_rechecked_at'")
        db.execute("INSERT INTO quality_reviews VALUES (?,'RUNNING',?,NULL)",(review,now()));db.commit()
        try:
            source=external_root(meta['source'])
            if source_names(source)!={r[0] for r in db.execute('SELECT relative FROM files')}:
                raise ValueError('SOURCE_INVENTORY_CHANGED')
            rows=db.execute("SELECT * FROM files WHERE status IN ('READY','IMPORTED') ORDER BY relative")
            for row in rows:
                item=scan_file(source,row['relative'])
                if item['sha256']!=row['sha256'] or item['identity']!=row['identity'] or item['records']!=row['records']:
                    raise ValueError('SOURCE_CHANGED')
                db.execute('INSERT INTO quality_files VALUES (?,?,?)',(review,row['relative'],item['details']))
            if source_names(source)!={r[0] for r in db.execute('SELECT relative FROM files')}:
                raise ValueError('SOURCE_INVENTORY_CHANGED')
            db.execute("UPDATE quality_reviews SET state='COMPLETE',finished=? WHERE id=?",(now(),review))
            db.commit()
        except BaseException:
            db.rollback()
            db.execute("UPDATE quality_reviews SET state='FAILED',finished=? WHERE id=?",(now(),review))
            db.commit()
            raise
    return review


def quality_summary(run):
    with closing(db_open(run)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='quality_reviews'").fetchone():return {}
        row=db.execute("SELECT id,state,started,finished FROM quality_reviews ORDER BY rowid DESC LIMIT 1").fetchone()
        if not row:return {}
        result=dict(review_id=row['id'],state=row['state'],started=row['started'],finished=row['finished'])
        if row['state']!='COMPLETE':return result
        counts=Counter();years=Counter();covered=0
        for entry in db.execute('SELECT details FROM quality_files WHERE review_id=?',(row['id'],)):
            detail=json.loads(entry[0]);counts.update(detail['counts']);years.update(detail['zero_volume_by_year']);covered+=1
        total=db.execute('SELECT count(*) FROM files').fetchone()[0]
        return dict(result,counts=counts,zero_volume_by_year=years,covered_files=covered,
                    skipped_entries=total-covered,semantics='UNKNOWN',
                    zero_volume_means_suspension='NOT_ESTABLISHED',
                    tail_frequency='Misra-Gries capacity 64, per-file lower bounds; error <= N/65')


def save_summary(run):
    with run_lock(run) as run:
        result=summary(run)
        path=run/('summary-'+uuid.uuid4().hex+'.json')
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'w') as stream:
            json.dump(dict(created_at=now(),quality=quality_summary(run),**result),stream,indent=2,sort_keys=True)
            stream.flush();os.fsync(stream.fileno())
        return path


def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='command',required=True)
    p=commands.add_parser('inventory')
    p.add_argument('--source',required=True);p.add_argument('--output-root',required=True)
    p.add_argument('--acknowledge-read-only',action='store_true')
    p=commands.add_parser('plan');p.add_argument('run');p.add_argument('--batch-size',type=int,default=1024)
    p=commands.add_parser('execute');p.add_argument('run')
    p.add_argument('--acknowledge-local-raw-backup',action='store_true')
    p.add_argument('--local-grant',required=True)
    p.add_argument('--batch-limit',type=int)
    for name in ('summary','verify','report','quality'):
        p=commands.add_parser(name);p.add_argument('run')
        if name=='verify':
            p.add_argument('--acknowledge-local-raw-backup',action='store_true')
            p.add_argument('--local-grant',required=True)
        if name=='quality':p.add_argument('--acknowledge-read-only',action='store_true')
    args=parser.parse_args()
    try:
        if args.command=='inventory':
            if not args.acknowledge_read_only:raise PermissionError('LOCAL_READ_CONSENT_REQUIRED')
            run=inventory(args.source,args.output_root)
            result=dict(run=run.name,**summary(run))
        else:
            run=private_dir(Path(args.run))
            if args.command=='plan':plan(run,args.batch_size);result=summary(run)
            elif args.command=='execute':
                result=execute(run,acknowledge=args.acknowledge_local_raw_backup,grant_path=args.local_grant,batch_limit=args.batch_limit)
            elif args.command=='verify':
                if not args.acknowledge_local_raw_backup:raise PermissionError('LOCAL_RAW_CONSENT_REQUIRED')
                result=verify(run,grant_path=args.local_grant)
            elif args.command=='report':save_summary(run);result={}
            elif args.command=='quality':quality_review(run,acknowledge=args.acknowledge_read_only);result={}
            else:result=summary(run)
        # Output only an opaque run name and completion indication. Detailed counts stay local.
        print(json.dumps(dict(ok=True,complete=result.get('complete',False),
                              **({'run':result['run']} if 'run' in result else {}))))
    except (OSError,ValueError,RuntimeError,sqlite3.Error,KeyError,TypeError) as exc:
        print(json.dumps(dict(ok=False,error=type(exc).__name__)))
        raise SystemExit(2)


if __name__=='__main__':main()
