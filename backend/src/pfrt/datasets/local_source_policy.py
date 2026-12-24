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
