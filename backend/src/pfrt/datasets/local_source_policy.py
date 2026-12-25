"""Load an operator-supplied grant for local Raw imports."""
from dataclasses import dataclass
import json
from pathlib import Path

from .provider import Authorization
from .registry import ProviderRegistry

DATASET='tdx-raw-day'
SOURCE='tdx-local'


@dataclass
class LocalSource:
    authorization: Authorization


def registry_for(authorization):
    if authorization.provider_id!=SOURCE:raise ValueError('LOCAL_SOURCE_ID')
    registry=ProviderRegistry(synthetic=authorization.synthetic)
    registry.register(LocalSource(authorization),capabilities={(DATASET,'1d')},purposes={'raw'})
    return registry


def load_registry(path):
    # This is a trusted local operator configuration, never a request payload.
    data=json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(data,dict) or not isinstance(data.get('datasets'),list):raise ValueError('LOCAL_SOURCE_GRANT')
    data['datasets']=tuple(data['datasets'])
    grant=Authorization(**data)
    if grant.synthetic is not False:raise PermissionError('SYNTHETIC_GRANT_NOT_ALLOWED')
    return registry_for(grant)


def require_raw(registry):
    if registry is None:raise PermissionError('PROVIDER_BLOCKED_NO_AUTHORIZATION')
    return registry.require(SOURCE,DATASET,'1d','raw')


def load_scoped_registry(path, source):
    """Load a private operator grant bound to exactly one local source root."""
    import os
    import stat
    from .catalog import external_root

    if path is None:
        raise PermissionError('LOCAL_SOURCE_GRANT_REQUIRED')
    if Path(path).is_symlink():
        raise PermissionError('PRIVATE_LOCAL_SOURCE_GRANT_REQUIRED')
    path = external_root(path)
    source = external_root(source)
    if path == source or source in path.parents:
        raise PermissionError('LOCAL_SOURCE_GRANT_LOCATION')
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'r', encoding='utf-8') as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or stat.S_IMODE(info.st_mode) & 0o077 or info.st_size > 65536):
            raise PermissionError('PRIVATE_LOCAL_SOURCE_GRANT_REQUIRED')
        data = json.load(stream)
    if not isinstance(data, dict) or set(data) != {'source_root', 'authorization'}:
        raise ValueError('LOCAL_SOURCE_GRANT')
    root = data['source_root']
    if not isinstance(root, str) or not Path(root).is_absolute():
        raise ValueError('LOCAL_SOURCE_GRANT')
    if external_root(root) != external_root(source):
        raise PermissionError('LOCAL_SOURCE_SCOPE')
    auth = data['authorization']
    if not isinstance(auth, dict) or not isinstance(auth.get('datasets'), list):
        raise ValueError('LOCAL_SOURCE_GRANT')
    auth['datasets'] = tuple(auth['datasets'])
    grant = Authorization(**auth)
    if grant.synthetic is not False:
        raise PermissionError('SYNTHETIC_GRANT_NOT_ALLOWED')
    registry = registry_for(grant)
    require_raw(registry)
    return registry
