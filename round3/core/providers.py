from typing import Protocol
from dataclasses import dataclass
@dataclass(frozen=True)
class Request:
    dataset: str
    as_of: str
    manifest: str
    license_id: str
class Provider(Protocol):
    def fetch(self, request: Request) -> list[dict]: ...
class BlockedProvider:
    def fetch(self, request):
        raise PermissionError('BLOCKED: verified license and explicit API authorization required')
def pit(rows,as_of):
    eligible=[r for r in rows if r['available_at'] is not None and r['available_at']<=as_of]
    return max(eligible,key=lambda r:(r['available_at'],r['revision'])) if eligible else None
