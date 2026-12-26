"""Independent, streaming row-by-row audit of a local Raw TDX DayStore."""
from collections import Counter, defaultdict
from datetime import date
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import time

import duckdb

from .catalog import external_root
from .day_audit import discover
from .day_store import bucket, manifest_at, verified_path
from .tdx import DAY


def _read_stable(path: Path, *, allow_empty=False) -> tuple[bytes, tuple[int, ...]]:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        if (not stat.S_ISREG(before.st_mode) or before.st_size < 0
                or (before.st_size == 0 and not allow_empty) or before.st_size > 64 * 1024**2):
            raise ValueError('SOURCE_FILE_SIZE')
        chunks=[];remaining=before.st_size
        while remaining:
            chunk=os.read(fd,min(1024*1024,remaining))
            if not chunk:raise ValueError('SOURCE_CHANGED')
            chunks.append(chunk);remaining-=len(chunk)
        if os.read(fd,1):raise ValueError('SOURCE_CHANGED')
        after=os.fstat(fd)
    finally:
        os.close(fd)
    identity=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
    if identity(before)!=identity(after):raise ValueError('SOURCE_CHANGED')
    return b''.join(chunks),identity(before)


def _quality(day, open_raw, high_raw, low_raw, close_raw, amount_raw, volume_raw, previous):
    try:
        date(day//10000,day//100%100,day%100)
        valid=True
    except ValueError:
        valid=False
    if not valid or day<=previous:return 'DATE',max(previous,day) if valid else previous
    if low_raw==0 or not low_raw<=open_raw<=high_raw or not low_raw<=close_raw<=high_raw:return 'OHLC',day
    if not math.isfinite(amount_raw) or amount_raw<0:return 'AMOUNT',day
    if not volume_raw or not amount_raw:return 'ZERO_ACTIVITY',day
    return 'UNCHECKED_UNITS',day


def _expected_partition(symbols, files, file_hashes, file_results, quality_counts):
    for symbol in sorted(symbols):
        relative,path=files[symbol]
        raw,_=_read_stable(path)
        sha=hashlib.sha256(raw).hexdigest()
        if sha!=file_hashes[symbol]:
            file_results[symbol]={'status':'SOURCE_HASH_MISMATCH','source_sha256':sha,
                                  'manifest_sha256':file_hashes[symbol]}
            continue
        if len(raw)%DAY.size:
            file_results[symbol]={'status':'MALFORMED_NOT_IMPORTED','source_sha256':sha,'records':0}
            continue
        previous=0;count=0
        for source_row,(trade_date,open_raw,high_raw,low_raw,close_raw,amount_raw,volume_raw,tail_raw) in enumerate(DAY.iter_unpack(raw)):
            quality,previous=_quality(trade_date,open_raw,high_raw,low_raw,close_raw,amount_raw,volume_raw,previous)
            quality_counts[quality]+=1;count+=1
            yield (symbol,source_row,trade_date,open_raw,high_raw,low_raw,close_raw,
                   amount_raw,volume_raw,tail_raw,quality)
        file_results[symbol]={'status':'PENDING_ROW_COMPARE','source_sha256':sha,'records':count,
                              'relative_path':relative}


def audit_store(source_root, store_root, version=None, *, fetch_rows=8192):
    """Compare all source rows and hashes with one immutable Raw version.

    Raw records are streamed per partition. Every source file is hashed before
    comparison; no decoded values are written back to either source or store.
    """
    started=time.monotonic();source=external_root(source_root);store=external_root(store_root)
    _,manifest=manifest_at(store,version)
    version=manifest['summary']['version']
    file_hashes=manifest['hashes']
    scan_errors=Counter();files={}
    for symbol,path in discover(source,scan_errors):
        files[symbol]=(path.relative_to(source).as_posix(),path)
    file_results={};differences=[];different_rows=0;compared=0;source_rows=0
    quality_counts=Counter();imported_symbols=set(file_hashes);source_symbols=set(files)
    missing_source=sorted(imported_symbols-source_symbols)
    extra_source=sorted(source_symbols-imported_symbols)
    # Valid, parseable source files must appear in the immutable Raw manifest.
    malformed_unimported=[]
    for symbol in extra_source:
        raw,_=_read_stable(files[symbol][1],allow_empty=True)
        if not raw or len(raw)%DAY.size:
            malformed_unimported.append(symbol)
        else:
            differences.append({'reason':'SOURCE_FILE_NOT_IMPORTED','symbol':symbol})
    for symbol in missing_source:
        differences.append({'reason':'IMPORTED_SOURCE_MISSING','symbol':symbol})
    part_symbols=defaultdict(set)
    for symbol in imported_symbols:part_symbols[bucket(symbol)].add(symbol)
    for partition,part in sorted(manifest['parts'].items()):
        path=verified_path(external_root(store)/'tdx-raw',part)
        db=duckdb.connect();db.execute('SET threads=2');db.execute("SET memory_limit='256MB'")
        cursor=db.execute('SELECT symbol,source_row,trade_date,open_raw,high_raw,low_raw,close_raw,amount_raw,volume_raw,tail_raw,quality '
                          'FROM read_parquet(?) ORDER BY symbol,source_row',[str(path)])
        expected=iter(_expected_partition(part_symbols[partition],files,file_hashes,file_results,quality_counts))
        actual_count=0
        while batch:=cursor.fetchmany(fetch_rows):
            for actual in batch:
                actual_count+=1;compared+=1
                try:expected_row=next(expected)
                except StopIteration:
                    different_rows+=1
                    if len(differences)<100:differences.append({'reason':'EXTRA_RAW_ROW','partition':partition,'row_offset':actual_count-1})
                    continue
                source_rows+=1
                if actual!=expected_row:
                    different_rows+=1
                    if len(differences)<100:
                        differences.append({'reason':'RAW_ROW_MISMATCH','symbol':expected_row[0],
                                            'source_row':expected_row[1],
                                            'fields':[name for name,left,right in zip(
                                                ('symbol','source_row','trade_date','open_raw','high_raw','low_raw',
                                                 'close_raw','amount_raw','volume_raw','tail_raw','quality'),
                                                expected_row,actual) if left!=right]})
        try:
            next(expected);different_rows+=1
            if len(differences)<100:differences.append({'reason':'MISSING_RAW_ROW','partition':partition})
        except StopIteration:pass
        db.close()
        if actual_count!=part['counts'].get('UNCHECKED_UNITS',0)+sum(
                value for key,value in part['counts'].items() if key!='UNCHECKED_UNITS'):
            differences.append({'reason':'PARTITION_MANIFEST_COUNT','partition':partition,
                                'observed':actual_count})
    for symbol in imported_symbols:
        if symbol not in file_results:
            differences.append({'reason':'FILE_NOT_AUDITED','symbol':symbol})
        elif file_results[symbol]['status']=='PENDING_ROW_COMPARE':
            file_results[symbol]['status']='PASS'
        elif file_results[symbol]['status']!='PASS':
            differences.append({'reason':file_results[symbol]['status'],'symbol':symbol})
    manifest_quality=Counter(manifest['summary'].get('quality',{}))
    if quality_counts!=manifest_quality:
        differences.append({'reason':'QUALITY_TOTAL_MISMATCH','source':dict(quality_counts),
                            'raw':dict(manifest_quality)})
    final_errors=Counter();final_symbols={symbol for symbol,_ in discover(source,final_errors)}
    if final_symbols!=source_symbols or final_errors!=scan_errors:
        differences.append({'reason':'SOURCE_INVENTORY_CHANGED','initial_candidate_files':len(source_symbols),
                            'final_candidate_files':len(final_symbols),
                            'initial_errors':dict(scan_errors),'final_errors':dict(final_errors)})
    status='PASS' if not differences and compared==manifest['summary']['records'] else 'FAIL'
    return {'status':status,'version':version,'imported_files':len(imported_symbols),
            'source_candidate_files':len(source_symbols),'source_malformed_unimported':len(malformed_unimported),
            'source_unrecognized_or_duplicate_entries':dict(scan_errors),
            'records_compared':compared,'source_rows_read':source_rows,
            'raw_manifest_records':manifest['summary']['records'],'row_differences':different_rows,
            'file_results':file_results,'quality_source':dict(quality_counts),
            'quality_manifest':dict(manifest_quality),'differences':differences,
            'field_semantics':'UNKNOWN','instrument_identity':'SOURCE_CODE_ONLY',
            'standard_allowed':False,'strict_pit_allowed':False,
            'elapsed_seconds':round(time.monotonic()-started,3)}


def save_private_report(report, output, *, source_root, repo_root):
    target=Path(output).expanduser()
    if not target.is_absolute() or target.is_symlink():raise ValueError('REPORT_PATH_REQUIRED')
    source=external_root(source_root);repo=Path(repo_root).resolve()
    if target.resolve().is_relative_to(source) or target.resolve().is_relative_to(repo):
        raise ValueError('REPORT_MUST_BE_PRIVATE_EXTERNAL')
    parent=target.parent.resolve();metadata=parent.stat()
    if metadata.st_uid!=os.getuid() or stat.S_IMODE(metadata.st_mode)&0o077:
        raise ValueError('PRIVATE_DIRECTORY_REQUIRED')
    fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'w',encoding='utf-8') as stream:
        json.dump(report,stream,sort_keys=True,ensure_ascii=False,indent=2);stream.write('\n');stream.flush();os.fsync(stream.fileno())
