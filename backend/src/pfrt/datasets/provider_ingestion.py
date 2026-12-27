"""Durable, locally authorized Provider-to-raw ingestion. No standard-field conversion."""
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import json
import math
import os
import re
import sqlite3
import shutil
import time

import duckdb
from .registry import DataRequest
from .provider_access import ProviderAccess
from .catalog import external_root
from .day_store import _create_private_store, _store_lock, verified_path, CATALOG_DDL
from .store import digest, fsync_dir
from pfrt.market.execution import ExecutionResult, TaskCancelled

VERSION = 'provider-raw-v1'
IDENT = re.compile(r'^[A-Za-z0-9_.:-]{1,80}$')


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False)


def hashed(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def validate(payload, catalog, enabled):
    if not isinstance(payload, dict) or set(payload) != {'provider','dataset','instruments','start','end','frequency','mode','batch_size','operation_id'}:
        raise ValueError('INGEST_REQUEST')
    if not all(isinstance(payload[k], str) and IDENT.fullmatch(payload[k]) for k in ('provider','dataset','frequency')):
        raise ValueError('INGEST_SCOPE')
    if not isinstance(payload['operation_id'],str) or not IDENT.fullmatch(payload['operation_id']):raise ValueError('OPERATION_ID')
    instruments = payload['instruments']
    if not isinstance(instruments,list) or len(instruments)>1000 or not all(isinstance(i,str) and IDENT.fullmatch(i) for i in instruments) or len(set(instruments))!=len(instruments):
        raise ValueError('INGEST_INSTRUMENTS')
    if payload['mode'] not in ('full','incremental','backfill'):
        raise ValueError('INGEST_MODE')
    if catalog is None or payload['provider'] not in catalog[2] or not enabled(payload['provider']):
        raise PermissionError('PROVIDER_DISABLED')
    request=DataRequest(payload['dataset'],tuple(sorted(instruments)),payload['start'],payload['end'],payload['frequency'],batch_size=payload['batch_size'])
    registry, policy, _=catalog
    guard=getattr(registry,'management_guard',None)
    if guard:guard(payload['provider'],request.batch_size)
    grant=registry.require(payload['provider'],request.dataset,request.frequency,'read')
    if grant.raw_retention_allowed is not True:raise PermissionError('RAW_RETENTION_NOT_AUTHORIZED')
    if not callable(getattr(registry._entries[payload['provider']].provider,'verify_complete',None)):
        raise ValueError('PROVIDER_COMPLETENESS_UNSUPPORTED')
    if not callable(getattr(registry._entries[payload['provider']].provider,'source_fingerprint',None)):
        raise ValueError('PROVIDER_FINGERPRINT_UNSUPPORTED')
    for use in ('read_local','retain_local'):
        policy.require(payload['provider'],request.dataset,use)
    normalized=dict(payload,instruments=sorted(instruments))
    return normalized,request


def _schema(db):
    for statement in CATALOG_DDL:db.execute(statement)
    db.commit()
    db.executescript("""
      CREATE TABLE IF NOT EXISTS provider_raw_versions(version TEXT PRIMARY KEY, manifest TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS provider_raw_heads(scope TEXT PRIMARY KEY, version TEXT NOT NULL, watermark TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS provider_raw_tasks(task_id TEXT PRIMARY KEY, version TEXT NOT NULL, execution TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS provider_raw_requests(request_key TEXT PRIMARY KEY, version TEXT NOT NULL);
    """)


def _row(row, request):
    if len(row)>100 or any(not isinstance(k,str) or len(k)>80 or
       not (v is None or type(v) in (str,int,float,bool)) or
       isinstance(v,str) and len(v)>4096 or type(v) is float and not math.isfinite(v)
       for k,v in row.items()):
        raise ValueError('PROVIDER_ROW_SHAPE')
    from .model import day
    date=day(row.get('trade_date'))
    instrument=row.get('instrument_id')
    if not isinstance(instrument,str) or not IDENT.fullmatch(instrument) or not request.start<=date<=request.end:
        raise ValueError('PROVIDER_ROW_SCOPE')
    if request.instruments and instrument not in request.instruments:
        raise ValueError('PROVIDER_ROW_SCOPE')
    return canonical([instrument,date]), canonical(row)


def _ingest_legacy(payload, catalog, destination, context, enabled):
    payload, request=validate(payload,catalog,enabled)
    root=external_root(destination)/'tdx-raw'
    provider=catalog[0]._entries[payload['provider']].provider
    source_path=getattr(provider,'path',None)
    if source_path is not None and (source_path==root or root in source_path.parents):
        raise ValueError('OVERLAPPING_ROOTS')
    _create_private_store(root)
    scope=hashed([VERSION,payload['provider'],request.dataset,request.frequency,request.instruments])
    last_check=[0.0]
    def check():
        now=time.monotonic()
        if now-last_check[0]<0.1:return
        context.cancellation_token.raise_if_cancelled()
        context.check_lease()
        validate(payload,catalog,enabled)
        last_check[0]=now
    with _store_lock(root,exclusive=True), closing(sqlite3.connect(root/'catalog.sqlite')) as db:
        _schema(db)
        prior=db.execute('SELECT v.manifest FROM provider_raw_tasks t JOIN provider_raw_versions v ON v.version=t.version WHERE t.task_id=?',(context.task_id,)).fetchone()
        if prior:
            return json.loads(prior[0])['summary']
        request_key=hashed(payload)
        published=db.execute('SELECT v.manifest FROM provider_raw_requests r JOIN provider_raw_versions v ON v.version=r.version WHERE r.request_key=?',(request_key,)).fetchone()
        if published:
            with context.before_commit():
                db.execute('INSERT OR IGNORE INTO provider_raw_tasks VALUES(?,?,?)',(context.task_id,json.loads(published[0])['summary']['version'],canonical(dict(execution_id=context.execution_id,generation=context.generation,worker_id=context.worker_id))))
                db.commit()
            return json.loads(published[0])['summary']
        head=db.execute('SELECT version,watermark FROM provider_raw_heads WHERE scope=?',(scope,)).fetchone()
        if payload['mode']=='full' and head:raise ValueError('RAW_BASE_EXISTS')
        if payload['mode']!='full' and not head:raise ValueError('RAW_BASE_REQUIRED')
        if payload['mode']=='incremental' and head:
            from datetime import date,timedelta
            if request.start!=(date.fromisoformat(head[1])+timedelta(days=1)).isoformat():
                raise ValueError('WATERMARK_DISCONTINUITY')
        previous=None
        if head and payload['mode']!='full':
            previous=json.loads(db.execute('SELECT manifest FROM provider_raw_versions WHERE version=?',(head[0],)).fetchone()[0])
        if payload['mode']=='backfill' and previous:
            from datetime import date,timedelta
            if request.end!=(date.fromisoformat(previous['range_start'])-timedelta(days=1)).isoformat():
                raise ValueError('BACKFILL_DISCONTINUITY')
        source_sha256=catalog[0].source_fingerprint(payload['provider'],request,lambda:(check() or False))
        parts=[]; count=duplicates=pages=seen=0
        with TemporaryDirectory(dir=root/'staging',prefix='provider-') as tmp, duckdb.connect() as analytical:
            analytical.execute("SET threads=1")
            analytical.execute("SET memory_limit='128MB'")
            analytical.execute("SET temp_directory=''")
            with closing(sqlite3.connect(Path(tmp)/'keys.sqlite')) as keys:
                keys.execute('CREATE TABLE keys(k TEXT PRIMARY KEY, hash TEXT NOT NULL)')
                access=ProviderAccess(catalog[0],catalog[1],min_interval=0.05,max_pages=1000,enabled=enabled)
                def cancelled():
                    check()
                    return False
                for batch in access.batches(payload['provider'],request,cancelled=cancelled):
                    check()
                    values=[];page_bytes=0
                    seen+=len(batch.records)
                    for row in batch.records:
                        key, raw=_row(row,request)
                        rh=hashlib.sha256(raw.encode()).hexdigest()
                        old=keys.execute('SELECT hash FROM keys WHERE k=?',(key,)).fetchone()
                        if old:
                            if old[0]!=rh:raise ValueError('PROVIDER_DUPLICATE_CONFLICT')
                            raise ValueError('PROVIDER_DUPLICATE_KEY')
                        page_bytes+=len(raw.encode())+len(key.encode())
                        if page_bytes>16*1024**2:raise ValueError('PROVIDER_PAGE_BYTES')
                        keys.execute('INSERT INTO keys VALUES(?,?)',(key,rh))
                        values.append((key,raw))
                    pages+=1
                    if shutil.disk_usage(root).free<64*1024**2+sum(len(v[1]) for v in values):raise OSError('INSUFFICIENT_DISK_SPACE')
                    if values:
                        analytical.execute('CREATE OR REPLACE TABLE raw_rows(row_key VARCHAR, payload VARCHAR)')
                        analytical.executemany('INSERT INTO raw_rows VALUES (?,?)',values)
                        file=Path(tmp)/'page.parquet'
                        analytical.table('raw_rows').write_parquet(str(file),compression='zstd')
                        os.chmod(file,0o600)
                        with file.open('rb') as f:os.fsync(f.fileno())
                        checksum=digest(file)
                        target=root/'versions'/(checksum+'.parquet')
                        if target.is_symlink():raise ValueError('PARTITION_INTEGRITY')
                        if target.exists():
                            if digest(target)!=checksum:raise ValueError('PARTITION_INTEGRITY')
                        else:
                            os.link(file,target)
                            fsync_dir(target.parent)
                        file.unlink()
                        parts.append(dict(id=checksum,checksum=checksum,records=len(values)))
                        count+=len(values)
                    context.progress_reporter(dict(phase='provider',pages_done=pages,records_done=count,duplicates=duplicates))
        check()
        catalog[0].confirm_complete(payload['provider'],request,seen,cancelled)
        if source_sha256!=catalog[0].source_fingerprint(payload['provider'],request,cancelled):
            raise ValueError('PROVIDER_SOURCE_CHANGED')
        # Empty results are explicit; they cannot advance a watermark.
        if not count:raise ValueError('PROVIDER_NO_RECORDS')
        all_parts=(previous['parts'] if previous else [])+parts
        watermark=head[1] if head and payload['mode']=='backfill' else request.end
        range_start=min(previous['range_start'],request.start) if previous else request.start
        grant=catalog[0].require(payload['provider'],request.dataset,request.frequency,'read')
        evidence=[asdict(e) for e in catalog[1]._entries if e.provider==payload['provider']
                  and e.dataset==request.dataset and e.use in ('read_local','retain_local')]
        authorization=dict(usage_evidence_sha256=hashed(evidence),license_id=grant.license_id,evidence_sha256=grant.evidence_sha256,
                           uses=['read_local','retain_local'],synthetic=grant.synthetic)
        metadata=dict(schema=VERSION,scope=scope,request=payload,source_sha256=source_sha256,authorization=authorization,previous=head[0] if previous else None,
                      parts=all_parts,watermark=watermark,range_start=range_start,records=count+(previous['summary']['records'] if previous else 0),
                      pages=pages,duplicates=duplicates,standard_published=False,field_semantics='UNKNOWN')
        version=hashed(metadata)
        summary=dict(version=version,records=metadata['records'],pages=pages,duplicates=duplicates,
                     watermark=watermark,standard_published=False,provider=payload['provider'],dataset=request.dataset)
        manifest=dict(metadata,summary=summary)
        db.execute('BEGIN IMMEDIATE')
        try:
            validate(payload,catalog,enabled)
            with context.before_commit():
                db.execute('INSERT OR IGNORE INTO provider_raw_versions VALUES(?,?)',(version,canonical(manifest)))
                db.execute('INSERT OR REPLACE INTO provider_raw_heads VALUES(?,?,?)',(scope,version,watermark))
                db.execute('INSERT INTO provider_raw_tasks VALUES(?,?,?)',(context.task_id,version,canonical(dict(execution_id=context.execution_id,generation=context.generation,worker_id=context.worker_id))))
                db.execute('INSERT INTO provider_raw_requests VALUES(?,?)',(request_key,version))
                db.commit()
                fsync_dir(root)
        except BaseException:
            db.rollback()
            raise
        return summary


def ingest(payload,catalog,destination,context,enabled):
    # A committed task can recover its receipt without rereading a changed or
    # revoked source. This path performs no new data access or publication.
    root=external_root(destination)/'tdx-raw'
    catalog_path=root/'catalog.sqlite'
    if root.is_symlink() or catalog_path.is_symlink():raise ValueError('CATALOG_SYMLINK')
    if catalog_path.is_file():
        with _store_lock(root), closing(sqlite3.connect(catalog_path.as_uri()+'?mode=ro',uri=True)) as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='provider_raw_tasks'").fetchone():
                row=db.execute('SELECT v.manifest FROM provider_raw_tasks t JOIN provider_raw_versions v ON v.version=t.version WHERE t.task_id=?',(context.task_id,)).fetchone()
                if row:
                    manifest=json.loads(row[0])
                    normalized=dict(payload,instruments=sorted(payload['instruments']))
                    if manifest.get('request')!=normalized:raise ValueError('RECEIPT_SCOPE')
                    return manifest['summary']
    normalized,_=validate(payload,catalog,enabled)
    provider=catalog[0]._entries[normalized['provider']].provider
    if getattr(provider,'stable_cursor',False) is True:
        from .provider_checkpoint import ingest_checkpointed
        return ingest_checkpointed(normalized,catalog,destination,context,enabled)
    return _ingest_legacy(normalized,catalog,destination,context,enabled)


class ProviderIngestHandler:
    def __init__(self,catalog,destination,enabled):
        self.catalog=catalog;self.destination=destination;self.enabled=enabled

    def execute(self,request,context):
        try:
            result=ingest(request,self.catalog,self.destination,context,self.enabled)
            return ExecutionResult('succeeded',result)
        except TaskCancelled:
            return ExecutionResult('cancelled',code='TASK_CANCELLED')
        except PermissionError:
            return ExecutionResult('failed',code='PROVIDER_NOT_AUTHORIZED',retryable=False)
        except ValueError:
            return ExecutionResult('failed',code='PROVIDER_DATA_INVALID',retryable=False)
        except RuntimeError:
            context.cancellation_token.raise_if_cancelled()
            return ExecutionResult('failed',code='PROVIDER_UNAVAILABLE',retryable=True)


def versions(destination,limit=50,offset=0):
    root=external_root(destination)/'tdx-raw'
    catalog=root/'catalog.sqlite'
    if not catalog.exists():return {'items':[],'total':0}
    if catalog.is_symlink():raise ValueError('CATALOG_SYMLINK')
    with _store_lock(root), closing(sqlite3.connect(catalog.as_uri()+'?mode=ro',uri=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='provider_raw_versions'").fetchone():
            return {'items':[],'total':0}
        total=db.execute("SELECT count(*) FROM provider_raw_versions WHERE json_extract(manifest,'$.schema')=?",(VERSION,)).fetchone()[0]
        items=[]
        for version,text in db.execute("SELECT version,manifest FROM provider_raw_versions WHERE json_extract(manifest,'$.schema')=? ORDER BY rowid DESC LIMIT ? OFFSET ?",(VERSION,limit,offset)):
            m=json.loads(text)
            items.append(dict(m['summary'],previous=m['previous'],scope=m['scope'],partitions=len(m['parts'])))
        return dict(items=items,total=total)


def lineage(destination,version):
    if not re.fullmatch('[a-f0-9]{64}',version):raise ValueError('VERSION')
    root=external_root(destination)/'tdx-raw'
    catalog=root/'catalog.sqlite'
    if root.is_symlink() or catalog.is_symlink() or not catalog.is_file():raise ValueError('NO_CATALOG')
    with _store_lock(root), closing(sqlite3.connect(catalog.as_uri()+'?mode=ro',uri=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='provider_raw_versions'").fetchone():
            raise ValueError('UNKNOWN_VERSION')
        row=db.execute('SELECT manifest FROM provider_raw_versions WHERE version=?',(version,)).fetchone()
        if not row:raise ValueError('UNKNOWN_VERSION')
        manifest=json.loads(row[0])
        tasks=[dict(task_id=t,execution=json.loads(e)) for t,e in
               db.execute('SELECT task_id,execution FROM provider_raw_tasks WHERE version=?',(version,))]
        return dict(version=version,previous=manifest['previous'],request=manifest['request'],source_sha256=manifest['source_sha256'],
                    authorization=manifest['authorization'],partitions=manifest['parts'],
                    watermark=manifest['watermark'],tasks=tasks,standard_published=False,field_semantics='UNKNOWN')
