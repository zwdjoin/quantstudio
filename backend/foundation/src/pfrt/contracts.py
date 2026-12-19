"""Initial versioned schema; submission/execution remains disabled."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, StrictInt
class Health(BaseModel):
    model_config = ConfigDict(extra='forbid')
    schema_version: Literal[1] = 1
    status: Literal['foundation_only'] = 'foundation_only'
    trading_enabled: Literal[False] = False
    scripts_enabled: Literal[False] = False
class JobRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    kind: Literal['indicator_snapshot']
    snapshot_id: str = Field(min_length=1, max_length=128, pattern=r'^[A-Za-z0-9_-]+$')
    rows: StrictInt = Field(ge=1, le=1000000)
class Error(BaseModel):
    code: Literal['NOT_ENABLED', 'REQUEST_TOO_LARGE', 'ORIGIN_DENIED']
    schema_version: Literal[1] = 1


class Capabilities(BaseModel):
    model_config = ConfigDict(extra='forbid')
    schema_version: Literal[1] = 1
    system: Literal['Darwin', 'Windows', 'Linux']
    service_installation_verified: Literal[False] = False
    sandbox_verified: Literal[False] = False
    trading_enabled: Literal[False] = False
    scripts_enabled: Literal[False] = False


class PreviewRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    path: str = Field(min_length=1, max_length=4096)
    as_of: str = Field(min_length=20, max_length=40)
