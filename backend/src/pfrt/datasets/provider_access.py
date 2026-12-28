"""Scoped usage evidence and bounded local Provider access."""
from dataclasses import dataclass
from datetime import datetime, timezone
import re
import math
import os
import stat
import threading
import time

USES=frozenset(('read_local','retain_local','derive','display_local','cloud_sync','ai_process'))
HEX=re.compile(r'[a-f0-9]{64}')


@dataclass(frozen=True)
class UsageEvidence:
    provider: str
    dataset: str
    use: str
    evidence_sha256: str
    approved_by: str
    status: str
    expires_at: str|None=None

    def permits(self, provider, dataset, use, now):
        if (self.provider,self.dataset,self.use)!=(provider,dataset,use) or use not in USES:
            return False
        if self.status!='APPROVED' or not HEX.fullmatch(self.evidence_sha256 or '') or not self.approved_by:
            return False
        if self.expires_at is None:return True
        try:
            expiry=datetime.fromisoformat(self.expires_at.replace('Z','+00:00'))
            return expiry.tzinfo is not None and now<expiry
        except (ValueError,TypeError):return False


class UsagePolicy:
    """Operator-managed snapshot. Missing, conflicting or revoked evidence denies use."""
    def __init__(self, evidence=()):
        self._entries=tuple(evidence)
        for item in self._entries:
            if not isinstance(item,UsageEvidence) or item.use not in USES:
                raise ValueError('USAGE_EVIDENCE')

    def allowed(self,provider,dataset,use,now=None):
        if use not in USES:return False
        matches=[e for e in self._entries if (e.provider,e.dataset,e.use)==(provider,dataset,use)]
        return len(matches)==1 and matches[0].permits(provider,dataset,use,now or datetime.now(timezone.utc))

    def require(self,provider,dataset,use):
        if not self.allowed(provider,dataset,use):raise PermissionError('USAGE_NOT_AUTHORIZED')


class ProviderAccess:
    """Bounded, cooperative access to the existing registry. Logs contain metadata only."""
    def __init__(self,registry,policy,*,min_interval=0.0,max_pages=1000,log=lambda event:None,enabled=lambda source:True):
        if min_interval<0 or type(max_pages) is not int or max_pages<1:raise ValueError('ACCESS_LIMIT')
        self.registry=registry;self.policy=policy;self.interval=min_interval;self.max_pages=max_pages
        self.log=log;self.enabled=enabled;self._lock=threading.Lock();self._next=0.0

    def batches(self,source,request,*,cancelled=lambda:False):
        if not self.enabled(source):raise PermissionError('PROVIDER_DISABLED')
        guard=getattr(self.registry,'management_guard',None)
        if guard:guard(source,request.batch_size)
        self.policy.require(source,request.dataset,'read_local')
        iterator=iter(self.registry.fetch_batches(source,request,cancelled=cancelled))
        for _ in range(self.max_pages):
            if guard:guard(source,request.batch_size)
            with self._lock:
                while time.monotonic()<self._next:
                    if cancelled():raise RuntimeError('PROVIDER_CANCELLED')
                    time.sleep(min(.05,max(0,self._next-time.monotonic())))
                self._next=time.monotonic()+self.interval
            if cancelled():raise RuntimeError('PROVIDER_CANCELLED')
            if not self.enabled(source):raise PermissionError('PROVIDER_DISABLED')
            self.policy.require(source,request.dataset,'read_local')
            try:batch=next(iterator)
            except StopIteration:return
            if not self.enabled(source):raise PermissionError('PROVIDER_DISABLED')
            self.log({'provider':source,'dataset':request.dataset,'records':len(batch.records),'event':'PAGE_READ'})
            yield batch
            if batch.next_cursor is None:return
        raise RuntimeError('PROVIDER_PAGE_LIMIT')


def _read_private_provider_config(path):
    """Read a private operator config without following links or accepting group access."""
    import json
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        info=os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid()
                or stat.S_IMODE(info.st_mode)&0o077 or info.st_size>1024*1024):
            raise PermissionError('PRIVATE_PROVIDER_CONFIG_REQUIRED')
        with os.fdopen(fd,'r',encoding='utf-8') as stream:
            fd=None
            return json.load(stream)
    finally:
        if fd is not None:os.close(fd)


def load_local_providers(path, *, credentials=None):
    """Load trusted operator config; secrets are resolved separately by alias at runtime."""
    from .local_tabular import CsvProvider, SqliteProvider
    from .official_calendar_provider import OfficialCalendarPlanProvider
    from .provider import Authorization
    from .provider_management import CredentialReferences
    from .registry import ProviderRegistry
    config=_read_private_provider_config(path)
    if not isinstance(config,dict) or set(config)!={'providers','usage_evidence'}:
        raise ValueError('PROVIDER_CONFIG')
    if not isinstance(config['providers'],list) or not isinstance(config['usage_evidence'],list):
        raise ValueError('PROVIDER_CONFIG')
    policy=UsagePolicy(UsageEvidence(**entry) for entry in config['usage_evidence'])
    registry=ProviderRegistry(synthetic=False)
    entries={}
    credentials=credentials or CredentialReferences()
    for entry in config['providers']:
        if not isinstance(entry,dict) or entry.get('type') not in ('CSV','SQLITE','EXCHANGE_CALENDAR_PLAN','TUSHARE_DAILY','AKSHARE_DAILY','BAOSTOCK_DAILY','SINA_DAILY','EASTMONEY_DAILY','XUEQIU_DAILY'):
            raise ValueError('PROVIDER_CONFIG')
        expected={'type','authorization','capabilities'}
        if entry['type'] in ('CSV','SQLITE'):expected.add('path')
        if entry['type']=='TUSHARE_DAILY':expected.update(('credential_ref','instruments','requests_per_minute'))\n        if entry['type'] in ('AKSHARE_DAILY','BAOSTOCK_DAILY','SINA_DAILY','EASTMONEY_DAILY'):expected.update(('instruments','requests_per_minute'))\n        if entry['type']=='XUEQIU_DAILY':expected.update(('credential_ref','instruments','requests_per_minute'))
        if set(entry)!=expected:raise ValueError('PROVIDER_CONFIG')
        auth=dict(entry['authorization'])
        if not isinstance(auth.get('datasets'),list) or auth.get('synthetic',False) is not False:
            raise ValueError('PROVIDER_AUTH')
        auth['datasets']=tuple(auth['datasets'])
        authorization=Authorization(**auth)
        capabilities=frozenset(tuple(pair) for pair in entry['capabilities'])
        if len(capabilities)!=1:raise ValueError('PROVIDER_SOURCE_SCOPE')
        dataset,frequency=next(iter(capabilities))
        if entry['type']=='TUSHARE_DAILY':
            from .tushare_daily import TushareDailyProvider
            if (dataset,frequency)!=('daily','1d'):raise ValueError('PROVIDER_SOURCE_SCOPE')
            provider=TushareDailyProvider(authorization,entry['credential_ref'],entry['instruments'],
                credentials=credentials,requests_per_minute=entry['requests_per_minute'])
        elif entry['type'] in ('AKSHARE_DAILY','BAOSTOCK_DAILY','SINA_DAILY','EASTMONEY_DAILY','XUEQIU_DAILY'):
            from .multi_source_providers import (AKShareDailyProvider, BaoStockDailyProvider,
                SinaDailyProvider, EastmoneyDailyProvider, XueqiuDailyProvider)
            if (dataset,frequency)!=('daily','1d'):raise ValueError('PROVIDER_SOURCE_SCOPE')
            adapter_types={'AKSHARE_DAILY':AKShareDailyProvider,'BAOSTOCK_DAILY':BaoStockDailyProvider,
                'SINA_DAILY':SinaDailyProvider,'EASTMONEY_DAILY':EastmoneyDailyProvider}
            if entry['type']=='XUEQIU_DAILY':
                provider=XueqiuDailyProvider(authorization,entry['instruments'],entry['credential_ref'],
                    credentials=credentials,requests_per_minute=entry['requests_per_minute'])
            else:
                provider=adapter_types[entry['type']](authorization,entry['instruments'],
                    requests_per_minute=entry['requests_per_minute'])
        elif entry['type']=='EXCHANGE_CALENDAR_PLAN':
            if (dataset,frequency)!=('calendar_plan','1d'):raise ValueError('PROVIDER_SOURCE_SCOPE')
            provider=OfficialCalendarPlanProvider(authorization)
        else:
            cls={'CSV':CsvProvider,'SQLITE':SqliteProvider}[entry['type']]
            provider=cls(entry['path'],authorization,dataset,frequency)
        registry.register(provider,capabilities=capabilities,purposes={'read'})
        entries[authorization.provider_id]=(entry['type'],capabilities)
    return registry,policy,entries


def describe_providers(registry,policy,entries):
    result=[]
    for source,(kind,capabilities) in sorted(entries.items()):
        scopes=[]
        for dataset,frequency in sorted(capabilities):
            grant=None
            try:
                grant=registry.require(source,dataset,frequency,'read')
                ready=policy.allowed(source,dataset,'read_local')
            except PermissionError:ready=False
            scopes.append({'dataset':dataset,'frequency':frequency,'read_ready':ready,
                           'stable_cursor':getattr(registry._entries[source].provider,'stable_cursor',False) is True,
                           'ingest_ready':ready and grant is not None and grant.raw_retention_allowed is True and policy.allowed(source,dataset,'retain_local')
                           and callable(getattr(registry._entries[source].provider,'verify_complete',None))
                           and callable(getattr(registry._entries[source].provider,'source_fingerprint',None)),
                           'uses':{use:ready and policy.allowed(source,dataset,use) for use in sorted(USES)}})
        result.append({'id':source,'type':kind,'capabilities':scopes,
                       'health':'CONFIGURED' if registry.health(source) and any(s['read_ready'] for s in scopes) else 'BLOCKED'})
    return result


def check_provider(catalog,source,enabled=lambda source:True):
    registry,policy,entries=catalog
    if source not in entries:raise KeyError('PROVIDER_NOT_FOUND')
    if not enabled(source):raise PermissionError('PROVIDER_DISABLED')
    _,capabilities=entries[source]
    for dataset,frequency in capabilities:
        registry.require(source,dataset,frequency,'read')
        policy.require(source,dataset,'read_local')
    provider=registry._entries[source].provider
    try:
        provider.check()
        if entries[source][0]=='TUSHARE_DAILY':
            pass  # check() verifies configuration only; no implicit network access.
        elif entries[source][0]=='SQLITE':
            from contextlib import closing
            import sqlite3
            from .local_tabular import validate_table
            from pathlib import Path
            if any(Path(str(provider.path)+suffix).exists() for suffix in ('-wal','-journal')):raise ValueError('SOURCE_ACTIVE_JOURNAL')
            with closing(sqlite3.connect(provider.path.as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
                validate_table(db)
        elif entries[source][0] not in ('EXCHANGE_CALENDAR_PLAN','TUSHARE_DAILY','AKSHARE_DAILY','BAOSTOCK_DAILY','SINA_DAILY','EASTMONEY_DAILY','XUEQIU_DAILY'):
            import csv
            with os.fdopen(os.open(provider.path,os.O_RDONLY|os.O_NOFOLLOW),encoding='utf-8-sig',newline='') as f:
                fields=next(csv.reader(f),[])
            if not {'trade_date','instrument_id'}<=set(fields):raise ValueError('SOURCE_SCHEMA')
        provider.check()
    except Exception:
        return {'id':source,'status':'UNAVAILABLE'}
    if not enabled(source):raise PermissionError('PROVIDER_DISABLED')
    for dataset,frequency in capabilities:
        registry.require(source,dataset,frequency,'read')
        policy.require(source,dataset,'read_local')
    return {'id':source,'status':'CONFIGURED' if entries[source][0] in ('TUSHARE_DAILY','AKSHARE_DAILY','BAOSTOCK_DAILY','SINA_DAILY','EASTMONEY_DAILY','XUEQIU_DAILY') else 'AVAILABLE'}


def preview_page(catalog,source,request,*,enabled=lambda source:True):
    """Read one explicitly display-authorized page. Never publishes or retains it."""
    registry,policy,entries=catalog
    if source not in entries:raise KeyError('PROVIDER_NOT_FOUND')
    policy.require(source,request.dataset,'display_local')
    registry.require(source,request.dataset,request.frequency,'read')
    pages=ProviderAccess(registry,policy,max_pages=1,enabled=enabled).batches(source,request)
    try:
        batch=next(pages,None)
        if batch is None:return dict(records=[],next_cursor=None,source=source)
        for row in batch.records:
            if len(row)>100 or any(not isinstance(k,str) or len(k)>80 or
                   not (v is None or type(v) in (str,int,float,bool)) or
                   isinstance(v,str) and len(v)>4096 or
                   type(v) is float and not math.isfinite(v) for k,v in row.items()):
                raise ValueError('PROVIDER_PREVIEW_SHAPE')
        import json
        result=dict(records=list(batch.records),next_cursor=batch.next_cursor,source=source)
        if len(json.dumps(result,ensure_ascii=False,allow_nan=False).encode('utf-8'))>1024*1024:
            raise ValueError('PROVIDER_PREVIEW_LIMIT')
        if not enabled(source):raise PermissionError('PROVIDER_DISABLED')
        policy.require(source,request.dataset,'display_local')
        policy.require(source,request.dataset,'read_local')
        registry.require(source,request.dataset,request.frequency,'read')
        return result
    finally:pages.close()


def audit_preview(path,source,dataset,status,count=0,*,operation='DISPLAY_PREVIEW'):
    """Persist metadata-only access evidence before returning a preview."""
    import sqlite3
    import os,stat
    from contextlib import closing
    fd=os.open(path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):raise ValueError('AUDIT_NOT_REGULAR')
        os.fchmod(fd,0o600)
    finally:os.close(fd)
    stamp=datetime.now(timezone.utc).isoformat()
    with closing(sqlite3.connect(path)) as db,db:
        db.execute('CREATE TABLE IF NOT EXISTS provider_access_events(at TEXT,provider TEXT,dataset TEXT,operation TEXT,status TEXT,records INTEGER)')
        db.execute('INSERT INTO provider_access_events VALUES(?,?,?,?,?,?)',
                   (stamp,source,dataset,operation,status,count))


def provider_enabled(path,source):
    """Local operator switch; absence never grants a usage permission."""
    import sqlite3
    from contextlib import closing
    from pathlib import Path
    if not Path(path).exists():return True
    with closing(sqlite3.connect(path)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='provider_settings'").fetchone():
            return True
        row=db.execute('SELECT enabled FROM provider_settings WHERE provider=?',(source,)).fetchone()
        return bool(row[0]) if row else True


def set_provider_enabled(path,source,enabled):
    import sqlite3
    from contextlib import closing
    if type(enabled) is not bool:raise ValueError('PROVIDER_SETTING')
    audit_preview(path,source,'SETTINGS','CHANGE_REQUESTED',operation='SET_ENABLED')
    with closing(sqlite3.connect(path)) as db,db:
        db.execute('CREATE TABLE IF NOT EXISTS provider_settings(provider TEXT PRIMARY KEY,enabled INTEGER NOT NULL)')
        db.execute('INSERT OR REPLACE INTO provider_settings VALUES(?,?)',(source,int(enabled)))
        db.execute('INSERT INTO provider_access_events VALUES(?,?,?,?,?,?)',
                   (datetime.now(timezone.utc).isoformat(),source,'SETTINGS','SET_ENABLED',
                    'ENABLED' if enabled else 'DISABLED',0))


def provider_diagnostics(catalog, source, enabled=lambda source: True):
    """Bounded local health probe with separate capability and permission results.

    A successful probe does not establish completeness or financial semantics.
    The existing check enforces read authorization before opening a source.
    """
    registry, policy, entries = catalog
    if source not in entries:
        raise KeyError('PROVIDER_NOT_FOUND')
    if not enabled(source):
        raise PermissionError('PROVIDER_DISABLED')
    result = check_provider(catalog, source, enabled=enabled)
    if not enabled(source):
        raise PermissionError('PROVIDER_DISABLED')
    _, capabilities = entries[source]
    provider = registry._entries[source].provider
    rows = []
    for dataset, frequency in sorted(capabilities):
        grant = registry.require(source, dataset, frequency, 'read')
        policy.require(source, dataset, 'read_local')
        retain = policy.allowed(source, dataset, 'retain_local') and grant.raw_retention_allowed is True
        fingerprint = callable(getattr(provider, 'source_fingerprint', None))
        complete = callable(getattr(provider, 'verify_complete', None))
        rows.append(dict(dataset=dataset, frequency=frequency,
            read_authorized=True, retain_authorized=retain,
            source_fingerprint_supported=fingerprint, completeness_supported=complete,
            resumable=getattr(provider, 'stable_cursor', False) is True,
            raw_ingest_ready=result['status'] == 'AVAILABLE' and retain and fingerprint and complete,
            financial_semantics='NOT VERIFIED'))
    return result | dict(capabilities=rows, probe_scope='SOURCE_ACCESS_ONLY',
                         completeness_verified=False)
