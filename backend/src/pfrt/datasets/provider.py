from dataclasses import dataclass
from typing import Protocol,Optional
from datetime import datetime,timezone
@dataclass(frozen=True)
class Authorization:
 provider_id:str
 license_id:str
 datasets:tuple
 verified:bool=False
 synthetic:bool=False
 evidence_sha256:Optional[str]=None
 approved_by:Optional[str]=None
 expires_at:Optional[str]=None
 raw_retention_allowed:bool=False
 def require(self,kind):
  if self.verified is not True or not isinstance(self.license_id,str) or not self.license_id or self.license_id=='UNVERIFIED' or kind not in self.datasets:raise PermissionError('PROVIDER_BLOCKED_NO_AUTHORIZATION')
  if self.synthetic is True and self.license_id!='project-test-only':raise PermissionError('SYNTHETIC_LICENSE')
  if self.synthetic is not True and (not self.evidence_sha256 or len(self.evidence_sha256)!=64 or any(c not in '0123456789abcdef' for c in self.evidence_sha256) or not self.approved_by):raise PermissionError('PROVIDER_LICENSE_EVIDENCE_REQUIRED')
  if self.expires_at is not None:
   expiry=datetime.fromisoformat(self.expires_at.replace('Z','+00:00'))
   if expiry.tzinfo is None or datetime.now(timezone.utc)>=expiry:raise PermissionError('PROVIDER_AUTHORIZATION_EXPIRED')
class Provider(Protocol):
 authorization:Authorization
 def fetch(self,kind:str,start:str,end:str)->list: ...
class UnlicensedProvider:
 def __init__(self,provider_id):self.authorization=Authorization(provider_id,'UNVERIFIED',())
 def fetch(self,kind,start,end):self.authorization.require(kind)
