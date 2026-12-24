"""Evidence-scoped M2.1 financial semantics contracts; synthetic-safe and additive to M2."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timezone
from decimal import Decimal, ROUND_HALF_EVEN, ROUND_HALF_UP, localcontext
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


@dataclass(frozen=True)
class SyntheticCapitalActionRevision:
    """Synthetic normalized terms for one composite ex-date event.

    `post_event_share_ratio` is new shares per old share (2 for a 2-for-1
    split, 0.5 for a 1-for-2 consolidation, 1.5 for 50% bonus/transfer).
    Rights shares are additional to that ratio. Terms are an internal synthetic
    model, not an exchange or provider specification.
    """
    event_id: str
    source_id: str
    revision_id: str
    action_type: str
    ex_date: str
    available_at: str | None
    reference_close: Decimal
    currency: str
    cash_per_old_share: Decimal = Decimal("0")
    post_event_share_ratio: Decimal = Decimal("1")
    rights_ratio: Decimal = Decimal("0")
    subscription_price: Decimal = Decimal("0")
    method_version: str = "synthetic-terp-v1"
    announced_at: str | None = None
    revised_at: str | None = None

    def __post_init__(self):
        if not self.event_id or not self.source_id or not self.revision_id or not self.method_version:
            raise ValueError("ACTION_ID_REQUIRED")
        if self.action_type not in {"CASH_DIVIDEND", "RIGHTS_ISSUE", "BONUS", "CAPITALIZATION", "SPLIT", "REVERSE_SPLIT", "COMBINED"}:
            raise ValueError("ACTION_TYPE")
        date.fromisoformat(self.ex_date)
        if self.available_at is not None:
            stamp = datetime.fromisoformat(self.available_at.replace("Z", "+00:00"))
            if stamp.tzinfo is None or stamp.utcoffset() is None:
                raise ValueError("ACTION_AVAILABLE_TIMEZONE_REQUIRED")
        announced = None
        if self.announced_at is not None:
            announced = datetime.fromisoformat(self.announced_at.replace("Z", "+00:00"))
            if announced.tzinfo is None or announced.utcoffset() is None:
                raise ValueError("ACTION_ANNOUNCED_TIMEZONE_REQUIRED")
        if announced is not None and self.available_at is not None and stamp < announced:
            raise ValueError("ACTION_AVAILABLE_BEFORE_ANNOUNCEMENT")
        if self.revised_at is not None:
            revised = datetime.fromisoformat(self.revised_at.replace("Z", "+00:00"))
            if revised.tzinfo is None or revised.utcoffset() is None:
                raise ValueError("ACTION_REVISED_TIMEZONE_REQUIRED")
            if announced is not None and revised < announced:
                raise ValueError("ACTION_REVISION_BEFORE_ANNOUNCEMENT")
            if self.available_at is not None and stamp < revised:
                raise ValueError("ACTION_AVAILABLE_BEFORE_REVISION")
        if not re_currency(self.currency):
            raise ValueError("ACTION_CURRENCY")
        if type(self.reference_close) is not Decimal or not self.reference_close.is_finite() or self.reference_close <= 0:
            raise ValueError("ACTION_REFERENCE_CLOSE")
        if type(self.cash_per_old_share) is not Decimal or not self.cash_per_old_share.is_finite() or self.cash_per_old_share < 0:
            raise ValueError("ACTION_CASH")
        if type(self.post_event_share_ratio) is not Decimal or not self.post_event_share_ratio.is_finite() or self.post_event_share_ratio <= 0:
            raise ValueError("ACTION_SHARE_RATIO")
        if type(self.rights_ratio) is not Decimal or not self.rights_ratio.is_finite() or self.rights_ratio < 0:
            raise ValueError("ACTION_RIGHTS_RATIO")
        if type(self.subscription_price) is not Decimal or not self.subscription_price.is_finite() or self.subscription_price < 0:
            raise ValueError("ACTION_SUBSCRIPTION_PRICE")
        if self.rights_ratio == 0 and self.subscription_price != 0:
            raise ValueError("ACTION_SUBSCRIPTION_WITHOUT_RIGHTS")
        if self.action_type == "CASH_DIVIDEND" and (self.cash_per_old_share <= 0 or self.post_event_share_ratio != 1 or self.rights_ratio != 0):
            raise ValueError("CASH_ACTION_TERMS")
        if self.action_type == "RIGHTS_ISSUE" and (self.rights_ratio <= 0 or self.post_event_share_ratio != 1 or self.cash_per_old_share != 0):
            raise ValueError("RIGHTS_ACTION_TERMS")
        if self.action_type in {"BONUS", "CAPITALIZATION"} and (self.post_event_share_ratio <= 1 or self.rights_ratio != 0 or self.cash_per_old_share != 0):
            raise ValueError("SHARE_DISTRIBUTION_TERMS")
        if self.action_type == "SPLIT" and (self.post_event_share_ratio <= 1 or self.rights_ratio != 0 or self.cash_per_old_share != 0):
            raise ValueError("SPLIT_TERMS")
        if self.action_type == "REVERSE_SPLIT" and (self.post_event_share_ratio >= 1 or self.rights_ratio != 0 or self.cash_per_old_share != 0):
            raise ValueError("REVERSE_SPLIT_TERMS")
        if self.action_type == "COMBINED" and self.cash_per_old_share == 0 and self.rights_ratio == 0 and self.post_event_share_ratio == 1:
            raise ValueError("COMBINED_ACTION_EMPTY")


def synthetic_revision_from_standard_action(action, *, reference_close: Decimal,
                                            currency: str,
                                            method_version: str = "synthetic-terp-v1") -> SyntheticCapitalActionRevision:
    """Adapt the existing M2 CorporateAction; fail closed on legacy ambiguity."""
    if not getattr(action, "calculation_terms_explicit", False):
        raise ValueError("ACTION_TERMS_UNKNOWN")
    if not action.ex_date:
        raise ValueError("ACTION_EX_DATE_REQUIRED")
    kind = action.action_type
    cash = Decimal("0")
    post_share_ratio = Decimal("1")
    rights_ratio = Decimal("0")
    subscription = Decimal("0")
    if kind == "CASH_DIVIDEND":
        cash = action.cash_per_share
    elif kind == "RIGHTS_ISSUE":
        rights_ratio = action.ratio
        subscription = action.subscription_price
    elif kind in {"BONUS", "CAPITALIZATION"}:
        post_share_ratio = Decimal("1") + action.ratio
    elif kind in {"SPLIT", "REVERSE_SPLIT"}:
        post_share_ratio = action.ratio
    elif kind == "COMBINED":
        cash = action.cash_per_share or Decimal("0")
        post_share_ratio = action.ratio
        rights_ratio = action.rights_ratio or Decimal("0")
        subscription = action.subscription_price or Decimal("0")
    else:
        raise ValueError("ACTION_TYPE_UNSUPPORTED")
    if action.currency is not None and action.currency != currency:
        raise ValueError("ACTION_CURRENCY_MISMATCH")
    return SyntheticCapitalActionRevision(
        event_id=action.action_id,
        source_id=action.provenance.source_id,
        revision_id=f"{action.action_id}:r{action.revision}",
        action_type=kind,
        ex_date=action.ex_date,
        available_at=action.available_at,
        reference_close=reference_close,
        currency=currency,
        cash_per_old_share=cash,
        post_event_share_ratio=post_share_ratio,
        rights_ratio=rights_ratio,
        subscription_price=subscription,
        method_version=method_version,
        announced_at=action.announced_at,
        revised_at=action.revised_at,
    )


def re_currency(value: str) -> bool:
    return isinstance(value, str) and len(value) == 3 and value.isalpha() and value.isupper()


class AdjustmentMode(str, Enum):
    RAW = "RAW"
    FORWARD_TO_BASIS = "FORWARD_TO_BASIS"
    BACKWARD_TO_ORIGIN = "BACKWARD_TO_ORIGIN"


@dataclass(frozen=True)
class SyntheticAdjustmentResult:
    price: Decimal
    mode: AdjustmentMode
    basis_date: str
    as_of: str
    precision: int
    rounding_mode: str
    method_versions: tuple[str, ...]
    lineage: tuple[tuple[str, str, str, Decimal], ...]


def synthetic_action_factor(event: SyntheticCapitalActionRevision, *, precision: int = 8,
                            rounding_mode: str = "ROUND_HALF_UP") -> Decimal:
    """Internal theoretical ex-price factor; not a market-wide adjustment rule."""
    if type(precision) is not int or not 0 <= precision <= 18:
        raise ValueError("FACTOR_PRECISION")
    if rounding_mode not in {"ROUND_HALF_EVEN", "ROUND_HALF_UP"}:
        raise ValueError("ROUNDING_MODE")
    with localcontext() as context:
        context.prec = 80
        denominator = event.reference_close * (event.post_event_share_ratio + event.rights_ratio)
        numerator = (event.reference_close - event.cash_per_old_share
                     + event.rights_ratio * event.subscription_price)
        raw_factor = numerator / denominator if denominator != 0 else Decimal("0")
    if denominator <= 0 or numerator <= 0:
        raise ValueError("ACTION_REFERENCE_FACTOR_RANGE")
    rounding = ROUND_HALF_EVEN if rounding_mode == "ROUND_HALF_EVEN" else ROUND_HALF_UP
    return raw_factor.quantize(Decimal(1).scaleb(-precision), rounding=rounding)


def adjust_bar_price(*, row_date: str, basis_date: str, as_of: str, price: Decimal,
                     currency: str, mode: AdjustmentMode,
                     events: Iterable[SyntheticCapitalActionRevision],
                     precision: int = 8, rounding_mode: str = "ROUND_HALF_UP",
                     selected_source_by_event: dict[str, str] | None = None
                     ) -> SyntheticAdjustmentResult:
    """Compute raw/forward-to-basis/backward-to-origin synthetic price views.

    Forward multiplies rows before each event by its theoretical factor through
    `basis_date`. Backward divides rows after each event by its factor relative
    to `basis_date`. Both are explicit internal names and do not imply a vendor
    convention. PIT selects at most one visible revision per event.
    """
    row_day, basis_day = date.fromisoformat(row_date), date.fromisoformat(basis_date)
    cutoff = datetime.fromisoformat(as_of.replace("Z", "+00:00"))
    if cutoff.tzinfo is None or cutoff.utcoffset() is None:
        raise ValueError("AS_OF_TIMEZONE_REQUIRED")
    if type(price) is not Decimal or not price.is_finite() or price <= 0:
        raise ValueError("ADJUSTMENT_PRICE")
    if not re_currency(currency):
        raise ValueError("ADJUSTMENT_CURRENCY")
    if not isinstance(mode, AdjustmentMode):
        raise ValueError("ADJUSTMENT_MODE")
    if type(precision) is not int or not 0 <= precision <= 18:
        raise ValueError("FACTOR_PRECISION")
    if rounding_mode not in {"ROUND_HALF_EVEN", "ROUND_HALF_UP"}:
        raise ValueError("ROUNDING_MODE")
    if mode is AdjustmentMode.RAW:
        return SyntheticAdjustmentResult(price, mode, basis_date, as_of, precision,
                                         rounding_mode, (), ())
    grouped: dict[tuple[str, str], list[SyntheticCapitalActionRevision]] = {}
    seen_revisions = set()
    for item in events:
        if item.revision_id in seen_revisions:
            raise ValueError("DUPLICATE_ACTION_REVISION")
        seen_revisions.add(item.revision_id)
        if item.currency != currency:
            raise ValueError("ACTION_CURRENCY_MISMATCH")
        if item.available_at is None:
            raise ValueError("PIT_UNKNOWN_AVAILABLE_AT")
        grouped.setdefault((item.event_id, item.source_id), []).append(item)
    selected = []
    visible_by_event: dict[str, list[SyntheticCapitalActionRevision]] = {}
    for (event_id, _source_id), history in grouped.items():
        ordered = sorted(history, key=lambda item: datetime.fromisoformat(item.available_at.replace("Z", "+00:00")))
        timestamps = [datetime.fromisoformat(item.available_at.replace("Z", "+00:00")) for item in ordered]
        if any(left >= right for left, right in zip(timestamps, timestamps[1:])):
            raise ValueError("ACTION_REVISION_ORDER")
        visible = [item for item, timestamp in zip(ordered, timestamps) if timestamp <= cutoff]
        if visible:
            visible_by_event.setdefault(event_id, []).append(visible[-1])
    for event_id, candidates in visible_by_event.items():
        if len(candidates) > 1:
            selected_source = (selected_source_by_event or {}).get(event_id)
            matches = [candidate for candidate in candidates if candidate.source_id == selected_source]
            if len(matches) != 1:
                raise ValueError("ACTION_SOURCE_CONFLICT")
            selected.append(matches[0])
        else:
            selected.append(candidates[0])
    applicable = []
    for item in selected:
        ex_day = date.fromisoformat(item.ex_date)
        if mode is AdjustmentMode.FORWARD_TO_BASIS:
            use = row_day < ex_day <= basis_day
        else:
            use = basis_day < ex_day <= row_day
        if use:
            applicable.append(item)
    ex_dates = [item.ex_date for item in applicable]
    if len(ex_dates) != len(set(ex_dates)):
        raise ValueError("ACTION_SAME_EX_DATE_REQUIRES_COMPOSITE")
    methods = tuple(sorted({item.method_version for item in applicable}))
    if len(methods) > 1:
        raise ValueError("ADJUSTMENT_METHOD_VERSION_MISMATCH")
    result = price
    lineage = []
    for item in sorted(applicable, key=lambda value: (value.ex_date, value.event_id)):
        if mode is AdjustmentMode.FORWARD_TO_BASIS:
            divide = False
        else:
            divide = True
        factor = synthetic_action_factor(item, precision=precision, rounding_mode=rounding_mode)
        with localcontext() as context:
            context.prec = 80
            result = result / factor if divide else result * factor
        lineage.append((item.event_id, item.source_id, item.revision_id, factor))
    rounding = ROUND_HALF_EVEN if rounding_mode == "ROUND_HALF_EVEN" else ROUND_HALF_UP
    result = result.quantize(Decimal(1).scaleb(-precision), rounding=rounding)
    return SyntheticAdjustmentResult(result, mode, basis_date, as_of, precision,
                                     rounding_mode, methods, tuple(lineage))
