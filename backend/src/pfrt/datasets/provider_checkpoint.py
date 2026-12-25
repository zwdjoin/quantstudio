"""Page commits for stable local providers. A checkpoint and its immutable page share one transaction."""
from contextlib import closing
from dataclasses import replace
from datetime import datetime, timezone, date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from dataclasses import asdict
import json
import os
import shutil
import sqlite3
import time

import duckdb

from .catalog import external_root
from .day_store import _create_private_store, _store_lock, verified_path
from .provider_access import ProviderAccess
from .provider_ingestion import VERSION, _schema, _row, canonical, hashed, validate
from .store import digest, fsync_dir

PAGE_SCHEMA='provider-raw-page-v1'


def schema(db):
    _schema(db)
    db.executescript("""
      CREATE TABLE IF NOT EXISTS provider_checkpoints(operation_id TEXT PRIMARY KEY, state TEXT NOT NULL, seal TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS provider_page_keys(operation_id TEXT, row_key TEXT, sequence INTEGER NOT NULL, PRIMARY KEY(operation_id,row_key));
      CREATE INDEX IF NOT EXISTS provider_page_keys_sequence ON provider_page_keys(operation_id,sequence);
      CREATE TABLE IF NOT EXISTS provider_pages(operation_id TEXT, sequence INTEGER, version TEXT NOT NULL,
        cursor_hash TEXT, PRIMARY KEY(operation_id,sequence), UNIQUE(operation_id,cursor_hash));
    """)


def _now():
    return datetime.now(timezone.utc).isoformat()


def _load(db, operation, request_hash, source_hash, *, root=None, deep=True):
    row=db.execute('SELECT state,seal FROM provider_checkpoints WHERE operation_id=?',(operation,)).fetchone()
    if not row:return None
    state=json.loads(row[0])
    if hashed(state)!=row[1] or state['request_hash']!=request_hash or hashed(state['request'])!=request_hash or state['source_sha256']!=source_hash:
        raise ValueError('CHECKPOINT_INVALID')
    if not deep:return state
    pages=db.execute('SELECT sequence,version FROM provider_pages WHERE operation_id=? ORDER BY sequence',(operation,)).fetchall()
    if len(pages)!=state['sequence'] or [p[0] for p in pages]!=list(range(1,len(pages)+1)):
        raise ValueError('CHECKPOINT_INVALID')
    if db.execute('SELECT count(*) FROM provider_page_keys WHERE operation_id=?',(operation,)).fetchone()[0]!=state['records']:
        raise ValueError('CHECKPOINT_INVALID')
    previous=None
    for seq,version in pages:
        record=db.execute('SELECT manifest FROM provider_raw_versions WHERE version=?',(version,)).fetchone()
        if not record:raise ValueError('CHECKPOINT_INVALID')
        manifest=json.loads(record[0])
        if (hashed({k:v for k,v in manifest.items() if k!='summary'})!=version or
                manifest.get('previous_page')!=previous or manifest.get('sequence')!=seq):
            raise ValueError('CHECKPOINT_INVALID')
        keys=[r[0] for r in db.execute('SELECT row_key FROM provider_page_keys WHERE operation_id=? AND sequence=? ORDER BY row_key',(operation,seq))]
        if hashed(keys)!=manifest.get('keys_sha256') or len(keys)!=manifest['records']:
            raise ValueError('CHECKPOINT_INVALID')
        if root is not None:
            for part in manifest['parts']:verified_path(root,part)
        previous=version
    if pages:
        last=db.execute('SELECT cursor_hash FROM provider_pages WHERE operation_id=? AND sequence=?',(operation,len(pages))).fetchone()[0]
        if last!=(hashed(state['cursor']) if state['cursor'] is not None else None):
            raise ValueError('CHECKPOINT_INVALID')
    if previous!=state['last_version']:raise ValueError('CHECKPOINT_INVALID')
    return state


def _save(db, operation, state):
    db.execute('INSERT OR REPLACE INTO provider_checkpoints VALUES(?,?,?)',
               (operation,canonical(state),hashed(state)))


def _manifest(metadata, summary):
    version=hashed(metadata)
    return version,dict(metadata,summary=dict(summary,version=version))


def _write_partition(root, rows):
    if not rows:return None
    if shutil.disk_usage(root).free<64*1024**2+sum(len(v) for _,v in rows):
        raise OSError('INSUFFICIENT_DISK_SPACE')
    with TemporaryDirectory(dir=root/'staging',prefix='page-') as tmp, duckdb.connect() as db:
        db.execute("SET threads=1")
        db.execute("SET memory_limit='128MB'")
        db.execute("SET temp_directory=''")
        db.execute('CREATE TABLE raw_rows(row_key VARCHAR, payload VARCHAR)')
        db.executemany('INSERT INTO raw_rows VALUES (?,?)',rows)
        path=Path(tmp)/'page.parquet'
        db.table('raw_rows').write_parquet(str(path),compression='zstd')
        os.chmod(path,0o600)
        with path.open('rb') as stream:os.fsync(stream.fileno())
        checksum=digest(path)
        target=root/'versions'/(checksum+'.parquet')
        if target.is_symlink():raise ValueError('PARTITION_INTEGRITY')
        if target.exists():
            if digest(target)!=checksum:raise ValueError('PARTITION_INTEGRITY')
        else:
            try:os.link(path,target)
            except FileExistsError:
                if target.is_symlink() or digest(target)!=checksum:raise ValueError('PARTITION_INTEGRITY')
            fsync_dir(target.parent)
        return dict(id=checksum,checksum=checksum,records=len(rows))


def ingest_checkpointed(payload,catalog,destination,context,enabled):
    payload,request=validate(payload,catalog,enabled)
    root=external_root(destination)/'tdx-raw'
    provider=catalog[0]._entries[payload['provider']].provider
    source_path=getattr(provider,'path',None)
    if source_path is not None and (source_path==root or root in source_path.parents):
        raise ValueError('OVERLAPPING_ROOTS')
    _create_private_store(root)
    operation=payload['operation_id']
    request_hash=hashed(payload)
    scope=hashed([VERSION,payload['provider'],request.dataset,request.frequency,request.instruments])
    last_check=[0.0]
    def check():
        now=time.monotonic()
        if now-last_check[0]>=0.1:
            context.cancellation_token.raise_if_cancelled()
            context.check_lease()
            validate(payload,catalog,enabled)
            last_check[0]=now
        return False
    source_hash=catalog[0].source_fingerprint(payload['provider'],request,check)
    grant=catalog[0].require(payload['provider'],request.dataset,request.frequency,'read')
    evidence=[asdict(e) for e in catalog[1]._entries if e.provider==payload['provider']
              and e.dataset==request.dataset and e.use in ('read_local','retain_local')]
    authorization=dict(usage_evidence_sha256=hashed(evidence),license_id=grant.license_id,
                       evidence_sha256=grant.evidence_sha256,uses=['read_local','retain_local'],synthetic=grant.synthetic)
    with _store_lock(root,exclusive=True), closing(sqlite3.connect(root/'catalog.sqlite')) as db:
        schema(db)
        prior=db.execute('SELECT v.manifest FROM provider_raw_tasks t JOIN provider_raw_versions v ON v.version=t.version WHERE t.task_id=?',(context.task_id,)).fetchone()
        if prior:return json.loads(prior[0])['summary']
        published=db.execute('SELECT v.manifest FROM provider_raw_requests r JOIN provider_raw_versions v ON v.version=r.version WHERE r.request_key=?',(request_hash,)).fetchone()
        if published:
            with context.before_commit():
                db.execute('INSERT OR IGNORE INTO provider_raw_tasks VALUES(?,?,?)',(context.task_id,json.loads(published[0])['summary']['version'],canonical(dict(execution_id=context.execution_id,generation=context.generation,worker_id=context.worker_id))))
                db.commit()
            return json.loads(published[0])['summary']
        state=_load(db,operation,request_hash,source_hash,deep=False)
        if not state:
            head=db.execute('SELECT version,watermark FROM provider_raw_heads WHERE scope=?',(scope,)).fetchone()
            if payload['mode']=='full' and head:raise ValueError('RAW_BASE_EXISTS')
            if payload['mode']!='full' and not head:raise ValueError('RAW_BASE_REQUIRED')
            previous=None
            if head:previous=json.loads(db.execute('SELECT manifest FROM provider_raw_versions WHERE version=?',(head[0],)).fetchone()[0])
            if payload['mode']=='incremental' and request.start!=(date.fromisoformat(head[1])+timedelta(days=1)).isoformat():
                raise ValueError('WATERMARK_DISCONTINUITY')
            if payload['mode']=='backfill' and request.end!=(date.fromisoformat(previous['range_start'])-timedelta(days=1)).isoformat():
                raise ValueError('BACKFILL_DISCONTINUITY')
            state=dict(request=payload,request_hash=request_hash,source_sha256=source_hash,scope=scope,sequence=0,records=0,
                       cursor=None,last_version=None,state='READING',base_version=head[0] if head else None,
                       created_at=_now(),updated_at=_now(),task_id=context.task_id,generation=context.generation)
        if state['state'] not in ('READING','READY'):raise ValueError('CHECKPOINT_INVALID')
    if state['sequence']:
        with closing(sqlite3.connect((root/'catalog.sqlite').as_uri()+'?mode=ro',uri=True)) as reader:
            if _load(reader,operation,request_hash,source_hash,root=root)!=state:
                raise ValueError('CHECKPOINT_CONFLICT')
    if state['state']=='READING':
        remaining=replace(request,cursor=state['cursor'])
        access=ProviderAccess(catalog[0],catalog[1],min_interval=0.05,max_pages=1000-state['sequence'],enabled=enabled)
        for batch in access.batches(payload['provider'],remaining,cancelled=check):
            check()
            rows=[];page_bytes=0
            for row in batch.records:
                key,raw=_row(row,request)
                page_bytes+=len(raw.encode())+len(key.encode())
                if page_bytes>16*1024**2:raise ValueError('PROVIDER_PAGE_BYTES')
                rows.append((key,raw))
            # Build immutable content outside the writer lock. Unreferenced files
            # remain visible to inventory if the fenced metadata commit fails.
            part=_write_partition(root,rows)
            with _store_lock(root,exclusive=True), closing(sqlite3.connect(root/'catalog.sqlite')) as db:
                current=_load(db,operation,request_hash,source_hash,deep=False)
                if current is not None and current['sequence']!=state['sequence']:
                    raise ValueError('CHECKPOINT_CONFLICT')
                for key,_ in rows:
                    if db.execute('SELECT 1 FROM provider_page_keys WHERE operation_id=? AND row_key=?',(operation,key)).fetchone():
                        raise ValueError('PROVIDER_DUPLICATE_KEY')
                if len({key for key,_ in rows})!=len(rows):raise ValueError('PROVIDER_DUPLICATE_KEY')
                cursor_hash=hashed(batch.next_cursor) if batch.next_cursor is not None else None
                if cursor_hash and db.execute('SELECT 1 FROM provider_pages WHERE operation_id=? AND cursor_hash=?',(operation,cursor_hash)).fetchone():
                    raise ValueError('PAGE_CURSOR')
                seq=state['sequence']+1
                meta=dict(schema=PAGE_SCHEMA,operation_id=operation,sequence=seq,previous_page=state['last_version'],
                          source_sha256=source_hash,request_hash=request_hash,keys_sha256=hashed(sorted(k for k,_ in rows)),parts=[part] if part else [],
                          authorization=authorization,records=len(rows),standard_published=False)
                version,manifest=_manifest(meta,dict(records=len(rows),state='CHECKPOINT',provider=payload['provider'],dataset=request.dataset))
                next_state=dict(state,sequence=seq,records=state['records']+len(rows),cursor=batch.next_cursor,
                                last_version=version,state='READY' if batch.next_cursor is None else 'READING',
                                task_id=context.task_id,generation=context.generation,updated_at=_now())
                db.execute('BEGIN IMMEDIATE')
                try:
                    validate(payload,catalog,enabled)
                    with context.before_checkpoint():
                        db.execute('INSERT OR IGNORE INTO provider_raw_versions VALUES(?,?)',(version,canonical(manifest)))
                        db.execute('INSERT INTO provider_pages VALUES(?,?,?,?)',(operation,seq,version,cursor_hash))
                        db.executemany('INSERT INTO provider_page_keys VALUES(?,?,?)',[(operation,k,seq) for k,_ in rows])
                        _save(db,operation,next_state)
                        db.commit()
                        fsync_dir(root)
                except BaseException:
                    db.rollback();raise
                state=next_state
            elapsed=max(.001,(datetime.now(timezone.utc)-datetime.fromisoformat(state['created_at'])).total_seconds())
            context.progress_reporter(dict(phase='provider',pages_done=seq,records_done=state['records'],
                checkpoint_state=state['state'],checkpoint_version=version,last_commit_at=state['updated_at'],
                records_per_second=round(state['records']/elapsed,2),generation=context.generation))
    check()
    catalog[0].confirm_complete(payload['provider'],request,state['records'],check)
    if source_hash!=catalog[0].source_fingerprint(payload['provider'],request,check):raise ValueError('PROVIDER_SOURCE_CHANGED')
    if not state['records']:raise ValueError('PROVIDER_NO_RECORDS')
    # Verify immutable page files and key indexes without holding the writer lock.
    with closing(sqlite3.connect((root/'catalog.sqlite').as_uri()+'?mode=ro',uri=True)) as reader:
        verified_state=_load(reader,operation,request_hash,source_hash,root=root)
    with _store_lock(root,exclusive=True), closing(sqlite3.connect(root/'catalog.sqlite')) as db:
        state=_load(db,operation,request_hash,source_hash,deep=False)
        if state!=verified_state:raise ValueError('CHECKPOINT_CONFLICT')
        head=db.execute('SELECT version,watermark FROM provider_raw_heads WHERE scope=?',(scope,)).fetchone()
        if (head[0] if head else None)!=state['base_version']:raise ValueError('RAW_HEAD_CONFLICT')
        previous=json.loads(db.execute('SELECT manifest FROM provider_raw_versions WHERE version=?',(head[0],)).fetchone()[0]) if head else None
        parts=list(previous['parts']) if previous else []
        for row in db.execute('SELECT v.manifest FROM provider_pages p JOIN provider_raw_versions v ON v.version=p.version WHERE p.operation_id=? ORDER BY p.sequence',(operation,)):
            page=json.loads(row[0])
            for part in page['parts']:
                parts.append(part)
        watermark=head[1] if head and payload['mode']=='backfill' else request.end
        metadata=dict(schema=VERSION,scope=scope,request=payload,source_sha256=source_hash,authorization=authorization,
                      previous=head[0] if head else None,parts=parts,watermark=watermark,
                      range_start=min(previous['range_start'],request.start) if previous else request.start,
                      records=state['records']+(previous['summary']['records'] if previous else 0),
                      pages=state['sequence'],duplicates=0,standard_published=False,field_semantics='UNKNOWN',
                      checkpoint_version=state['last_version'])
        version,manifest=_manifest(metadata,dict(records=metadata['records'],pages=state['sequence'],duplicates=0,
            watermark=watermark,standard_published=False,provider=payload['provider'],dataset=request.dataset))
        complete=dict(state,state='COMPLETE',final_version=version,updated_at=_now(),generation=context.generation,task_id=context.task_id)
        db.execute('BEGIN IMMEDIATE')
        try:
            validate(payload,catalog,enabled)
            with context.before_commit():
                db.execute('INSERT OR IGNORE INTO provider_raw_versions VALUES(?,?)',(version,canonical(manifest)))
                db.execute('INSERT OR REPLACE INTO provider_raw_heads VALUES(?,?,?)',(scope,version,watermark))
                db.execute('INSERT INTO provider_raw_tasks VALUES(?,?,?)',(context.task_id,version,canonical(dict(execution_id=context.execution_id,generation=context.generation,worker_id=context.worker_id))))
                db.execute('INSERT INTO provider_raw_requests VALUES(?,?)',(request_hash,version))
                _save(db,operation,complete)
                db.commit()
                fsync_dir(root)
        except BaseException:
            db.rollback();raise
        return manifest['summary']


def checkpoint_report(destination,operation):
    import re
    if not isinstance(operation,str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,80}',operation):raise ValueError('OPERATION_ID')
    root=external_root(destination)/'tdx-raw'
    catalog=root/'catalog.sqlite'
    if root.is_symlink() or catalog.is_symlink() or not catalog.is_file():raise ValueError('NO_CATALOG')
    with _store_lock(root), closing(sqlite3.connect(catalog.as_uri()+'?mode=ro',uri=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='provider_checkpoints'").fetchone():return None
        row=db.execute('SELECT state,seal FROM provider_checkpoints WHERE operation_id=?',(operation,)).fetchone()
        if not row:return None
        state=json.loads(row[0])
        if hashed(state)!=row[1]:raise ValueError('CHECKPOINT_INVALID')
        pages=[dict(sequence=s,version=v) for s,v in db.execute('SELECT sequence,version FROM provider_pages WHERE operation_id=? ORDER BY sequence',(operation,))]
        return {k:state.get(k) for k in ('state','request','source_sha256','sequence','records','last_version','final_version','created_at','updated_at','generation','task_id')} | {'pages':pages}
