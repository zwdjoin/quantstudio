"""Explicit, exact-scope evidence for local TDX identity and DAY semantics.

This module records claims. It never infers an exchange, instrument type, unit,
calendar state, or price basis from a filename or from a neighboring security.
"""
from dataclasses import dataclass
from datetime import date
from enum import Enum
from typing import Iterable

from .standard_model import Instrument


class EvidenceStatus(str, Enum):
    VERIFIED = "VERIFIED"
    PARTIALLY_VERIFIED = "PARTIALLY_VERIFIED"
    UNKNOWN = "UNKNOWN"
    CONFLICTED = "CONFLICTED"


class IdentityEvidenceLevel(str, Enum):
    OFFICIAL_PRIMARY = "OFFICIAL_PRIMARY"
    AUTHORIZED_PROVIDER = "AUTHORIZED_PROVIDER"
    INDEPENDENT_REFERENCE = "INDEPENDENT_REFERENCE"
    LOCAL_FILENAME = "LOCAL_FILENAME"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class IdentityClaim:
    source_symbol: str
    status: EvidenceStatus
    evidence_level: IdentityEvidenceLevel
    source_id: str | None = None
    evidence_id: str | None = None
    instrument: Instrument | None = None
    valid_from: str | None = None
    valid_to: str | None = None

    def __post_init__(self):
        if not isinstance(self.source_symbol, str) or not self.source_symbol:
            raise ValueError("IDENTITY_SYMBOL")
        if not isinstance(self.status, EvidenceStatus) or not isinstance(self.evidence_level, IdentityEvidenceLevel):
            raise ValueError("IDENTITY_EVIDENCE_STATUS")
        if self.valid_from is not None:
            _day(self.valid_from)
        if self.valid_to is not None:
            _day(self.valid_to)
            if self.valid_from is None or self.valid_to <= self.valid_from:
                raise ValueError("IDENTITY_INTERVAL")
        if self.status is EvidenceStatus.VERIFIED:
            if (self.evidence_level in (IdentityEvidenceLevel.LOCAL_FILENAME, IdentityEvidenceLevel.UNKNOWN)
                    or not isinstance(self.source_id, str) or not self.source_id
                    or not isinstance(self.evidence_id, str) or not self.evidence_id
                    or not isinstance(self.instrument, Instrument)
                    or not self.valid_from):
                raise ValueError("VERIFIED_IDENTITY_EVIDENCE_REQUIRED")


@dataclass(frozen=True)
class IdentityResolution:
    status: EvidenceStatus
    instrument: Instrument | None
    evidence_ids: tuple[str, ...] = ()
    claims: tuple[IdentityClaim, ...] = ()


def _day(value: str) -> date:
    if not isinstance(value, str):
        raise ValueError("EVIDENCE_DATE")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise ValueError("EVIDENCE_DATE") from None
    if parsed.isoformat() != value:
        raise ValueError("EVIDENCE_DATE")
    return parsed


def resolve_identity(source_symbol: str, on: str, claims: Iterable[IdentityClaim]) -> IdentityResolution:
    """Resolve only exact symbol/date claims; current names never rewrite history."""
    when = _day(on)
    matching = [claim for claim in claims if claim.source_symbol == source_symbol
                and (claim.valid_from is None or _day(claim.valid_from) <= when)
                and (claim.valid_to is None or when < _day(claim.valid_to))]
    verified = [claim for claim in matching if claim.status is EvidenceStatus.VERIFIED]
    ids = tuple(sorted(claim.evidence_id for claim in matching if claim.evidence_id))
    if any(claim.status is EvidenceStatus.CONFLICTED for claim in matching):
        return IdentityResolution(EvidenceStatus.CONFLICTED, None, ids, tuple(matching))
    claimed_instruments = {claim.instrument.instrument_id: claim.instrument for claim in matching
                           if claim.instrument is not None
                           and claim.status is not EvidenceStatus.UNKNOWN}
    if len(claimed_instruments) > 1:
        return IdentityResolution(EvidenceStatus.CONFLICTED, None, ids, tuple(matching))
    instruments = {claim.instrument.instrument_id: claim.instrument for claim in verified}
    if len(instruments) > 1:
        return IdentityResolution(EvidenceStatus.CONFLICTED, None, ids, tuple(matching))
    if len(instruments) == 1:
        return IdentityResolution(EvidenceStatus.VERIFIED, next(iter(instruments.values())), ids,
                                  tuple(matching))
    if any(claim.status is EvidenceStatus.PARTIALLY_VERIFIED for claim in matching):
        return IdentityResolution(EvidenceStatus.PARTIALLY_VERIFIED, None, ids, tuple(matching))
    return IdentityResolution(EvidenceStatus.UNKNOWN, None, ids, tuple(matching))


def identity_coverage(source_symbols: Iterable[str], on: str,
                      claims: Iterable[IdentityClaim]) -> dict:
    """Count verified mappings without inferring asset classes or market prefixes."""
    symbols = tuple(source_symbols)
    evidence = tuple(claims)
    counts = {status.value: 0 for status in EvidenceStatus}
    for symbol in symbols:
        counts[resolve_identity(symbol, on, evidence).status.value] += 1
    total = len(symbols)
    return {"as_of": on, "candidate_files": total, "status_counts": counts,
            "verified_mapping_coverage": counts[EvidenceStatus.VERIFIED.value] / total if total else None}


REQUIRED_DAILY_FIELDS = (
    "trade_date", "open", "high", "low", "close", "volume", "turnover", "price_basis",
)


@dataclass(frozen=True)
class FieldEvidence:
    source_id: str
    dataset_version: str
    instrument_id: str
    field: str
    status: EvidenceStatus
    evidence_ids: tuple[str, ...]
    effective_from: str
    effective_to: str | None = None
    unit: str | None = None
    representation: str | None = None
    scale: str | None = None
    precision: int | None = None
    price_basis: str | None = None

    def __post_init__(self):
        if not isinstance(self.status, EvidenceStatus):
            raise ValueError("FIELD_EVIDENCE_STATUS")
        if not all(isinstance(x, str) and x for x in
                   (self.source_id, self.dataset_version, self.instrument_id, self.field)):
            raise ValueError("FIELD_EVIDENCE_SCOPE")
        if not isinstance(self.evidence_ids, (tuple, list)) or not all(
                isinstance(item, str) and item for item in self.evidence_ids):
            raise ValueError("FIELD_EVIDENCE_REFERENCE")
        object.__setattr__(self, "evidence_ids", tuple(self.evidence_ids))
        _day(self.effective_from)
        if self.effective_to is not None and _day(self.effective_to) <= _day(self.effective_from):
            raise ValueError("FIELD_EVIDENCE_INTERVAL")
        if self.status is EvidenceStatus.VERIFIED and not self.evidence_ids:
            raise ValueError("FIELD_EVIDENCE_REFERENCE_REQUIRED")
        if self.status is EvidenceStatus.VERIFIED:
            if self.field in {"open", "high", "low", "close"} and any(
                    value is None for value in (self.unit, self.scale, self.precision)):
                raise ValueError("VERIFIED_PRICE_SEMANTICS_REQUIRED")
            if self.field in {"volume", "turnover"} and any(
                    value is None for value in (self.unit, self.precision)):
                raise ValueError("VERIFIED_UNIT_REQUIRED")
            if self.field == "trade_date" and self.representation is None:
                raise ValueError("VERIFIED_DATE_ENCODING_REQUIRED")
            if self.field == "price_basis" and self.price_basis is None:
                raise ValueError("VERIFIED_PRICE_BASIS_REQUIRED")
        if self.precision is not None and (type(self.precision) is not int or self.precision < 0):
            raise ValueError("FIELD_PRECISION")
        if self.status is EvidenceStatus.UNKNOWN and any(
                value is not None for value in (self.unit, self.representation, self.scale,
                                                self.precision, self.price_basis)):
            raise ValueError("UNKNOWN_FIELD_CANNOT_ASSERT_VALUE")


@dataclass(frozen=True)
class FieldResolution:
    status: EvidenceStatus
    claims: tuple[FieldEvidence, ...]


def resolve_field(source_id: str, dataset_version: str, instrument_id: str,
                  field: str, on: str, evidence: Iterable[FieldEvidence]) -> FieldResolution:
    """Resolve one field for one exact source/version/instrument/date scope."""
    when = _day(on)
    matching = tuple(item for item in evidence
                     if (item.source_id, item.dataset_version, item.instrument_id, item.field)
                     == (source_id, dataset_version, instrument_id, field)
                     and _day(item.effective_from) <= when
                     and (item.effective_to is None or when < _day(item.effective_to)))
    if not matching:
        return FieldResolution(EvidenceStatus.UNKNOWN, ())
    if any(item.status is EvidenceStatus.CONFLICTED for item in matching):
        return FieldResolution(EvidenceStatus.CONFLICTED, matching)
    signatures = {(item.status, item.unit, item.representation, item.scale,
                   item.precision, item.price_basis) for item in matching}
    if len(signatures) > 1:
        return FieldResolution(EvidenceStatus.CONFLICTED, matching)
    return FieldResolution(matching[0].status, matching)


def daily_field_report(source_id: str, dataset_version: str, instrument_id: str,
                       on: str, evidence: Iterable[FieldEvidence]) -> dict:
    evidence = tuple(evidence)
    fields = {name: resolve_field(source_id, dataset_version, instrument_id, name, on, evidence)
              for name in REQUIRED_DAILY_FIELDS}
    return {
        "scope": {"source_id": source_id, "dataset_version": dataset_version,
                  "instrument_id": instrument_id, "date": on},
        "fields": {name: {"status": item.status.value,
                          "evidence_ids": sorted({e for claim in item.claims for e in claim.evidence_ids}),
                          "unit": item.claims[0].unit if item.claims and item.status is not EvidenceStatus.CONFLICTED else None,
                          "representation": item.claims[0].representation if item.claims and item.status is not EvidenceStatus.CONFLICTED else None,
                          "scale": item.claims[0].scale if item.claims and item.status is not EvidenceStatus.CONFLICTED else None,
                          "precision": item.claims[0].precision if item.claims and item.status is not EvidenceStatus.CONFLICTED else None,
                          "price_basis": item.claims[0].price_basis if item.claims and item.status is not EvidenceStatus.CONFLICTED else None}
                   for name, item in fields.items()},
        "all_fields_verified": all(item.status is EvidenceStatus.VERIFIED for item in fields.values()),
        "standard_allowed": False,
        "strict_pit_allowed": False,
    }


def classify_calendar_observation(calendar_state: str, has_bar: bool) -> str:
    """Distinguish absent data from a suspension; a row gap is never suspension proof."""
    if calendar_state == "UNKNOWN":
        return "UNKNOWN"
    if calendar_state in {"HOLIDAY", "NON_TRADING_DAY", "WEEKEND", "SPECIAL_CLOSURE", "EMERGENCY_CLOSURE"}:
        return "CONFLICTED" if has_bar else "NON_TRADING_DAY"
    if calendar_state in {"OPEN", "TRADING_DAY", "HALF_DAY"}:
        return "OBSERVED" if has_bar else "MISSING_MARKET_RECORD"
    if calendar_state in {"CLOSED"}:
        return "CONFLICTED" if has_bar else "UNKNOWN"
    raise ValueError("CALENDAR_STATE")


def evaluate_research_scope(*, source_id: str, dataset_version: str, instrument_id: str,
                            start: str, end: str, required_fields: Iterable[str],
                            evidence: Iterable[FieldEvidence], identity: IdentityResolution,
                            calendar_status: EvidenceStatus, source_status: EvidenceStatus,
                            authorization_status: EvidenceStatus,
                            quarantined_dates: Iterable[str] = (),
                            price_basis: str | None = None) -> dict:
    """Evaluate a bounded candidate without granting publication or execution rights.

    Only fields that the research specification declares as inputs are required.
    Passing this function produces an eligibility review, never automatic
    VERIFIED_RESEARCH, Standard, or PIT promotion.
    """
    first, last = _day(start), _day(end)
    if first > last:
        raise ValueError("RESEARCH_DATE_RANGE")
    fields = tuple(sorted(set(required_fields)))
    if not fields or not set(fields).issubset(set(REQUIRED_DAILY_FIELDS)):
        raise ValueError("RESEARCH_REQUIRED_FIELDS")
    if not isinstance(identity, IdentityResolution):
        raise ValueError("RESEARCH_IDENTITY_EVIDENCE")
    for name, state in (("calendar", calendar_status), ("source", source_status),
                        ("authorization", authorization_status)):
        if not isinstance(state, EvidenceStatus):
            raise ValueError("RESEARCH_" + name.upper() + "_STATUS")
    quarantined = tuple(sorted({_day(item).isoformat() for item in quarantined_dates
                                if first <= _day(item) <= last}))
    scoped = tuple(evidence)
    field_results = {}
    for field in fields:
        claims = [item for item in scoped
                  if (item.source_id, item.dataset_version, item.instrument_id, item.field)
                  == (source_id, dataset_version, instrument_id, field)
                  and item.effective_from <= end
                  and (item.effective_to is None or item.effective_to > start)]
        # Resolution changes only at an interval boundary. Check every boundary,
        # including exclusive ends, rather than scanning every calendar day.
        probes = {first}
        for item in claims:
            for boundary in (item.effective_from, item.effective_to):
                if boundary is not None and start <= boundary <= end:
                    probes.add(_day(boundary))
        covered = all(resolve_field(source_id, dataset_version, instrument_id, field,
                                    probe.isoformat(), scoped).status is EvidenceStatus.VERIFIED
                      for probe in probes)
        field_results[field] = ("VERIFIED" if covered else
            "CONFLICTED" if any(item.status is EvidenceStatus.CONFLICTED for item in claims)
            else "UNKNOWN")
    blockers = []
    if identity.status is not EvidenceStatus.VERIFIED:
        blockers.append({"dimension": "identity", "status": identity.status.value})
    for field, state in field_results.items():
        if state != "VERIFIED":
            blockers.append({"dimension": "field", "field": field, "status": state})
    for name, state in (("calendar", calendar_status), ("source", source_status),
                        ("authorization", authorization_status)):
        if state is not EvidenceStatus.VERIFIED:
            blockers.append({"dimension": name, "status": state.value})
    if "price_basis" in fields and price_basis is None:
        blockers.append({"dimension": "price_basis", "status": "UNKNOWN"})
    if quarantined:
        blockers.append({"dimension": "quarantine", "status": "PRESENT",
                         "dates": list(quarantined)})
    return {
        "scope": {"source_id": source_id, "dataset_version": dataset_version,
                  "instrument_id": instrument_id, "start": start, "end": end},
        "required_fields": list(fields), "field_status": field_results,
        "identity_status": identity.status.value,
        "calendar_status": calendar_status.value, "source_status": source_status.value,
        "authorization_status": authorization_status.value,
        "quarantined_dates": list(quarantined), "price_basis": price_basis,
        "status": "ELIGIBLE_FOR_REVIEW" if not blockers else "BLOCKED",
        "blockers": blockers, "standard_allowed": False, "strict_pit_allowed": False,
        "backtest_execution_allowed": False,
    }
