"""Validate revision timing receipts against scoped registry evidence.

Receipts must come from a trusted capture/archive process. This check does not
authenticate their external contents or grant publication/PIT admission.
"""
from dataclasses import asdict, dataclass
from datetime import date
from collections.abc import Mapping
import hashlib
import hmac
import json
from zoneinfo import ZoneInfo

from .admission import _registry_map, _supports
from .standard_model import _time


@dataclass(frozen=True)
class TimingReceipt:
    provider_id: str
    dataset_id: str
    dataset_version: str
    logical_key: str
    revision: int
    source_record_id: str
    source_publish_time: str
    available_time: str
    ingest_time: str
    evidence_id: str
    record_sha256: str
    source_revision_time: str | None = None


def receipt_fingerprint(receipt, *, scope_timezone):
    """Digest of the archived attestation envelope, including its claimed times.

    Computing this digest locally is not evidence. It must match an independently
    verified artifact pinned in the trusted registry before validation succeeds.
    """
    payload = dict(schema="pit-archive-attestation-v1", scope_timezone=scope_timezone,
                   receipt=asdict(receipt))
    data = json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(data.encode('utf-8')).hexdigest()


def revision_fingerprint(row):
    """Canonical digest of the exact observation and provenance in this contract."""
    def plain(value):
        if isinstance(value, Mapping):
            return {key: plain(item) for key, item in value.items()}
        if isinstance(value, (tuple, list)):
            return [plain(item) for item in value]
        return value
    p = row.provenance
    payload = dict(logical_key=row.logical_key, revision=row.revision,
                   event_time=row.event_time, available_at=row.available_at,
                   ingested_at=row.ingested_at, revised_at=row.revised_at,
                   valid_from=row.valid_from, valid_to=row.valid_to,
                   value=plain(row.value), quality=row.quality.value,
                   provenance=dict(source_id=p.source_id, source_record_id=p.source_record_id,
                       ingestion_batch_id=p.ingestion_batch_id, raw_schema_version=p.raw_schema_version,
                       transformation_version=p.transformation_version, ingested_at=p.ingested_at,
                       raw_locator=p.raw_locator),
                   units={key: dict(state=u.state.value, code=u.code,
                                    scale=str(u.scale) if u.scale is not None else None,
                                    precision=u.precision) for key, u in row.units.items()})
    data = json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(data.encode('utf-8')).hexdigest()


def validate_revision_timing(rows, receipts, *, provider_id, dataset_id,
                             dataset_version, evidence_registry, evaluation_date, scope_timezone):
    """Check complete, scoped timing chains; admission remains a separate gate."""
    if not provider_id or not dataset_id or not dataset_version:
        raise ValueError('PIT_SCOPE_REQUIRED')
    on = date.fromisoformat(evaluation_date)
    zone = ZoneInfo(scope_timezone)
    registry = _registry_map(evidence_registry)
    by_key = {}
    for receipt in receipts:
        key = (receipt.logical_key, receipt.revision)
        if key in by_key:
            raise ValueError('PIT_RECEIPT_DUPLICATE')
        by_key[key] = receipt
    histories = {}
    attestations = []
    for row in rows:
        key = (row.logical_key, row.revision)
        receipt = by_key.pop(key, None)
        if receipt is None:
            raise ValueError('PIT_RECEIPT_MISSING')
        if ((receipt.provider_id, receipt.dataset_id, receipt.dataset_version)
                != (provider_id, dataset_id, dataset_version)
                or row.provenance.source_id != provider_id
                or receipt.source_record_id != row.provenance.source_record_id):
            raise ValueError('PIT_RECEIPT_SCOPE')
        if (not isinstance(receipt.record_sha256, str) or len(receipt.record_sha256) != 64
                or any(c not in '0123456789abcdef' for c in receipt.record_sha256)
                or not hmac.compare_digest(revision_fingerprint(row), receipt.record_sha256)):
            raise ValueError('PIT_RECEIPT_CONTENT')
        published = _time(receipt.source_publish_time, 'SOURCE_PUBLISH_TIME')
        available = _time(receipt.available_time, 'AVAILABLE_TIME')
        ingested = _time(receipt.ingest_time, 'INGEST_TIME')
        revised = _time(receipt.source_revision_time, 'SOURCE_REVISION_TIME', required=False)
        scope_dates = {on, published.astimezone(zone).date(), available.astimezone(zone).date()}
        if revised is not None:
            scope_dates.add(revised.astimezone(zone).date())
        for scope_date in scope_dates:
            if not _supports(registry, [receipt.evidence_id], provider_id=provider_id,
                             dataset_id=dataset_id, field=None, capability='pit_availability',
                             gate='pit_availability', allowed_uses=[],
                             minimum_level='VERIFIED_PROVIDER_SPECIFIC', evaluation_date=scope_date):
                raise ValueError('PIT_RECEIPT_EVIDENCE')
        if (row.revision > 1 and revised is None or revised is not None
                and (revised < _time(row.event_time, 'EVENT_TIME') or revised > published)):
            raise ValueError('PIT_REVISION_TIME')
        if (row.available_at is None or available != _time(row.available_at, 'AVAILABLE_AT')
                or ingested != _time(row.ingested_at, 'INGESTED_AT')
                or published < _time(row.event_time, 'EVENT_TIME') or published > available
                or available > ingested):
            raise ValueError('PIT_RECEIPT_TIME')
        histories.setdefault(row.logical_key, []).append((row.revision, available, published, revised))
        attestations.append(receipt)
    if by_key:
        raise ValueError('PIT_RECEIPT_UNUSED')
    if not histories:
        raise ValueError('PIT_HISTORY_EMPTY')
    for history in histories.values():
        history.sort()
        if [item[0] for item in history] != list(range(1, len(history) + 1)):
            raise ValueError('PIT_REVISION_GAP')
        if any(a[1] >= b[1] or a[2] >= b[2] or b[3] is None or b[3] <= a[2]
               for a, b in zip(history, history[1:])):
            raise ValueError('PIT_REVISION_ORDER')

    # Registry entries must be independently reviewed and pinned outside this
    # process. A caller-generated hash alone cannot establish historical time.
    for receipt in attestations:
        evidence = registry[receipt.evidence_id]
        digest = evidence.get('retrieved_sha256')
        if (evidence.get('source_type') != 'independent_archive_attestation'
                or not isinstance(digest, str) or len(digest) != 64
                or any(c not in '0123456789abcdef' for c in digest)
                or not hmac.compare_digest(digest, receipt_fingerprint(receipt, scope_timezone=scope_timezone))):
            raise ValueError('PIT_ARCHIVE_ATTESTATION_REQUIRED')
