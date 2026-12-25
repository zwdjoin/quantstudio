"""Explicit opt-in, local-only validation of one previously authorized TDX file.

No source names, rows or paths are printed. The prior receipt narrows the scope
to its single content fingerprint. No vendor licensing or standard admission is
asserted by this local operator consent.
"""
import argparse
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import uuid

from pfrt.datasets.catalog import external_root
from pfrt.datasets.day_anomaly import analyze
from pfrt.datasets.day_audit import discover
from pfrt.datasets.day_backup import backup,restore
from pfrt.datasets.day_store import sample,manifest_at,verified_path,COLUMNS
from pfrt.datasets.local_source_policy import registry_for,require_raw
from pfrt.datasets.provider import Authorization
from pfrt.datasets.store import digest
from pfrt.datasets.update_handler import LocalDayUpdateHandler
from pfrt.market.task_queue import TaskQueue
from pfrt.market.worker import Worker


@contextmanager
def source_stream(root,path):
    """Open a regular file beneath the authorized root without following links."""
    relative=path.relative_to(root)
    if not relative.parts or '..' in relative.parts:raise ValueError('SOURCE_SCOPE')
    directory=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        for part in relative.parts[:-1]:
            child=os.open(part,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=directory)
            os.close(directory);directory=child
        fd=os.open(relative.name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=directory)
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            os.close(fd);raise ValueError('SOURCE_NOT_REGULAR')
        with os.fdopen(fd,'rb') as stream:yield stream
    finally:
        os.close(directory)


def copy_bounded(stream,target,size):
    remaining=size
    while remaining:
        chunk=stream.read(min(1024*1024,remaining))
        if not chunk:raise ValueError('SOURCE_CHANGED')
        target.write(chunk);remaining-=len(chunk)
    if stream.read(1):raise ValueError('SOURCE_CHANGED')


def source_digest(root,path,size):
    h=hashlib.sha256()
    with source_stream(root,path) as stream:
        before=os.fstat(stream.fileno())
        if before.st_size!=size:raise ValueError('SOURCE_CHANGED')
        remaining=size
        while remaining:
            chunk=stream.read(min(1024*1024,remaining))
            if not chunk:raise ValueError('SOURCE_CHANGED')
            h.update(chunk);remaining-=len(chunk)
        if stream.read(1):raise ValueError('SOURCE_CHANGED')
        after=os.fstat(stream.fileno())
    identity=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
    if identity(before)!=identity(after):raise ValueError('SOURCE_CHANGED')
    return h.hexdigest()


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--source',required=True)
    p.add_argument('--source-file',required=True,help='explicit authorized .day file within source')
    p.add_argument('--prior-receipt',required=True)
    p.add_argument('--output-root',required=True)
    p.add_argument('--acknowledge-local-raw-backup',action='store_true')
    a=p.parse_args()
    if not a.acknowledge_local_raw_backup:raise ValueError('LOCAL_CONSENT_REQUIRED')
    source=external_root(a.source);out=external_root(a.output_root)
    if source==out or source in out.parents or out in source.parents:raise ValueError('OVERLAPPING_ROOTS')
    prior=Path(a.prior_receipt)
    if prior.is_symlink() or not prior.is_file():raise ValueError('PRIOR_RECEIPT')
    receipt=json.loads(prior.read_text())
    if receipt.get('input_file_count')!=1 or receipt.get('standard_dataset_published') is not False:
        raise ValueError('PRIOR_SCOPE')
    expected=receipt['input_sha256'];size=receipt['input_size_bytes']
    if len(expected)!=64 or type(size) is not int:raise ValueError('PRIOR_SCOPE')
    selected=Path(a.source_file)
    if not selected.is_absolute() or selected.is_symlink():raise ValueError('SOURCE_SCOPE')
    if source not in selected.parents:raise ValueError('SOURCE_SCOPE')
    matches=[]
    for symbol,path in discover(source,Counter()):
        if path==selected:matches.append((symbol,path))
    if len(matches)!=1:raise ValueError('SOURCE_MATCH')
    symbol,path=matches[0]
    with source_stream(source,path) as src:before=os.fstat(src.fileno())
    if before.st_size!=size or source_digest(source,path,size)!=expected:raise ValueError('SOURCE_MATCH')
    out.mkdir(parents=True,exist_ok=True)
    run=Path(tempfile.mkdtemp(prefix='m292-raw-validation-',dir=out))
    inputs=run/'source';inputs.mkdir(mode=0o700)
    dest=inputs/path.name
    with source_stream(source,path) as src, dest.open('xb') as target:
        os.fchmod(target.fileno(),0o600)
        copy_bounded(src,target,size)
        target.flush();os.fsync(target.fileno())
    if digest(dest)!=expected:raise ValueError('SOURCE_CHANGED')
    audit=analyze(inputs)
    if not audit['complete'] or audit['records']<1:raise ValueError('ANALYZER_FAILED')
    del audit
    # Explicit user consent is scoped to the matched local file and requested
    # operations. This record does not establish third-party licensing.
    consent=dict(scope='one previously authorized local file; raw import, query, backup and restore',
                 source_sha256=expected,prior_receipt_sha256=digest(prior),
                 vendor_license_verified=False,standard_publication=False)
    evidence=hashlib.sha256(json.dumps(consent,sort_keys=True).encode()).hexdigest()
    grant=Authorization('tdx-local','local-user-raw-only',('tdx-raw-day',),verified=True,
                        synthetic=False,evidence_sha256=evidence,approved_by='local-user',raw_retention_allowed=True)
    registry=registry_for(grant)
    def authorize():
        require_raw(registry)
        if source_digest(source,path,size)!=expected or digest(dest)!=expected:raise PermissionError('SOURCE_CHANGED')
    q=TaskQueue(run/'tasks.sqlite')
    task,_=q.enqueue('LOCAL_FULL',{'mode':'full'},'raw-validation-'+uuid.uuid4().hex)
    worker=Worker(q,{'LOCAL_FULL':LocalDayUpdateHandler(inputs,run/'raw-store',authorize=authorize)},max_attempts=1)
    worker.run_once()
    result=q.get(task['task_id'])
    if result['state']!='succeeded':raise ValueError('WORKER_FAILED')
    version=result['result']['version']
    def fingerprint_query(store):
        import duckdb
        root,manifest=manifest_at(store,version)
        results=[]
        with duckdb.connect() as db:
            for group,part in sorted(manifest['parts'].items()):
                path=verified_path(root,part)
                columns=','.join(COLUMNS)
                count,checksum=db.execute('SELECT count(*),bit_xor(hash('+columns+')) FROM read_parquet(?)',[str(path)]).fetchone()
                results.append((group,count,checksum))
        return results
    original_query=fingerprint_query(run/'raw-store')
    if sum(r[1] for r in original_query)!=result['result']['records']:raise ValueError('QUERY_COUNT')
    rows=sample(run/'raw-store',version,symbol)
    query_hash=hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()
    count=len(rows);del rows
    backup(run/'raw-store',run/'backup')
    restore(run/'backup',run/'restored')
    rows=sample(run/'restored',version,symbol)
    restored_hash=hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()
    restored_count=len(rows);del rows
    restored_query=fingerprint_query(run/'restored')
    with source_stream(source,path) as src:after=os.fstat(src.fileno())
    unchanged=(before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns)==(
        after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns) and source_digest(source,path,size)==expected
    if not unchanged or not count or query_hash!=restored_hash or count!=restored_count or original_query!=restored_query:
        raise ValueError('VALIDATION_MISMATCH')
    _,manifest=manifest_at(run/'raw-store',version)
    report=dict(schema=1,validated_at=datetime.now(timezone.utc).isoformat(),scope=consent,
                source_files=1,imported_files=result['result']['files'],records=result['result']['records'],
                partitions=result['result']['partitions'],raw_version=version,source_unchanged=unchanged,
                query_count=count,restored_query_count=restored_count,query_hash_matches=True,
                full_partition_query_count=sum(r[1] for r in original_query),all_partition_queries_match=True,
                backup_restored=True,worker_state=result['state'],standard_published=False,
                strict_pit_eligible=False,field_semantics='UNKNOWN',source_sha256=expected)
    output=run/'receipt.json'
    fd=os.open(output,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'w') as f:json.dump(report,f,indent=2);f.flush();os.fsync(f.fileno())
    print(json.dumps(dict(validated=True,receipt=str(output.relative_to(out)))))


if __name__=='__main__':
    try:main()
    except Exception as exc:
        print(json.dumps(dict(validated=False,code=type(exc).__name__)),file=sys.stderr)
        raise SystemExit(1)
