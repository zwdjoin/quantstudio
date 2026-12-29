"""Persistent metadata for operator-configured providers. Never stores source contents."""
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import os
import re
import sqlite3
import stat
from urllib.parse import urlsplit

ALIAS = re.compile(r'[A-Za-z][A-Za-z0-9_-]{0,63}\Z')
IDENT = re.compile(r'[A-Za-z0-9_.:-]{1,80}\Z')


def stamp():
    return datetime.now(timezone.utc).isoformat()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def fingerprint(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


class CredentialReferences:
    """Resolve private local files or environment aliases on each use."""
    def __init__(self, environ=None, directory=None):
        self._environ = os.environ if environ is None else environ
        self._directory = Path(directory) if directory is not None else None

    def _file(self, alias):
        try:
            directory = os.open(self._directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                info = os.fstat(directory)
                if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
                    raise PermissionError('CREDENTIAL_STORE_UNSAFE')
                fd = os.open(alias, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
                with os.fdopen(fd, 'rb') as stream:
                    info = os.fstat(stream.fileno())
                    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                            or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) & 0o177
                            or info.st_size > 8192):
                        raise PermissionError('CREDENTIAL_STORE_UNSAFE')
                    value = stream.read(8193).decode('utf-8').rstrip('\r\n')
                    if not value or len(value.encode()) > 8192:
                        raise PermissionError('CREDENTIAL_REFERENCE_MISSING')
                    return value
            finally:
                os.close(directory)
        except (OSError, UnicodeError):
            raise PermissionError('CREDENTIAL_REFERENCE_UNAVAILABLE') from None

    def resolve(self, alias):
        if not isinstance(alias, str) or not ALIAS.fullmatch(alias):
            raise ValueError('CREDENTIAL_REFERENCE_INVALID')
        if self._directory is not None:
            return self._file(alias)
        value = self._environ.get('QUANTSTUDIO_CREDENTIAL_' + alias)
        if not value:
            raise PermissionError('CREDENTIAL_REFERENCE_MISSING')
        return value

    def status(self, alias):
        if alias is None:
            return 'NOT_REQUIRED'
        try:
            self.resolve(alias)
        except (ValueError, PermissionError):
            return 'MISSING'
        return 'AVAILABLE'


def validate_endpoint(value):
    """Validate operator-supplied metadata only. No network request is made."""
    if not isinstance(value, str) or len(value) > 2048:
        raise ValueError('ENDPOINT_INVALID')
    try:
        url = urlsplit(value)
        port = url.port
    except ValueError:
        raise ValueError('ENDPOINT_INVALID') from None
    if (url.scheme != 'https' or not url.hostname or url.username is not None
            or url.password is not None or url.query or url.fragment or port not in (None, 443)):
        raise ValueError('ENDPOINT_INVALID')
    return value


def validate_settings(settings, *, kind):
    if not isinstance(settings, dict) or set(settings) != {'max_batch_size', 'update_policy', 'credential_ref'}:
        raise ValueError('PROVIDER_CONFIG_INVALID')
    size, policy, ref = settings['max_batch_size'], settings['update_policy'], settings['credential_ref']
    if type(size) is not int or not 1 <= size <= 10000 or policy not in ('manual', 'scheduled'):
        raise ValueError('PROVIDER_CONFIG_INVALID')
    if ref is not None and (not isinstance(ref, str) or not ALIAS.fullmatch(ref)):
        raise ValueError('CREDENTIAL_REFERENCE_INVALID')
    if kind == 'LOCAL_TDX_DAY' and size != DEFAULTS['max_batch_size']:
        raise ValueError('TDX_BATCH_LIMIT_NOT_APPLICABLE')
    if kind in ('CSV', 'SQLITE', 'EXCHANGE_CALENDAR_PLAN', 'LOCAL_TDX_DAY') and ref is not None:
        raise ValueError('LOCAL_PROVIDER_CREDENTIAL_NOT_REQUIRED')
    return dict(settings)


DEFAULTS = dict(max_batch_size=10000, update_policy='manual', credential_ref=None)


class ProviderManagement:
    """SQLite metadata sidecar; source bindings come only from trusted startup config.

    Remote descriptors are metadata only until a reviewed adapter is installed.
    Changing a binding invalidates the saved registration until explicitly updated.
    """
    def __init__(self, path, catalog=None, *, tdx_source=None, tdx_registry=None, credentials=None,
                 remote_descriptors=None):
        self.path = Path(path)
        self.catalog = catalog
        self.credentials = credentials or CredentialReferences()
        self.tdx_registry = tdx_registry
        self._bindings = {}
        if catalog:
            for source, (kind, capabilities) in catalog[2].items():
                adapter = catalog[0]._entries[source].provider
                location = str(getattr(adapter, 'path', ''))
                if kind == 'TUSHARE_DAILY':
                    location = fingerprint([adapter.credential_ref, adapter.instruments, adapter.interval])
                elif kind in ('AKSHARE_DAILY','BAOSTOCK_DAILY','SINA_DAILY','EASTMONEY_DAILY','XUEQIU_DAILY'):
                    location = fingerprint([getattr(adapter,'credential_ref',None),
                        adapter.instruments, adapter.interval])
                self._bindings[source] = dict(kind=kind, scopes=sorted(capabilities),
                    binding=fingerprint([kind, location, sorted(capabilities)]), adapter=True,
                    credential_ref=getattr(adapter,'credential_ref',None))
        if tdx_source is not None:
            if 'tdx-local' in self._bindings:
                raise ValueError('PROVIDER_ID_DUPLICATE')
            from .local_source_policy import require_raw
            try:
                require_raw(tdx_registry)
                authorized = True
            except (PermissionError, ValueError):
                authorized = False
            self._bindings['tdx-local'] = dict(kind='LOCAL_TDX_DAY', scopes=[('tdx-raw-day','1d')],
                binding=fingerprint(['LOCAL_TDX_DAY', str(Path(tdx_source).absolute())]),
                adapter=True, authorized=authorized, path=Path(tdx_source))
        for source, descriptor in (remote_descriptors or {}).items():
            if not isinstance(source, str) or not IDENT.fullmatch(source) or source in self._bindings:
                raise ValueError('PROVIDER_ID_DUPLICATE')
            if not isinstance(descriptor, dict) or set(descriptor) != {'endpoint'}:
                raise ValueError('REMOTE_DESCRIPTOR_INVALID')
            endpoint = validate_endpoint(descriptor['endpoint'])
            self._bindings[source] = dict(kind='REMOTE_API', scopes=[],
                binding=fingerprint(['REMOTE_API', endpoint]), adapter=False)

    @contextmanager
    def _write(self):
        # Audit metadata only. Do not follow a symlink at the database path.
        fd = os.open(self.path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        try:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) & 0o077):
                raise PermissionError('PROVIDER_AUDIT_LOCATION')
        finally:
            os.close(fd)
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            tables = {r[0] for r in db.execute(
                "SELECT name FROM sqlite_master WHERE type IN ('table','view','trigger') AND name NOT LIKE 'sqlite_%'")}
            if tables - {'pm_versions', 'pm_events', 'provider_settings', 'provider_access_events'}:
                raise PermissionError('PROVIDER_AUDIT_DATABASE_SCOPE')
            db.execute('BEGIN IMMEDIATE')
            try:
                db.execute('CREATE TABLE IF NOT EXISTS pm_versions(provider TEXT, revision INTEGER, config TEXT NOT NULL, binding TEXT NOT NULL, at TEXT NOT NULL, PRIMARY KEY(provider,revision))')
                db.execute('CREATE TABLE IF NOT EXISTS pm_events(id INTEGER PRIMARY KEY, provider TEXT NOT NULL, operation TEXT NOT NULL, revision INTEGER, status TEXT NOT NULL, at TEXT NOT NULL)')
                db.execute('CREATE TABLE IF NOT EXISTS provider_settings(provider TEXT PRIMARY KEY,enabled INTEGER NOT NULL)')
                yield db
                db.commit()
            except BaseException:
                db.rollback()
                raise

    @contextmanager
    def _read(self):
        if not self.path.exists():
            yield None
            return
        fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) & 0o077):
                raise PermissionError('PROVIDER_AUDIT_LOCATION')
        finally:
            os.close(fd)
        with closing(sqlite3.connect(self.path.absolute().as_uri() + '?mode=ro', uri=True)) as db:
            tables = {r[0] for r in db.execute(
                "SELECT name FROM sqlite_master WHERE type IN ('table','view','trigger') AND name NOT LIKE 'sqlite_%'")}
            if tables - {'pm_versions', 'pm_events', 'provider_settings', 'provider_access_events'}:
                raise PermissionError('PROVIDER_AUDIT_DATABASE_SCOPE')
            yield db

    @staticmethod
    def _latest(db, source):
        if db is None or not db.execute("SELECT 1 FROM sqlite_master WHERE name='pm_versions'").fetchone():
            return None
        return db.execute('SELECT revision,config,binding,at FROM pm_versions WHERE provider=? ORDER BY revision DESC LIMIT 1', (source,)).fetchone()

    def _binding(self, source):
        if source not in self._bindings:
            raise KeyError('PROVIDER_NOT_FOUND')
        return self._bindings[source]

    @staticmethod
    def _event(db, source, op, revision, status):
        db.execute('INSERT INTO pm_events(provider,operation,revision,status,at) VALUES(?,?,?,?,?)',
                   (source, op, revision, status, stamp()))

    def register(self, source, settings=None):
        binding = self._binding(source)
        defaults = dict(DEFAULTS, credential_ref=binding.get('credential_ref'))
        config = validate_settings(defaults if settings is None else settings, kind=binding['kind'])
        with self._write() as db:
            if self._latest(db, source):
                raise FileExistsError('PROVIDER_ALREADY_REGISTERED')
            db.execute('INSERT INTO pm_versions VALUES(?,?,?,?,?)',
                       (source, 1, canonical(config), binding['binding'], stamp()))
            if not binding['adapter']:
                db.execute('INSERT INTO provider_settings VALUES(?,0) ON CONFLICT(provider) DO UPDATE SET enabled=0', (source,))
            self._event(db, source, 'REGISTER', 1, 'SUCCESS')
        return self.detail(source)

    def update(self, source, settings, expected_revision):
        binding = self._binding(source)
        config = validate_settings(settings, kind=binding['kind'])
        if binding['adapter'] and config['credential_ref'] != binding.get('credential_ref'):
            raise ValueError('CREDENTIAL_REFERENCE_BOUND_TO_ADAPTER')
        if type(expected_revision) is not int or expected_revision < 1:
            raise ValueError('PROVIDER_REVISION_INVALID')
        with self._write() as db:
            previous = self._latest(db, source)
            if previous is None or previous[0] != expected_revision:
                raise FileExistsError('PROVIDER_REVISION_CONFLICT')
            revision = previous[0] + 1
            db.execute('INSERT INTO pm_versions VALUES(?,?,?,?,?)',
                       (source, revision, canonical(config), binding['binding'], stamp()))
            self._event(db, source, 'UPDATE_CONFIG', revision, 'SUCCESS')
        return self.detail(source)

    def set_enabled(self, source, enabled):
        self._binding(source)
        if type(enabled) is not bool:
            raise ValueError('PROVIDER_SETTING_INVALID')
        with self._write() as db:
            previous = self._latest(db, source)
            if previous is None:
                raise FileExistsError('PROVIDER_NOT_REGISTERED')
            if enabled and (previous[2] != self._binding(source)['binding']
                            or not self._binding(source)['adapter']
                            or self.credentials.status(json.loads(previous[1])['credential_ref']) == 'MISSING'):
                raise PermissionError('PROVIDER_NOT_READY')
            db.execute('INSERT INTO provider_settings VALUES(?,?) ON CONFLICT(provider) DO UPDATE SET enabled=excluded.enabled',
                       (source, int(enabled)))
            self._event(db, source, 'ENABLE' if enabled else 'DISABLE', previous[0], 'SUCCESS')
        return self.detail(source)

    def detail(self, source):
        binding = self._binding(source)
        with self._read() as db:
            row = self._latest(db, source)
            enabled = True
            health = None
            if db is not None and db.execute("SELECT 1 FROM sqlite_master WHERE name='provider_settings'").fetchone():
                switch = db.execute('SELECT enabled FROM provider_settings WHERE provider=?',(source,)).fetchone()
                if switch: enabled = bool(switch[0])
            if db is not None and db.execute("SELECT 1 FROM sqlite_master WHERE name='pm_events'").fetchone():
                event = db.execute("SELECT at,status FROM pm_events WHERE provider=? AND operation='HEALTH' ORDER BY id DESC LIMIT 1",(source,)).fetchone()
                if event: health = dict(checked_at=event[0], status=event[1])
        config = json.loads(row[1]) if row else None
        authorization = None
        if binding['kind'] == 'LOCAL_TDX_DAY' and self.tdx_registry is not None:
            authorization = self.tdx_registry._entries.get(source)
        elif self.catalog and source in self.catalog[2]:
            authorization = self.catalog[0]._entries.get(source)
        partition = ('SYNTHETIC' if authorization.authorization.synthetic else 'REAL') if authorization else 'UNKNOWN'
        return dict(id=source, type=binding['kind'], registered=row is not None, enabled=enabled,
                    revision=row[0] if row else None, configuration=config,
                    configured_binding_current=bool(row and row[2] == binding['binding']),
                    adapter_available=binding['adapter'], data_partition=partition, credential_status=self.credentials.status(config['credential_ref'] if config else None),
                    last_check=health)

    def list(self):
        return [self.detail(source) for source in sorted(self._bindings)]

    def capabilities(self, source):
        binding = self._binding(source)
        kind = binding['kind']
        adapter = self.catalog[0]._entries[source].provider if self.catalog and source in self.catalog[2] else None
        tdx = kind == 'LOCAL_TDX_DAY'
        fields = (['trade_date','open_raw','high_raw','low_raw','close_raw','amount_raw','volume_raw','tail_raw']
                  if tdx else (['ts_code','trade_date','open','high','low','close','vol','amount']
                  if kind=='TUSHARE_DAILY' else (['trade_date','open','high','low','close','volume','turnover']
                  if kind in ('AKSHARE_DAILY','BAOSTOCK_DAILY','SINA_DAILY','EASTMONEY_DAILY','XUEQIU_DAILY')
                  else (['instrument_id','trade_date'] if kind in ('CSV','SQLITE') else None))))
        native_units = {
            'TUSHARE_DAILY': {'volume':'hands','turnover':'thousand_yuan','price':'CNY'},
            'AKSHARE_DAILY': {'volume':'shares','turnover':'yuan','price':'CNY'},
            'BAOSTOCK_DAILY': {'volume':'shares','turnover':'yuan','price':'CNY'},
            'SINA_DAILY': {'volume':'shares','turnover':'UNAVAILABLE','price':'CNY'},
            'EASTMONEY_DAILY': {'volume':'hands','turnover':'yuan','price':'CNY'},
            'XUEQIU_DAILY': {'volume':'shares','turnover':'yuan','price':'CNY'},
        }.get(kind)
        return dict(id=source, datasets=[dict(dataset=d, frequency=f) for d,f in binding['scopes']],
                    markets=None, coverage='UNKNOWN', acquisition='LOCAL_DIRECTORY' if tdx else
                    ('REMOTE_API' if kind in ('REMOTE_API','TUSHARE_DAILY','AKSHARE_DAILY','BAOSTOCK_DAILY','SINA_DAILY','EASTMONEY_DAILY','XUEQIU_DAILY') else 'LOCAL_CONFIGURED'),
                    incremental=tdx or bool(adapter and callable(getattr(adapter,'verify_complete',None))),
                    revision_detection=tdx, native_units=native_units,
                    source_completeness='NOT_VERIFIED' if kind in ('TUSHARE_DAILY','AKSHARE_DAILY','BAOSTOCK_DAILY','SINA_DAILY','EASTMONEY_DAILY','XUEQIU_DAILY') else None,
                    fields=fields, financial_semantics='NOT VERIFIED', adapter_available=binding['adapter'],
                    resumable=bool(getattr(adapter,'stable_cursor',False)) if not tdx else False,
                    task_recovery=tdx)

    def health(self, source):
        binding = self._binding(source)
        detail = self.detail(source)
        result = dict(id=source, checked_at=stamp(), status='BLOCKED', reasons=[],
                      readable=None, retention_authorized=None, capabilities=self.capabilities(source),
                      financial_semantics='NOT VERIFIED', probe_scope='SOURCE_ACCESS_ONLY')
        if not detail['enabled']: result['reasons'].append('PROVIDER_DISABLED')
        if detail['registered'] and not detail['configured_binding_current']: result['reasons'].append('BINDING_CHANGED')
        if detail['credential_status'] == 'MISSING': result['reasons'].append('CREDENTIAL_REFERENCE_MISSING')
        if not binding['adapter']: result['reasons'].append('ADAPTER_NOT_IMPLEMENTED')
        if not result['reasons']:
            if binding['kind'] == 'LOCAL_TDX_DAY':
                from .local_source_policy import require_raw
                try:
                    require_raw(self.tdx_registry)
                    authorized = True
                except (PermissionError, ValueError):
                    authorized = False
                result['retention_authorized'] = authorized
                if not authorized:
                    result['reasons'].append('RAW_AUTHORIZATION_REQUIRED')
                else:
                    path = binding['path']
                    result['readable'] = not path.is_symlink() and path.is_dir() and os.access(path, os.R_OK | os.X_OK)
            else:
                from .provider_access import provider_diagnostics
                try:
                    diagnostics = provider_diagnostics(self.catalog, source)
                    result['readable'] = None if diagnostics['status']=='CONFIGURED' else diagnostics['status'] == 'AVAILABLE'
                    if diagnostics['status']=='CONFIGURED':result['status']='CONFIGURED'
                    result['retention_authorized'] = all(x['retain_authorized'] for x in diagnostics['capabilities'])
                except PermissionError:
                    result['reasons'].append('READ_AUTHORIZATION_REQUIRED')
                except Exception:
                    result['reasons'].append('SOURCE_CHECK_FAILED')
            if result['readable'] is False: result['reasons'].append('SOURCE_UNAVAILABLE')
            if result['readable'] is True: result['status'] = 'AVAILABLE'
        with self._write() as db:
            self._event(db, source, 'HEALTH', detail['revision'], result['status'])
        return result

    def history(self, source):
        self._binding(source)
        with self._read() as db:
            if db is None or not db.execute("SELECT 1 FROM sqlite_master WHERE name='pm_events'").fetchone():
                return []
            return [dict(operation=op, revision=rev, status=status, at=at) for op,rev,status,at in
                    db.execute('SELECT operation,revision,status,at FROM pm_events WHERE provider=? ORDER BY id DESC LIMIT 200',(source,))]

    def require_batch(self, source, size):
        detail = self.detail(source)
        if not detail['enabled'] or (detail['registered'] and not detail['configured_binding_current']):
            raise PermissionError('PROVIDER_DISABLED_OR_BINDING_CHANGED')
        if detail['configuration'] and size > detail['configuration']['max_batch_size']:
            raise ValueError('PROVIDER_BATCH_LIMIT')

    def allowed(self, source):
        if source not in self._bindings:
            return False
        detail = self.detail(source)
        return (detail['enabled'] and detail['adapter_available']
                and (not detail['registered'] or detail['configured_binding_current'])
                and detail['credential_status'] != 'MISSING')

    def versions(self, source):
        self._binding(source)
        with self._read() as db:
            if db is None or not db.execute("SELECT 1 FROM sqlite_master WHERE name='pm_versions'").fetchone():
                return []
            return [dict(revision=rev, configuration=json.loads(config), created_at=at)
                    for rev, config, at in db.execute(
                        'SELECT revision,config,at FROM pm_versions WHERE provider=? ORDER BY revision DESC LIMIT 200', (source,))]


def load_remote_descriptors(path):
    """Load private operator metadata. This never connects to an endpoint."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'r', encoding='utf-8') as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or stat.S_IMODE(info.st_mode) & 0o077 or info.st_size > 65536):
            raise PermissionError('PRIVATE_PROVIDER_CONFIG_REQUIRED')
        config = json.load(stream)
    if not isinstance(config, dict) or set(config) != {'providers'} or not isinstance(config['providers'], list):
        raise ValueError('REMOTE_DESCRIPTOR_INVALID')
    result = {}
    for item in config['providers']:
        if not isinstance(item, dict) or set(item) != {'id', 'endpoint'}:
            raise ValueError('REMOTE_DESCRIPTOR_INVALID')
        source = item['id']
        if not isinstance(source, str) or not IDENT.fullmatch(source) or source in result:
            raise ValueError('REMOTE_DESCRIPTOR_INVALID')
        result[source] = {'endpoint': validate_endpoint(item['endpoint'])}
    return result
