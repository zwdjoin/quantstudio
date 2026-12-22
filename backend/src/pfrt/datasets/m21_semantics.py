"""Evidence-scoped M2.1 financial semantics contracts; synthetic-safe and additive to M2."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timezone
from decimal import Decimal, ROUND_HALF_EVEN, ROUND_HALF_UP
from enum import Enum
import json
from pathlib import Path
from typing import Iterable
from zoneinfo import ZoneInfo


class EvidenceStatus(str, Enum):
    VERIFIED_OFFICIAL = "VERIFIED_OFFICIAL"
    VERIFIED_STANDARD = "VERIFIED_STANDARD"
    VERIFIED_PROVIDER_SPECIFIC = "VERIFIED_PROVIDER_SPECIFIC"
    INTERNAL_POLICY = "INTERNAL_POLICY"
    PENDING = "PENDING"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class EvidenceRule:
    rule_id: str
    domain: str
    applicable_market: str
    applicable_asset_type: str
    verification_status: EvidenceStatus
    source_url: str | None
    implementation_reference: str
    test_reference: str
    applicable_field: str | None = None
    rule_name: str = ""
    rule_description: str = ""
    source_title: str = ""
    source_organization: str = ""
    source_version: str = ""
    publication_date: str | None = None
    effective_date: str | None = None
    retrieved_at: str = ""
    source_url_final: str | None = None
    retrieved_content_sha256: str | None = None

    def __post_init__(self):
        if not self.rule_id or not self.domain or not self.applicable_market or not self.applicable_asset_type:
            raise ValueError("EVIDENCE_SCOPE_REQUIRED")
        if self.verification_status in {EvidenceStatus.VERIFIED_OFFICIAL, EvidenceStatus.VERIFIED_STANDARD,
                                       EvidenceStatus.VERIFIED_PROVIDER_SPECIFIC} and not self.source_url:
            raise ValueError("VERIFIED_EVIDENCE_SOURCE_REQUIRED")
        if self.verification_status is EvidenceStatus.INTERNAL_POLICY and self.source_url:
            raise ValueError("INTERNAL_POLICY_CANNOT_CLAIM_EXTERNAL_SOURCE")

    @property
    def verified(self) -> bool:
        return self.verification_status in {EvidenceStatus.VERIFIED_OFFICIAL, EvidenceStatus.VERIFIED_STANDARD,
                                            EvidenceStatus.VERIFIED_PROVIDER_SPECIFIC}


def load_evidence_registry(path: str | Path) -> dict[str, EvidenceRule]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    result = {}
    for row in payload["rules"]:
        rule = EvidenceRule(row["rule_id"], row["domain"], row["applicable_market"],
                            row["applicable_asset_type"], EvidenceStatus(row["verification_status"]),
                            row.get("source_url"), row["implementation_reference"], row["test_reference"],
                            row.get("applicable_field"), row["rule_name"], row["rule_description"],
                            row["source_title"], row["source_organization"], row["source_version"],
                            row.get("publication_date"), row.get("effective_date"), row["retrieved_at"],
                            row.get("source_url_final"), row.get("retrieved_content_sha256"))
        if rule.rule_id in result:
            raise ValueError("DUPLICATE_EVIDENCE_RULE")
        result[rule.rule_id] = rule
    return result


def _wall_candidates(day: date, wall: time, zone: ZoneInfo) -> list[datetime]:
    naive = datetime.combine(day, wall)
    candidates = []
    for fold in (0, 1):
        local = naive.replace(tzinfo=zone, fold=fold)
        back = local.astimezone(timezone.utc).astimezone(zone)
        if back.replace(tzinfo=None) == naive and back.fold == fold:
            candidates.append(local)
    # Normal times can roundtrip only with fold=0; some tz implementations report fold 0 both times.
    unique = {c.astimezone(timezone.utc): c for c in candidates}
    return list(unique.values())


@dataclass(frozen=True)
class ResolvedSession:
    market_id: str
    trading_date: str
    session_id: str
    session_type: str
    timezone_name: str
    local_start: str
    local_end: str
    utc_start: datetime
    utc_end: datetime
    is_overnight: bool = False
    start_fold: int | None = None
    end_fold: int | None = None

    def to_m2_session(self):
        """Adapt the resolved interval to the existing M2 TradingSession contract."""
        from pfrt.datasets.standard_model import TradingSession
        zone = ZoneInfo(self.timezone_name)
        return TradingSession(self.utc_start.astimezone(zone).isoformat(), self.utc_end.astimezone(zone).isoformat(),
                              self.timezone_name, self.session_id)

    @classmethod
    def from_local(cls, *, market_id: str, trading_date: str, session_id: str, session_type: str,
                   timezone_name: str, local_start: str, local_end: str, is_overnight: bool = False,
                   start_fold: int | None = None, end_fold: int | None = None) -> "ResolvedSession":
        day = date.fromisoformat(trading_date)
        zone = ZoneInfo(timezone_name)
        start_time, end_time = time.fromisoformat(local_start), time.fromisoformat(local_end)
        if start_time.tzinfo or end_time.tzinfo:
            raise ValueError("LOCAL_SESSION_TIME_MUST_BE_NAIVE")
        end_day = day
        if end_time <= start_time:
            if not is_overnight:
                raise ValueError("OVERNIGHT_FLAG_REQUIRED")
            from datetime import timedelta
            end_day = day + timedelta(days=1)
        elif is_overnight:
            raise ValueError("OVERNIGHT_FLAG_INCONSISTENT")
        starts = _wall_candidates(day, start_time, zone)
        ends = _wall_candidates(end_day, end_time, zone)
        if not starts or not ends:
            raise ValueError("NONEXISTENT_LOCAL_TIME")
        def select(candidates, fold, field):
            if len(candidates) > 1 and fold is None:
                raise ValueError("AMBIGUOUS_LOCAL_TIME_REQUIRES_FOLD")
            if fold not in (None, 0, 1):
                raise ValueError("INVALID_FOLD")
            selected = [c for c in candidates if fold is None or c.fold == fold]
            if len(selected) != 1:
                raise ValueError("INVALID_FOLD")
            return selected[0].astimezone(timezone.utc)
        a, b = select(starts, start_fold, "start"), select(ends, end_fold, "end")
        if b <= a:
            raise ValueError("SESSION_INTERVAL")
        return cls(market_id, trading_date, session_id, session_type, timezone_name,
                   local_start, local_end, a, b, is_overnight, start_fold, end_fold)


@dataclass(frozen=True)
class UnitDefinition:
    unit_id: str
    dimension: str
    symbol: str
    canonical_unit: str
    scale: Decimal
    precision: int
    rounding_mode: str
    applicable_market: str
    applicable_asset_type: str
    applicable_field: str
    evidence_rule_id: str | None
    effective_from: str | None = None
    effective_to: str | None = None
    currency: str | None = None

    def __post_init__(self):
        if not all((self.unit_id, self.dimension, self.symbol, self.canonical_unit,
                    self.applicable_market, self.applicable_asset_type, self.applicable_field)):
            raise ValueError("UNIT_SCOPE_REQUIRED")
        if type(self.scale) is not Decimal or not self.scale.is_finite() or self.scale <= 0:
            raise ValueError("UNIT_SCALE")
        if type(self.precision) is not int or not 0 <= self.precision <= 18:
            raise ValueError("UNIT_PRECISION")
        if self.rounding_mode not in {"ROUND_HALF_EVEN", "ROUND_HALF_UP"}:
            raise ValueError("ROUNDING_MODE")
        if self.effective_from is not None:
            date.fromisoformat(self.effective_from)
        if self.effective_to is not None:
            date.fromisoformat(self.effective_to)
        if self.effective_from and self.effective_to and self.effective_to <= self.effective_from:
            raise ValueError("UNIT_EFFECTIVE_INTERVAL")
        if self.dimension in {"money", "price"} and (self.currency is None or len(self.currency) != 3 or not self.currency.isalpha() or not self.currency.isupper()):
            raise ValueError("UNIT_CURRENCY_REQUIRED")


def convert_unit(value: Decimal, source: UnitDefinition, target: UnitDefinition,
                 evidence: dict[str, EvidenceRule], *, as_of: str) -> Decimal:
    day = date.fromisoformat(as_of)
    if type(value) is not Decimal or not value.is_finite():
        raise ValueError("UNIT_VALUE")
    if source.dimension != target.dimension or source.canonical_unit != target.canonical_unit:
        raise ValueError("UNIT_DIMENSION_MISMATCH")
    if source.currency != target.currency:
        raise ValueError("UNIT_CURRENCY_MISMATCH")
    if source.applicable_field != target.applicable_field:
        raise ValueError("UNIT_FIELD_MISMATCH")
    for item in (source, target):
        rule = evidence.get(item.evidence_rule_id or "")
        if rule is None or not rule.verified:
            raise ValueError("UNIT_EVIDENCE_NOT_VERIFIED")
        if rule.applicable_market not in {"GLOBAL", item.applicable_market} or rule.applicable_asset_type not in {"ALL", item.applicable_asset_type}:
            raise ValueError("UNIT_EVIDENCE_SCOPE_MISMATCH")
        if rule.applicable_field not in {None, "ALL", item.applicable_field}:
            raise ValueError("UNIT_EVIDENCE_SCOPE_MISMATCH")
        if item.effective_from and day < date.fromisoformat(item.effective_from) or item.effective_to and day >= date.fromisoformat(item.effective_to):
            raise ValueError("UNIT_NOT_EFFECTIVE")
    rounding = ROUND_HALF_EVEN if target.rounding_mode == "ROUND_HALF_EVEN" else ROUND_HALF_UP
    quantum = Decimal(1).scaleb(-target.precision)
    return (value * source.scale / target.scale).quantize(quantum, rounding=rounding)


def split_adjusted(price: Decimal, volume: Decimal, ratio: Decimal) -> tuple[Decimal, Decimal]:
    """M2.1 synthetic internal policy only; one new share ratio units per old share."""
    if any(type(x) is not Decimal or not x.is_finite() or x <= 0 for x in (price, ratio)):
        raise ValueError("SPLIT_INPUT")
    if type(volume) is not Decimal or not volume.is_finite() or volume < 0:
        raise ValueError("SPLIT_INPUT")
    return price / ratio, volume * ratio

@dataclass(frozen=True)
class SyntheticSplitEvent:
    event_id: str
    ex_date: str
    available_at: str | None
    ratio: Decimal
    revision_id: str

    def __post_init__(self):
        if not self.event_id or not self.revision_id:
            raise ValueError("SPLIT_EVENT_ID")
        date.fromisoformat(self.ex_date)
        if self.available_at is not None:
            available = datetime.fromisoformat(self.available_at.replace("Z", "+00:00"))
            if available.tzinfo is None or available.utcoffset() is None:
                raise ValueError("SPLIT_AVAILABLE_TIMEZONE_REQUIRED")
        if type(self.ratio) is not Decimal or not self.ratio.is_finite() or self.ratio <= 0:
            raise ValueError("SPLIT_EVENT_RATIO")


def adjust_split_bar_to_basis(*, row_date: str, basis_date: str, as_of: str,
                              price: Decimal, volume: Decimal,
                              events: Iterable[SyntheticSplitEvent]) -> tuple[Decimal, Decimal, tuple[str, ...]]:
    """Internal synthetic policy: adjust pre-event rows to an explicit later basis.

    Only split events with ex_date in (row_date, basis_date] and known by `as_of`
    contribute. Unknown availability fails closed; this utility does not represent
    any exchange or vendor adjustment convention.
    """
    row_day, basis_day = date.fromisoformat(row_date), date.fromisoformat(basis_date)
    cutoff = datetime.fromisoformat(as_of.replace("Z", "+00:00"))
    if cutoff.tzinfo is None or cutoff.utcoffset() is None:
        raise ValueError("AS_OF_TIMEZONE_REQUIRED")
    if type(price) is not Decimal or not price.is_finite() or price <= 0 or type(volume) is not Decimal or not volume.is_finite() or volume < 0:
        raise ValueError("SPLIT_INPUT")
    grouped: dict[str, list[SyntheticSplitEvent]] = {}
    revision_ids = set()
    for event in events:
        if event.revision_id in revision_ids:
            raise ValueError("DUPLICATE_SPLIT_REVISION")
        revision_ids.add(event.revision_id)
        if event.available_at is None:
            raise ValueError("PIT_UNKNOWN_AVAILABLE_AT")
        grouped.setdefault(event.event_id, []).append(event)
    selected = []
    for history in grouped.values():
        ordered = sorted(history, key=lambda item: datetime.fromisoformat(item.available_at.replace("Z", "+00:00")))
        times = [datetime.fromisoformat(item.available_at.replace("Z", "+00:00")) for item in ordered]
        if any(a >= b for a, b in zip(times, times[1:])):
            raise ValueError("SPLIT_REVISION_ORDER")
        visible = [item for item, available in zip(ordered, times) if available <= cutoff]
        if visible:
            selected.append(visible[-1])
    factor = Decimal("1")
    used = []
    for event in sorted(selected, key=lambda item: (item.ex_date, item.event_id, item.revision_id)):
        event_day = date.fromisoformat(event.ex_date)
        if row_day < event_day <= basis_day:
            factor *= event.ratio
            used.append(event.revision_id)
    return price / factor, volume * factor, tuple(used)
