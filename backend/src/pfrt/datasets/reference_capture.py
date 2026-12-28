"""Checkpointed, operator-authorized remote capture using the existing task worker."""
from contextlib import closing, contextmanager
from dataclasses import asdict, replace
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat

from .catalog import external_root
from .provider_access import ProviderAccess
from .provider_ingestion import canonical, hashed
from .registry import DataRequest
from pfrt.market.execution import ExecutionResult, TaskCancelled

VERSION='remote-capture-v3'


def _private_dir(path):
    path=external_root(path)
    path.mkdir(mode=0o700,parents=True,exist_ok=True)
    info=path.stat()
    if info.st_uid!=os.getuid() or stat.S_IMODE(info.st_mode)&0o077:
        raise PermissionError('CAPTURE_DIRECTORY_PRIVATE')
    return path


@contextmanager
def _lock(path):
    fd=os.open(path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        info=os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_nlink!=1 or stat.S_IMODE(info.st_mode)&0o077:
            raise PermissionError('CAPTURE_FILE_PRIVATE')
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield
    finally:os.close(fd)


def validate_capture(payload,catalog,manager):
    if not isinstance(payload,dict) or set(payload)!={'provider','instrument','start','end','batch_size','operation_id'}:
        raise ValueError('CAPTURE_REQUEST')
    if not isinstance(payload['operation_id'],str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',payload['operation_id']):
        raise ValueError('CAPTURE_OPERATION')
    source=payload['provider']
    if source not in catalog[2] or catalog[2][source][0] not in ('TUSHARE_DAILY','AKSHARE_DAILY','BAOSTOCK_DAILY','SINA_DAILY','EASTMONEY_DAILY','XUEQIU_DAILY'):
        raise ValueError('CAPTURE_PROVIDER')
    detail=manager.detail(source)
    adapter=catalog[0]._entries[source].provider
    if (not detail['registered'] or not manager.allowed(source) or
            detail['configuration']['credential_ref']!=getattr(adapter,'credential_ref',None)):
        raise PermissionError('CAPTURE_PROVIDER_DISABLED')
    if payload['instrument'] not in adapter.instruments:
        raise ValueError('CAPTURE_IDENTITY_UNKNOWN')
    request=DataRequest('daily',(payload['instrument'],),payload['start'],payload['end'],
                        batch_size=payload['batch_size'])
    if (datetime.fromisoformat(request.end)-datetime.fromisoformat(request.start)).days>36600:
        raise ValueError('CAPTURE_RANGE')
    manager.require_batch(source,request.batch_size)
    catalog[0].require(source,'daily','1d','read')
    for use in ('read_local','retain_local'):
        catalog[1].require(source,'daily',use)
    if catalog[0]._entries[source].authorization.raw_retention_allowed is not True:
        raise PermissionError('CAPTURE_RETENTION_NOT_AUTHORIZED')
    return request


def capture_binding(payload,catalog,manager):
    adapter=catalog[0]._entries[payload['provider']].provider
    auth=catalog[0]._entries[payload['provider']].authorization
    return hashed([VERSION,payload,adapter.instruments[payload['instrument']],asdict(auth),
                   manager.detail(payload['provider'])['revision']])


def capture(payload,catalog,manager,workspace,context):
    request=validate_capture(payload,catalog,manager)
    source=payload['provider']
    adapter=catalog[0]._entries[source].provider
    auth=catalog[0]._entries[source].authorization
    binding=capture_binding(payload,catalog,manager)
    root=_private_dir(workspace)
    name=hashed([VERSION,source,payload['operation_id']])
    stage=root/(name+'.partial.sqlite')
    final=root/(name+'.sqlite')
    def check():
        context.cancellation_token.raise_if_cancelled()
        context.check_lease()
        validate_capture(payload,catalog,manager)
        if capture_binding(payload,catalog,manager)!=binding:
            raise ValueError('CAPTURE_BINDING_CHANGED')
        return False
    with _lock(root/(name+'.lock')):
        if final.exists():
            if final.is_symlink() or not stat.S_ISREG(final.stat().st_mode):
                raise ValueError('CAPTURE_FILE_INVALID')
            with closing(sqlite3.connect(final.as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
                row=db.execute('SELECT binding,summary FROM capture_meta').fetchone()
                if not row or row[0]!=binding:raise ValueError('CAPTURE_BINDING_CHANGED')
                result=json.loads(row[1])
                result['snapshot_sha256']=_file_hash(final)
                return result
        if stage.exists() and not stage.is_symlink() and not (stage.stat().st_mode & 0o200):
            with closing(sqlite3.connect(stage.as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
                row=db.execute('SELECT binding,done,summary FROM capture_meta').fetchone()
                if not row or row[0]!=binding or not row[1] or not row[2]:raise ValueError('CAPTURE_RECOVERY_INVALID')
                summary=json.loads(row[2])
            check()
            with context.before_commit():
                os.link(stage,final)
                stage.unlink()
            summary['snapshot_sha256']=_file_hash(final)
            return summary
        fd=os.open(stage,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
        try:
            info=os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_nlink!=1 or stat.S_IMODE(info.st_mode)&0o077:
                raise PermissionError('CAPTURE_FILE_PRIVATE')
        finally:os.close(fd)
        with closing(sqlite3.connect(stage)) as db:
            db.executescript("""
              CREATE TABLE IF NOT EXISTS capture_meta(binding TEXT NOT NULL, cursor TEXT, done INTEGER NOT NULL, summary TEXT);
              CREATE TABLE IF NOT EXISTS bars(id INTEGER PRIMARY KEY, instrument_id TEXT NOT NULL,
                trade_date TEXT NOT NULL, open TEXT, high TEXT, low TEXT, close TEXT, volume TEXT,
                turnover TEXT, response_sha256 TEXT NOT NULL, response_hash_kind TEXT, source_volume_unit TEXT,
                source_turnover_unit TEXT, source_price_unit TEXT, price_basis TEXT,
                upstream_source TEXT, source_independence TEXT, UNIQUE(instrument_id,trade_date));
              CREATE TABLE IF NOT EXISTS capture_scope(payload TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS capture_pages(sequence INTEGER PRIMARY KEY, response_hashes TEXT NOT NULL,
                content_hash TEXT NOT NULL, rows_count INTEGER NOT NULL, captured_at TEXT NOT NULL);
            """)
            row=db.execute('SELECT binding,cursor,done FROM capture_meta').fetchone()
            if row and row[0]!=binding:raise ValueError('CAPTURE_BINDING_CHANGED')
            if not row:
                db.execute('INSERT INTO capture_meta VALUES(?,NULL,0,NULL)',(binding,))
                db.execute('INSERT INTO capture_scope VALUES(?)',(canonical(payload),))
                db.commit()
            cursor,done=(row[1],bool(row[2])) if row else (None,False)
            access=ProviderAccess(catalog[0],catalog[1],enabled=manager.allowed,max_pages=1)
            while not done:
                check()
                page=next(access.batches(source,replace(request,cursor=cursor),cancelled=check),None)
                if page is None:raise ValueError('CAPTURE_EMPTY_PAGE')
                rows=list(page.records)
                next_cursor=page.next_cursor
                if next_cursor is not None and next_cursor==cursor:raise ValueError('CAPTURE_CURSOR')
                with context.before_checkpoint():
                    for r in rows:
                        db.execute('INSERT INTO bars(instrument_id,trade_date,open,high,low,close,volume,turnover,response_sha256,response_hash_kind,source_volume_unit,source_turnover_unit,source_price_unit,price_basis,upstream_source,source_independence) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                            tuple(r.get(k) for k in ('instrument_id','trade_date','open','high','low','close','volume','turnover','response_sha256','response_hash_kind','source_volume_unit','source_turnover_unit','source_price_unit','price_basis','upstream_source','source_independence')))
                    seq=db.execute('SELECT count(*) FROM capture_pages').fetchone()[0]+1
                    db.execute('INSERT INTO capture_pages VALUES(?,?,?,?,?)',(seq,canonical(sorted({r['response_sha256'] for r in rows})),
                               hashed(rows),len(rows),datetime.now(timezone.utc).isoformat()))
                    db.execute('UPDATE capture_meta SET cursor=?,done=?',(next_cursor,int(next_cursor is None)))
                    db.commit()
                cursor,done=next_cursor,next_cursor is None
                context.progress_reporter(dict(phase='capture',pages=seq))
            check()
            count=db.execute('SELECT count(*) FROM bars').fetchone()[0]
            if not count:raise ValueError('CAPTURE_NO_RECORDS')
            if count>100000:raise ValueError('CAPTURE_RECORD_LIMIT')
            summary=dict(operation_id=payload['operation_id'],provider=source,records=count,
                         pages=db.execute('SELECT count(*) FROM capture_pages').fetchone()[0],
                         source_version='LOCAL_CAPTURE',independence='NOT_VERIFIED',source_completeness='NOT_VERIFIED',
                         field_semantics='SOURCE_NATIVE_UNVERIFIED',standard_published=False)
            with context.before_commit():
                db.execute('UPDATE capture_meta SET summary=?',(canonical(summary),))
                db.commit()
            os.chmod(stage,0o400)
            fd=os.open(stage,os.O_RDONLY|os.O_NOFOLLOW)
            try:os.fsync(fd)
            finally:os.close(fd)
            # Link only the closed, read-only snapshot. No overwrite or update of a prior capture.
            os.link(stage,final)
            stage.unlink()
            dfd=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
            try:os.fsync(dfd)
            finally:os.close(dfd)
            summary['snapshot_sha256']=_file_hash(final)
            return summary


class ReferenceCaptureHandler:
    def __init__(self,catalog,manager,workspace):
        self.catalog,self.manager,self.workspace=catalog,manager,workspace

    def execute(self,request,context):
        try:
            return ExecutionResult('succeeded',capture(request,self.catalog,self.manager,self.workspace,context))
        except TaskCancelled:
            return ExecutionResult('cancelled',code='TASK_CANCELLED')
        except PermissionError:
            return ExecutionResult('failed',code='CAPTURE_NOT_AUTHORIZED',retryable=False)
        except (ValueError,sqlite3.IntegrityError):
            return ExecutionResult('failed',code='CAPTURE_INVALID',retryable=False)
        except (RuntimeError,OSError) as exc:
            from .tushare_daily import RemoteRateLimited
            if isinstance(exc,RemoteRateLimited):
                return ExecutionResult('failed',code='CAPTURE_RATE_LIMITED',retryable=True)
            return ExecutionResult('failed',code='CAPTURE_UNAVAILABLE',retryable=True)


def _file_hash(path):
    digest=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):digest.update(chunk)
    return digest.hexdigest()


def export_reference(catalog,manager,workspace,provider,operation_id,symbol,source_id):
    """Create a private comparison payload. Signing its evidence is a separate step."""
    if not re.fullmatch(r'(sh|sz|bj)[0-9]{6}',symbol) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',operation_id):
        raise ValueError('CAPTURE_EXPORT_SCOPE')
    if not isinstance(source_id,str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,80}',source_id):
        raise ValueError('CAPTURE_EXPORT_SCOPE')
    catalog[1].require(provider,'daily','derive')
    catalog[1].require(provider,'daily','retain_local')
    catalog[0].require(provider,'daily','1d','read')
    if not manager.allowed(provider):raise PermissionError('CAPTURE_PROVIDER_DISABLED')
    root=_private_dir(Path(workspace)/'captures')
    path=root/(hashed([VERSION,provider,operation_id])+'.sqlite')
    info=path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or stat.S_IMODE(info.st_mode)&0o377:
        raise PermissionError('CAPTURE_FILE_PRIVATE')
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
        scope=json.loads(db.execute('SELECT payload FROM capture_scope').fetchone()[0])
        validate_capture(scope,catalog,manager)
        if scope['provider']!=provider or scope['operation_id']!=operation_id:
            raise ValueError('CAPTURE_EXPORT_SCOPE')
        binding,done,summary=db.execute('SELECT binding,done,summary FROM capture_meta').fetchone()
        if binding!=capture_binding(scope,catalog,manager):raise ValueError('CAPTURE_BINDING_CHANGED')
        if not done or not summary:raise ValueError('CAPTURE_INCOMPLETE')
        rows=[dict(date=d,open=o,high=h,low=l,close=c,volume=v,turnover=t,response_sha256=rh,response_hash_kind=rhk,source_volume_unit=vu,source_turnover_unit=tu,source_price_unit=pu,source_price_basis=pb,upstream_source=upstream,source_independence=independence)
              for d,o,h,l,c,v,t,rh,rhk,vu,tu,pu,pb,upstream,independence in db.execute('SELECT trade_date,open,high,low,close,volume,turnover,response_sha256,response_hash_kind,source_volume_unit,source_turnover_unit,source_price_unit,price_basis,upstream_source,source_independence FROM bars ORDER BY trade_date')]
    # A symbol label is a candidate until separately verified by signed identity evidence.
    payload=canonical(dict(symbol=symbol,source_id=source_id,price_basis='RAW',rows=rows)).encode()
    if len(payload)>16*1024*1024:raise ValueError('CAPTURE_EXPORT_LIMIT')
    return payload


class ReferenceComparisonHandler:
    """Compare a captured payload only after independently signed evidence is installed."""
    def __init__(self,catalog,manager,workspace,config):
        self.catalog,self.manager,self.workspace,self.config=catalog,manager,workspace,config

    def execute(self,request,context):
        from . import anomaly_governance as gov
        from .evidence_registry import Scope, load_local_evidence
        try:
            if (not isinstance(request,dict) or set(request)!={'provider','operation_id','symbol','source_id','binding'}
                    or request['binding']!=hashed(self.config)):
                raise ValueError('COMPARISON_CONFIG_CHANGED')
            context.cancellation_token.raise_if_cancelled()
            context.check_lease()
            cfg=self.config
            raw=external_root(cfg['raw_root'])
            store=external_root(cfg['store'])
            if store.is_relative_to(raw) or raw.is_relative_to(store):
                raise ValueError('COMPARISON_OUTPUT_OVERLAP')
            data=export_reference(self.catalog,self.manager,self.workspace,request['provider'],
                                  request['operation_id'],request['symbol'],request['source_id'])
            registry,sources,_=load_local_evidence(cfg['bundle'],cfg['policy'],cfg['evidence_root'])
            scope=Scope(request['provider'],'daily',cfg['source_version'])
            report=gov.compare_reference(raw,cfg['raw_version'],request['symbol'],data,scope,
                                         request['source_id'],registry,sources)
            context.cancellation_token.raise_if_cancelled()
            context.check_lease()
            for use in ('read_local','retain_local','derive'):
                self.catalog[1].require(request['provider'],'daily',use)
            if not self.manager.allowed(request['provider']):raise PermissionError('CAPTURE_PROVIDER_DISABLED')
            with context.before_commit():
                identifier=gov.save_comparison(store,report)
            return ExecutionResult('succeeded',dict(id=identifier,records=len(report['results']),
                publication='BLOCKED'))
        except TaskCancelled:
            return ExecutionResult('cancelled',code='TASK_CANCELLED')
        except PermissionError:
            return ExecutionResult('failed',code='COMPARISON_NOT_AUTHORIZED',retryable=False)
        except (ValueError,KeyError):
            return ExecutionResult('failed',code='COMPARISON_INVALID',retryable=False)
        except (OSError,RuntimeError):
            return ExecutionResult('failed',code='COMPARISON_UNAVAILABLE',retryable=True)


class ReferenceScheduler:
    """Opt-in daily capture schedules on the existing durable task queue."""
    def __init__(self,queue,catalog,manager,comparison=None):
        self.queue,self.catalog,self.manager=queue,catalog,manager
        self.comparison=comparison
        with closing(queue._db()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS reference_schedules(
                id TEXT PRIMARY KEY, config TEXT NOT NULL, due TEXT NOT NULL, enabled INTEGER NOT NULL)""")

    def set_daily(self,provider,instrument,hhmm,zone,lookback,*,symbol=None,source_id=None):
        from .data_operations import next_daily, stamp
        from datetime import datetime, timezone
        if not isinstance(hhmm,str) or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',hhmm):
            raise ValueError('CAPTURE_SCHEDULE_TIME')
        if type(lookback) is not int or not 1<=lookback<=366:
            raise ValueError('CAPTURE_SCHEDULE_RANGE')
        today=datetime.now(timezone.utc).date().isoformat()
        validate_capture(dict(provider=provider,instrument=instrument,start=today,end=today,
                              batch_size=300,operation_id='schedule-check'),self.catalog,self.manager)
        if (symbol is None)!=(source_id is None):raise ValueError('CAPTURE_SCHEDULE_COMPARISON')
        if symbol is not None and (self.comparison is None or not re.fullmatch(r'(sh|sz|bj)[0-9]{6}',symbol)
                or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,80}',source_id)):
            raise ValueError('CAPTURE_SCHEDULE_COMPARISON')
        config=dict(provider=provider,instrument=instrument,time=hhmm,zone=zone,lookback=lookback,
                    symbol=symbol,source_id=source_id,comparison_binding=hashed(self.comparison) if symbol else None)
        due=stamp(next_daily(datetime.now(timezone.utc),hhmm,zone))
        ident=hashed([provider,instrument])
        with closing(self.queue._db()) as db, db:
            db.execute('INSERT OR REPLACE INTO reference_schedules VALUES(?,?,?,1)',(ident,canonical(config),due))
        return dict(id=ident,due=due)

    def disable(self,ident):
        with closing(self.queue._db()) as db, db:
            db.execute('UPDATE reference_schedules SET enabled=0 WHERE id=?',(ident,))

    def tick(self,now=None):
        from datetime import datetime, timezone, timedelta
        from zoneinfo import ZoneInfo
        from .data_operations import next_daily,stamp
        now=now or datetime.now(timezone.utc)
        with closing(self.queue._db()) as db:
            due=[dict(r) for r in db.execute('SELECT * FROM reference_schedules WHERE enabled=1 AND due<=?',(stamp(now),))]
        for row in due:
            config=json.loads(row['config'])
            due_at=datetime.fromisoformat(row['due'].replace('Z','+00:00'))
            day=due_at.astimezone(ZoneInfo(config['zone'])).date()-timedelta(days=1)
            op='scheduled-'+hashed([row['id'],row['due']])[:48]
            payload=dict(provider=config['provider'],instrument=config['instrument'],
                start=(day-timedelta(days=config['lookback']-1)).isoformat(),end=day.isoformat(),
                batch_size=300,operation_id=op)
            try:validate_capture(payload,self.catalog,self.manager)
            except (PermissionError,ValueError,KeyError):continue
            def guard(db):
                current=db.execute('SELECT config,due,enabled FROM reference_schedules WHERE id=?',(row['id'],)).fetchone()
                if not current or tuple(current)!=(row['config'],row['due'],1):raise ValueError('CAPTURE_SCHEDULE_CHANGED')
            try:
                health,_=self.queue.enqueue('REFERENCE_HEALTH',dict(provider=config['provider'],
                    instrument=config['instrument'],date=day.isoformat()),'health-'+op,guard=guard)
                task,_=self.queue.enqueue('REFERENCE_CAPTURE',payload,op,depends_on=health['task_id'],guard=guard)
                if config.get('symbol'):
                    comparison=dict(provider=config['provider'],operation_id=op,symbol=config['symbol'],
                        source_id=config['source_id'],binding=config['comparison_binding'])
                    self.queue.enqueue('REFERENCE_COMPARE',comparison,'compare-'+hashed(comparison),
                                       depends_on=task['task_id'],guard=guard)
            except ValueError as exc:
                if str(exc)=='CAPTURE_SCHEDULE_CHANGED':continue
                raise
            following=stamp(next_daily(now,config['time'],config['zone']))
            with closing(self.queue._db()) as db, db:
                db.execute('UPDATE reference_schedules SET due=? WHERE id=? AND due=? AND enabled=1',
                           (following,row['id'],row['due']))


class ReferenceHealthHandler:
    """Explicit bounded remote probe. No market values are retained."""
    def __init__(self,catalog,manager):
        self.catalog,self.manager=catalog,manager

    def execute(self,request,context):
        try:
            if not isinstance(request,dict) or set(request)!={'provider','instrument','date'}:
                raise ValueError('HEALTH_SCOPE')
            source=request['provider']
            if source not in self.catalog[2] or self.catalog[2][source][0] not in ('TUSHARE_DAILY','AKSHARE_DAILY','BAOSTOCK_DAILY','SINA_DAILY','EASTMONEY_DAILY','XUEQIU_DAILY'):
                raise ValueError('HEALTH_SCOPE')
            detail=self.manager.detail(source)
            adapter=self.catalog[0]._entries[source].provider
            if (not detail['registered'] or not self.manager.allowed(source)
                    or detail['configuration']['credential_ref']!=getattr(adapter,'credential_ref',None)):
                raise PermissionError('HEALTH_DISABLED')
            self.catalog[1].require(source,'daily','read_local')
            context.cancellation_token.raise_if_cancelled()
            context.check_lease()
            req=DataRequest('daily',(request['instrument'],),request['date'],request['date'],batch_size=2)
            page=next(ProviderAccess(self.catalog[0],self.catalog[1],enabled=self.manager.allowed,
                max_pages=1).batches(source,req,cancelled=context.cancellation_token.cancelled),None)
            context.cancellation_token.raise_if_cancelled()
            return ExecutionResult('succeeded',dict(provider=source,status='REACHABLE',
                records=0 if page is None else len(page.records),financial_semantics='NOT_VERIFIED'))
        except TaskCancelled:
            return ExecutionResult('cancelled',code='TASK_CANCELLED')
        except PermissionError:
            return ExecutionResult('failed',code='HEALTH_NOT_AUTHORIZED',retryable=False)
        except ValueError:
            return ExecutionResult('failed',code='HEALTH_INVALID',retryable=False)
        except (RuntimeError,OSError):
            return ExecutionResult('failed',code='HEALTH_UNAVAILABLE',retryable=True)
