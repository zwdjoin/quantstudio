"""Scoped operator-reviewed security status and source watermark evidence."""
from dataclasses import dataclass
import re
from .model import day,utc


@dataclass(frozen=True)
class QualityEvidence:
    dataset_version: str
    source: str
    market: str
    asset_type: str
    instrument_id: str
    version: str
    status: str
    sha256: str
    instrument_days: dict
    observed_through: str
    available_at: str

    def __post_init__(self):
        day(self.observed_through)
        utc(self.available_at)
        if self.status not in ('OFFICIAL_VERIFIED','SYNTHETIC','UNKNOWN'):
            raise ValueError('QUALITY_EVIDENCE_STATUS')
        if not isinstance(self.sha256,str) or not re.fullmatch('[a-f0-9]{64}',self.sha256):
            raise ValueError('QUALITY_EVIDENCE_HASH')
        for on,state in self.instrument_days.items():
            day(on)
            if state not in ('ACTIVE','SUSPENDED','UNKNOWN'):raise ValueError('INSTRUMENT_STATUS')


class QualityEvidenceRegistry:
    def __init__(self,entries=()):
        self._entries={}
        for e in entries:
            key=(e.dataset_version,e.source,e.market,e.asset_type,e.instrument_id)
            if key in self._entries:raise ValueError('QUALITY_EVIDENCE_DUPLICATE')
            self._entries[key]=e

    def get(self,version,source,market,asset,instrument):
        return self._entries.get((version,source,market,asset,instrument))


def load_quality_evidence(path):
    import json
    from pathlib import Path
    entries=json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(entries,list):raise ValueError('QUALITY_EVIDENCE_CONFIG')
    versions=[QualityEvidence(**e) for e in entries]
    if any(e.status=='SYNTHETIC' for e in versions):raise ValueError('SYNTHETIC_EVIDENCE_NOT_ALLOWED')
    return QualityEvidenceRegistry(versions)
