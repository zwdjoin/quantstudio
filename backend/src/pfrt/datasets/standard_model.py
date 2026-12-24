"""Versioned, vendor-neutral financial data contracts (M2, synthetic-safe).

This module is a canonical model contract, not a Center persistence adapter. It
deliberately keeps raw observations, normalized observations and adjudications
as separate immutable records. Unknown units and availability times never gain
verified/PIT status by inference.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from enum import Enum
import hashlib
import json
import re
from types import MappingProxyType
from typing import Any, Iterable, Mapping
from zoneinfo import ZoneInfo

SCHEMA_VERSION = 1
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")


class UnitState(str, Enum):
    VERIFIED = "VERIFIED"
    UNKNOWN = "UNKNOWN"


class DataQuality(str, Enum):
    VALID = "VALID"
    QUARANTINED = "QUARANTINED"


def _id(value: str, field: str) -> str:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError(f"{field}_ID")
    return value


def _date(value: str, field: str) -> date:
    if not isinstance(value, str):
        raise ValueError(f"{field}_DATE")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{field}_DATE") from exc
    if parsed.isoformat() != value:
        raise ValueError(f"{field}_DATE")
    return parsed


def _time(value: str | None, field: str, *, required: bool = True) -> datetime | None:
    if value is None and not required:
        return None
    if not isinstance(value, str):
        raise ValueError(f"{field}_REQUIRED")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field}_INVALID") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field}_TIMEZONE_REQUIRED")
    return parsed.astimezone(timezone.utc)


def _freeze(value: Any) -> Any:
    if isinstance(value, Mapping):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item) for item in value)
    return value


def _plain(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_plain(item) for item in value]
    return value


def _assert_no_sensitive_locator(value: Any) -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            if isinstance(key, str) and re.search(r"token|password|secret|credential", key, re.IGNORECASE):
                raise ValueError("RAW_PAYLOAD_CREDENTIAL_FIELD")
            _assert_no_sensitive_locator(child)
    elif isinstance(value, (list, tuple)):
        for child in value:
            _assert_no_sensitive_locator(child)
    elif isinstance(value, str):
        if (value.startswith(("/Users/", "/home/", "/Volumes/", "/workspace/"))
                or re.match(r"^[A-Za-z]:[\\/]", value)
                or re.search(r"[?&](?:token|password|secret|credential)=", value, re.IGNORECASE)):
            raise ValueError("RAW_PAYLOAD_LOCAL_PATH_OR_CREDENTIAL")


@dataclass(frozen=True)
class Market:
    market_id: str
    exchange_id: str
    timezone: str
    currency: str

    def __post_init__(self) -> None:
        _id(self.market_id, "MARKET")
        _id(self.exchange_id, "EXCHANGE")
        try:
            ZoneInfo(self.timezone)
        except (TypeError, ValueError) as exc:
            raise ValueError("MARKET_TIMEZONE") from exc
        if not re.fullmatch(r"[A-Z]{3}", self.currency):
            raise ValueError("MARKET_CURRENCY")


@dataclass(frozen=True)
class InstrumentAlias:
    symbol: str
    market_id: str
    valid_from: str
    valid_to: str | None = None
    source_id: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.symbol, str) or not self.symbol:
            raise ValueError("ALIAS_SYMBOL")
        _id(self.market_id, "MARKET")
        start = _date(self.valid_from, "ALIAS_FROM")
        end = _date(self.valid_to, "ALIAS_TO") if self.valid_to is not None else None
        if end is not None and end <= start:
            raise ValueError("ALIAS_INTERVAL")
        if self.source_id is not None:
            _id(self.source_id, "SOURCE")


@dataclass(frozen=True)
class InstrumentName:
    name: str
    valid_from: str
    valid_to: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("INSTRUMENT_NAME")
        start = _date(self.valid_from, "NAME_FROM")
        end = _date(self.valid_to, "NAME_TO") if self.valid_to is not None else None
        if end is not None and end <= start:
            raise ValueError("NAME_INTERVAL")


@dataclass(frozen=True)
class Instrument:
    instrument_id: str
    market_id: str
    security_type: str
    currency: str
    listing_date: str
    delisting_date: str | None = None
    status: str = "ACTIVE"
    name: str | None = None
    aliases: tuple[InstrumentAlias, ...] = ()
    names: tuple[InstrumentName, ...] = ()

    def __post_init__(self) -> None:
        _id(self.instrument_id, "INSTRUMENT")
        _id(self.market_id, "MARKET")
        if self.security_type not in {"EQUITY", "INDEX", "ETF", "FUND", "BOND", "FUTURE", "OTHER"}:
            raise ValueError("SECURITY_TYPE")
        if not re.fullmatch(r"[A-Z]{3}", self.currency):
            raise ValueError("INSTRUMENT_CURRENCY")
        start = _date(self.listing_date, "LISTING")
        end = _date(self.delisting_date, "DELISTING") if self.delisting_date else None
        if end is not None and end <= start:
            raise ValueError("LISTING_INTERVAL")
        if self.status not in {"ACTIVE", "SUSPENDED", "DELISTED", "UNKNOWN"}:
            raise ValueError("INSTRUMENT_STATUS")
        if self.status == "DELISTED" and end is None:
            raise ValueError("DELISTED_DATE_REQUIRED")
        for alias in self.aliases:
            if alias.market_id != self.market_id:
                raise ValueError("ALIAS_MARKET_MISMATCH")
        intervals = sorted(((_date(item.valid_from, "NAME_FROM"),
                             _date(item.valid_to, "NAME_TO") if item.valid_to else None)
                            for item in self.names), key=lambda item: item[0])
        if any(previous[1] is None or previous[1] > current[0]
               for previous, current in zip(intervals, intervals[1:])):
            raise ValueError("NAME_OVERLAP")
        object.__setattr__(self, "aliases", tuple(self.aliases))
        object.__setattr__(self, "names", tuple(self.names))

    def name_at(self, on: str) -> str:
        _date(on, "NAME_QUERY")
        matches = [item.name for item in self.names
                   if item.valid_from <= on and (item.valid_to is None or on < item.valid_to)]
        if len(matches) != 1:
            raise ValueError("UNKNOWN_OR_AMBIGUOUS_INSTRUMENT_NAME")
        return matches[0]


def validate_instrument_set(instruments: Iterable[Instrument]) -> tuple[Instrument, ...]:
    """Reject duplicate stable IDs and overlapping source-scoped symbol mappings."""
    items = tuple(instruments)
    ids = [item.instrument_id for item in items]
    if len(ids) != len(set(ids)):
        raise ValueError("DUPLICATE_INSTRUMENT_ID")
    aliases: dict[tuple[str, str | None, str], list[tuple[date, date | None]]] = {}
    for item in items:
        for alias in item.aliases:
            key = (alias.market_id, alias.source_id, alias.symbol)
            aliases.setdefault(key, []).append((_date(alias.valid_from, "ALIAS_FROM"),
                                                _date(alias.valid_to, "ALIAS_TO") if alias.valid_to else None))
    for intervals in aliases.values():
        ordered = sorted(intervals, key=lambda interval: interval[0])
        for previous, current in zip(ordered, ordered[1:]):
            if previous[1] is None or previous[1] > current[0]:
                raise ValueError("ALIAS_OVERLAP")
    return items


@dataclass(frozen=True)
class TradingSession:
    start: str
    end: str
    timezone: str
    session_id: str

    def __post_init__(self) -> None:
        _id(self.session_id, "SESSION")
        try:
            a = datetime.fromisoformat(self.start.replace("Z", "+00:00"))
            b = datetime.fromisoformat(self.end.replace("Z", "+00:00"))
            zone = ZoneInfo(self.timezone)
        except (TypeError, ValueError) as exc:
            raise ValueError("SESSION_TIME") from exc
        if a.tzinfo is None or b.tzinfo is None or b <= a:
            raise ValueError("SESSION_INTERVAL")
        if a.astimezone(zone).utcoffset() != a.utcoffset() or b.astimezone(zone).utcoffset() != b.utcoffset():
            raise ValueError("SESSION_ZONE_OFFSET_MISMATCH")


@dataclass(frozen=True)
class TradingCalendarDay:
    calendar_id: str
    market_id: str
    trading_date: str
    is_trading_day: bool
    sessions: tuple[TradingSession, ...] = ()
    exception_code: str | None = None

    def __post_init__(self) -> None:
        _id(self.calendar_id, "CALENDAR")
        _id(self.market_id, "MARKET")
        _date(self.trading_date, "TRADING")
        if type(self.is_trading_day) is not bool:
            raise ValueError("TRADING_DAY_FLAG")
        if self.is_trading_day != bool(self.sessions):
            raise ValueError("TRADING_DAY_SESSIONS")
        ordered = sorted(self.sessions, key=lambda session: _time(session.start, "SESSION_START"))
        previous_end = None
        for session in ordered:
            start = datetime.fromisoformat(session.start.replace("Z", "+00:00"))
            end = datetime.fromisoformat(session.end.replace("Z", "+00:00"))
            if start.astimezone(ZoneInfo(session.timezone)).date().isoformat() != self.trading_date:
                raise ValueError("SESSION_TRADING_DATE")
            if previous_end is not None and start < previous_end:
                raise ValueError("SESSION_OVERLAP")
            previous_end = end
        object.__setattr__(self, "sessions", tuple(self.sessions))


@dataclass(frozen=True)
class Unit:
    state: UnitState
    code: str | None = None
    scale: Decimal | None = None
    precision: int | None = None

    def __post_init__(self) -> None:
        if self.state is UnitState.UNKNOWN:
            if self.code is not None or self.scale is not None or self.precision is not None:
                raise ValueError("UNKNOWN_UNIT_HAS_CLAIM")
            return
        if not isinstance(self.code, str) or not self.code:
            raise ValueError("VERIFIED_UNIT_CODE")
        if type(self.scale) is not Decimal or not self.scale.is_finite() or self.scale <= 0:
            raise ValueError("VERIFIED_UNIT_SCALE")
        if type(self.precision) is not int or not 0 <= self.precision <= 18:
            raise ValueError("VERIFIED_UNIT_PRECISION")

    @classmethod
    def unknown(cls) -> "Unit":
        return cls(UnitState.UNKNOWN)

    @classmethod
    def verified(cls, code: str, *, scale: str = "1", precision: int = 0) -> "Unit":
        try:
            factor = Decimal(scale)
        except InvalidOperation as exc:
            raise ValueError("VERIFIED_UNIT_SCALE") from exc
        return cls(UnitState.VERIFIED, code, factor, precision)


@dataclass(frozen=True)
class DataSource:
    source_id: str
    source_type: str
    authorization_state: str
    capabilities: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _id(self.source_id, "SOURCE")
        if self.authorization_state not in {"AUTHORIZED", "UNVERIFIED", "EXPIRED", "REVOKED", "SYNTHETIC"}:
            raise ValueError("AUTHORIZATION_STATE")
        object.__setattr__(self, "capabilities", tuple(self.capabilities))


@dataclass(frozen=True)
class DataSourceCapability:
    source_id: str
    market_ids: tuple[str, ...]
    security_types: tuple[str, ...]
    datasets: tuple[str, ...]
    historical_from: str | None
    historical_to: str | None
    update_cadence: str
    authorization_scope: tuple[str, ...]

    def __post_init__(self) -> None:
        _id(self.source_id, "SOURCE")
        for value in self.market_ids:
            _id(value, "MARKET")
        for value in (self.historical_from, self.historical_to):
            if value is not None:
                _date(value, "HISTORY")
        if self.historical_from and self.historical_to and self.historical_to < self.historical_from:
            raise ValueError("HISTORICAL_RANGE")
        if not self.update_cadence:
            raise ValueError("UPDATE_CADENCE")
        for name in ("market_ids", "security_types", "datasets", "authorization_scope"):
            object.__setattr__(self, name, tuple(getattr(self, name)))


@dataclass(frozen=True)
class RawObservation:
    source_id: str
    source_record_id: str
    ingestion_batch_id: str
    raw_schema_version: str
    ingested_at: str
    payload: Mapping[str, Any]

    def __post_init__(self) -> None:
        for value, name in ((self.source_id, "SOURCE"), (self.source_record_id, "SOURCE_RECORD"),
                            (self.ingestion_batch_id, "BATCH"), (self.raw_schema_version, "RAW_SCHEMA")):
            _id(value, name)
        _time(self.ingested_at, "INGESTED_AT")
        if not isinstance(self.payload, Mapping):
            raise ValueError("RAW_PAYLOAD")
        # Restrict to deterministic JSON scalars/arrays/objects; no host paths or objects.
        encoded = json.dumps(self.payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        snapshot = json.loads(encoded)
        _assert_no_sensitive_locator(snapshot)
        object.__setattr__(self, "payload", _freeze(snapshot))

    @property
    def payload_sha256(self) -> str:
        encoded = json.dumps(_plain(self.payload), sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True)
class DataProvenance:
    source_id: str
    source_record_id: str
    ingestion_batch_id: str
    raw_schema_version: str
    transformation_version: str
    ingested_at: str
    raw_locator: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        for value, name in ((self.source_id, "SOURCE"), (self.source_record_id, "SOURCE_RECORD"),
                            (self.ingestion_batch_id, "BATCH"), (self.raw_schema_version, "RAW_SCHEMA"),
                            (self.transformation_version, "TRANSFORMATION")):
            _id(value, name)
        _time(self.ingested_at, "INGESTED_AT")
        if self.raw_locator is not None:
            if not isinstance(self.raw_locator, str) or not re.fullmatch(
                    r"raw://batch/[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}", self.raw_locator):
                raise ValueError("RAW_LOCATOR_MUST_BE_OPAQUE_URI")


@dataclass(frozen=True)
class ObservationRevision:
    logical_key: str
    revision: int
    event_time: str
    available_at: str | None
    ingested_at: str
    revised_at: str | None
    valid_from: str | None
    valid_to: str | None
    value: Mapping[str, Any]
    provenance: DataProvenance
    units: Mapping[str, Unit]
    quality: DataQuality = DataQuality.VALID

    def __post_init__(self) -> None:
        _id(self.logical_key, "LOGICAL_KEY")
        if type(self.revision) is not int or self.revision < 1:
            raise ValueError("REVISION")
        event = _time(self.event_time, "EVENT_TIME")
        available = _time(self.available_at, "AVAILABLE_AT", required=False)
        ingested = _time(self.ingested_at, "INGESTED_AT")
        revised = _time(self.revised_at, "REVISED_AT", required=False)
        valid_from = _time(self.valid_from, "VALID_FROM", required=False)
        valid_to = _time(self.valid_to, "VALID_TO", required=False)
        if available is not None and available < event:
            raise ValueError("AVAILABLE_BEFORE_EVENT")
        if revised is not None and revised < ingested:
            raise ValueError("REVISED_BEFORE_INGESTED")
        if valid_from and valid_to and valid_to <= valid_from:
            raise ValueError("VALID_INTERVAL")
        if not isinstance(self.value, Mapping) or not isinstance(self.units, Mapping):
            raise ValueError("OBSERVATION_PAYLOAD")
        encoded = json.dumps(self.value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        value_snapshot = json.loads(encoded)
        _assert_no_sensitive_locator(value_snapshot)
        if any(not isinstance(unit, Unit) for unit in self.units.values()):
            raise ValueError("OBSERVATION_UNIT")
        if not isinstance(self.quality, DataQuality):
            raise ValueError("OBSERVATION_QUALITY")
        if _time(self.provenance.ingested_at, "PROVENANCE_INGESTED_AT") != ingested:
            raise ValueError("PROVENANCE_INGESTED_AT_MISMATCH")
        object.__setattr__(self, "value", _freeze(value_snapshot))
        object.__setattr__(self, "units", _freeze(self.units))

    @property
    def pit_eligible(self) -> bool:
        return self.available_at is not None and bool(self.units) and all(
            u.state is UnitState.VERIFIED for u in self.units.values()
        )


@dataclass(frozen=True)
class DailyBar:
    instrument_id: str
    trading_date: str
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal
    amount: Decimal
    currency: str
    price_unit: Unit
    volume_unit: Unit
    amount_unit: Unit
    provenance: DataProvenance

    def __post_init__(self) -> None:
        _id(self.instrument_id, "INSTRUMENT")
        _date(self.trading_date, "TRADING")
        if not re.fullmatch(r"[A-Z]{3}", self.currency):
            raise ValueError("BAR_CURRENCY")
        if any(type(x) is not Decimal or not x.is_finite() for x in (self.open, self.high, self.low, self.close, self.volume, self.amount)):
            raise ValueError("BAR_DECIMAL")
        if min(self.open, self.high, self.low, self.close) <= 0 or self.volume < 0 or self.amount < 0:
            raise ValueError("BAR_RANGE")
        if not self.low <= min(self.open, self.close) <= max(self.open, self.close) <= self.high:
            raise ValueError("OHLC_RELATION")
        if any(not isinstance(u, Unit) for u in (self.price_unit, self.volume_unit, self.amount_unit)):
            raise ValueError("BAR_UNITS")


@dataclass(frozen=True)
class FinancialStatement:
    instrument_id: str
    period_start: str
    period_end: str
    statement_type: str
    scope: str
    accounting_basis: str
    currency: str
    unit: Unit
    value: Decimal
    event_time: str
    published_at: str
    available_at: str | None
    revision: int
    provenance: DataProvenance

    def __post_init__(self) -> None:
        _id(self.instrument_id, "INSTRUMENT")
        if _date(self.period_start, "PERIOD_START") > _date(self.period_end, "PERIOD_END"):
            raise ValueError("REPORTING_PERIOD")
        if self.scope not in {"CONSOLIDATED", "PARENT", "UNKNOWN"}:
            raise ValueError("STATEMENT_SCOPE")
        if not self.statement_type or not self.accounting_basis:
            raise ValueError("STATEMENT_DIMENSION")
        if not re.fullmatch(r"[A-Z]{3}", self.currency) or type(self.value) is not Decimal or not self.value.is_finite():
            raise ValueError("STATEMENT_VALUE")
        event = _time(self.event_time, "EVENT_TIME")
        published = _time(self.published_at, "PUBLISHED_AT")
        available = _time(self.available_at, "AVAILABLE_AT", required=False)
        if published < event or available is not None and available < published:
            raise ValueError("STATEMENT_PIT_ORDER")
        if type(self.revision) is not int or self.revision < 1:
            raise ValueError("REVISION")
        if not isinstance(self.unit, Unit):
            raise ValueError("STATEMENT_UNIT")


@dataclass(frozen=True)
class IntradayBar:
    instrument_id: str
    interval_start: str
    interval_end: str
    frequency_seconds: int
    complete: bool
    timezone: str
    bar: DailyBar

    def __post_init__(self) -> None:
        start = _time(self.interval_start, "INTERVAL_START")
        end = _time(self.interval_end, "INTERVAL_END")
        if type(self.frequency_seconds) is not int or self.frequency_seconds <= 0 or (end - start).total_seconds() != self.frequency_seconds:
            raise ValueError("BAR_INTERVAL_FREQUENCY")
        if type(self.complete) is not bool:
            raise ValueError("BAR_COMPLETENESS")
        if self.instrument_id != self.bar.instrument_id:
            raise ValueError("BAR_INSTRUMENT_MISMATCH")
        raw_start = datetime.fromisoformat(self.interval_start.replace("Z", "+00:00"))
        try:
            zone = ZoneInfo(self.timezone)
        except (TypeError, ValueError) as exc:
            raise ValueError("BAR_TIMEZONE") from exc
        if raw_start.astimezone(zone).date().isoformat() != self.bar.trading_date:
            raise ValueError("BAR_TRADING_DATE_MISMATCH")
        if raw_start.astimezone(zone).utcoffset() != raw_start.utcoffset():
            raise ValueError("BAR_TIMEZONE_OFFSET_MISMATCH")


@dataclass(frozen=True)
class CorporateAction:
    action_id: str
    instrument_id: str
    action_type: str
    announced_at: str
    effective_date: str
    available_at: str | None
    revision: int
    provenance: DataProvenance
    cash_per_share: Decimal | None = None
    ratio: Decimal | None = None
    currency: str | None = None
    record_date: str | None = None
    ex_date: str | None = None
    pay_date: str | None = None
    event_time: str | None = None
    revised_at: str | None = None
    ratio_semantics: str | None = None
    subscription_price: Decimal | None = None
    rights_ratio: Decimal | None = None

    def __post_init__(self) -> None:
        _id(self.action_id, "ACTION")
        _id(self.instrument_id, "INSTRUMENT")
        if self.action_type not in {"CASH_DIVIDEND", "BONUS", "CAPITALIZATION", "RIGHTS_ISSUE", "SPLIT", "REVERSE_SPLIT", "COMBINED", "OTHER"}:
            raise ValueError("ACTION_TYPE")
        _time(self.announced_at, "ANNOUNCED_AT")
        announced = _time(self.announced_at, "ANNOUNCED_AT")
        available = _time(self.available_at, "AVAILABLE_AT", required=False)
        if available is not None and available < announced:
            raise ValueError("ACTION_PIT_ORDER")
        event_time = _time(self.event_time, "EVENT_TIME", required=False)
        revised_at = _time(self.revised_at, "REVISED_AT", required=False)
        if revised_at is not None and revised_at < announced:
            raise ValueError("ACTION_REVISION_BEFORE_ANNOUNCEMENT")
        if revised_at is not None and available is not None and available < revised_at:
            raise ValueError("ACTION_AVAILABLE_BEFORE_REVISION")
        _date(self.effective_date, "EFFECTIVE")
        for field_name, value in (("RECORD", self.record_date), ("EX", self.ex_date), ("PAY", self.pay_date)):
            if value is not None:
                _date(value, field_name)
        if type(self.revision) is not int or self.revision < 1:
            raise ValueError("REVISION")
        if self.cash_per_share is not None and (type(self.cash_per_share) is not Decimal or not self.cash_per_share.is_finite() or self.cash_per_share < 0):
            raise ValueError("ACTION_CASH")
        if self.ratio is not None and (type(self.ratio) is not Decimal or not self.ratio.is_finite() or self.ratio <= 0):
            raise ValueError("ACTION_RATIO")
        if self.rights_ratio is not None and (type(self.rights_ratio) is not Decimal or not self.rights_ratio.is_finite() or self.rights_ratio < 0):
            raise ValueError("ACTION_RIGHTS_RATIO")
        if self.action_type != "COMBINED" and self.rights_ratio is not None:
            raise ValueError("ACTION_RIGHTS_RATIO_UNEXPECTED")
        if self.action_type in {"SPLIT", "REVERSE_SPLIT", "BONUS", "CAPITALIZATION", "RIGHTS_ISSUE", "COMBINED"} and self.ratio is None:
            raise ValueError("ACTION_RATIO_REQUIRED")
        expected_ratio_semantics = {
            "RIGHTS_ISSUE": "RIGHTS_PER_OLD_SHARE",
            "BONUS": "ADDITIONAL_SHARES_PER_OLD_SHARE",
            "CAPITALIZATION": "ADDITIONAL_SHARES_PER_OLD_SHARE",
            "SPLIT": "POST_EVENT_SHARES_PER_OLD_SHARE",
            "REVERSE_SPLIT": "POST_EVENT_SHARES_PER_OLD_SHARE",
            "COMBINED": "POST_EVENT_SHARES_PER_OLD_SHARE",
        }.get(self.action_type)
        if self.ratio_semantics is not None and expected_ratio_semantics is not None and self.ratio_semantics != expected_ratio_semantics:
            raise ValueError("ACTION_RATIO_SEMANTICS_REQUIRED")
        if expected_ratio_semantics is None and self.ratio_semantics is not None:
            raise ValueError("ACTION_RATIO_SEMANTICS_UNEXPECTED")
        if self.action_type == "CASH_DIVIDEND" and (self.cash_per_share is None or not self.currency):
            raise ValueError("ACTION_CASH_REQUIRED")
        if self.action_type == "CASH_DIVIDEND" and self.ratio not in (None, Decimal("1")):
            raise ValueError("ACTION_CONTRADICTORY_FIELDS")
        if self.action_type in {"SPLIT", "REVERSE_SPLIT", "BONUS", "CAPITALIZATION", "RIGHTS_ISSUE"} and self.cash_per_share not in (None, Decimal("0")):
            raise ValueError("ACTION_CONTRADICTORY_FIELDS")
        if self.action_type == "SPLIT" and self.ratio is not None and self.ratio <= 1:
            raise ValueError("SPLIT_RATIO_RANGE")
        if self.action_type == "REVERSE_SPLIT" and self.ratio is not None and self.ratio >= 1:
            raise ValueError("REVERSE_SPLIT_RATIO_RANGE")
        if self.action_type == "RIGHTS_ISSUE":
            if self.subscription_price is not None and (type(self.subscription_price) is not Decimal or not self.subscription_price.is_finite() or self.subscription_price < 0):
                raise ValueError("ACTION_SUBSCRIPTION_PRICE")
            if self.subscription_price is not None and not self.currency:
                raise ValueError("ACTION_SUBSCRIPTION_CURRENCY_REQUIRED")
        elif self.action_type == "COMBINED":
            has_rights = self.rights_ratio not in (None, Decimal("0"))
            if has_rights and (self.subscription_price is None or type(self.subscription_price) is not Decimal
                               or not self.subscription_price.is_finite() or self.subscription_price < 0
                               or not self.currency):
                raise ValueError("ACTION_SUBSCRIPTION_PRICE_REQUIRED")
            if not has_rights and self.subscription_price is not None:
                raise ValueError("ACTION_SUBSCRIPTION_WITHOUT_RIGHTS")
            if self.cash_per_share not in (None, Decimal("0")) and not self.currency:
                raise ValueError("ACTION_CURRENCY_REQUIRED")
        elif self.subscription_price is not None:
            raise ValueError("ACTION_SUBSCRIPTION_PRICE_UNEXPECTED")
        if self.currency is not None and not re.fullmatch(r"[A-Z]{3}", self.currency):
            raise ValueError("ACTION_CURRENCY")
        if not isinstance(self.provenance, DataProvenance):
            raise ValueError("ACTION_PROVENANCE_REQUIRED")

    @property
    def calculation_terms_explicit(self) -> bool:
        """Legacy records remain readable; strict calculation requires explicit ratio semantics."""
        expected = {
            "RIGHTS_ISSUE": "RIGHTS_PER_OLD_SHARE",
            "BONUS": "ADDITIONAL_SHARES_PER_OLD_SHARE",
            "CAPITALIZATION": "ADDITIONAL_SHARES_PER_OLD_SHARE",
            "SPLIT": "POST_EVENT_SHARES_PER_OLD_SHARE",
            "REVERSE_SPLIT": "POST_EVENT_SHARES_PER_OLD_SHARE",
            "COMBINED": "POST_EVENT_SHARES_PER_OLD_SHARE",
        }.get(self.action_type)
        if expected is None:
            return self.action_type == "CASH_DIVIDEND" and self.cash_per_share is not None and self.currency is not None
        if self.action_type == "COMBINED":
            has_cash = self.cash_per_share not in (None, Decimal("0"))
            has_rights = self.rights_ratio not in (None, Decimal("0"))
            has_share_change = self.ratio != Decimal("1")
            return (has_cash or has_rights or has_share_change) and self.ratio_semantics == expected and (not (has_cash or has_rights) or self.currency is not None) and (not has_rights or self.subscription_price is not None)
        if self.ratio_semantics != expected:
            return False
        return self.action_type != "RIGHTS_ISSUE" or (self.subscription_price is not None and self.currency is not None)


@dataclass(frozen=True)
class AdjustmentFactor:
    instrument_id: str
    effective_date: str
    basis_date: str
    mode: str
    factor: Decimal
    method_version: str
    source_id: str
    input_revision_ids: tuple[str, ...]
    precision: int = 8
    rounding_mode: str = "ROUND_HALF_EVEN"

    def __post_init__(self) -> None:
        _id(self.instrument_id, "INSTRUMENT")
        _date(self.effective_date, "EFFECTIVE")
        _date(self.basis_date, "BASIS")
        if self.mode not in {"FORWARD", "BACKWARD"} or type(self.factor) is not Decimal or not self.factor.is_finite() or self.factor <= 0:
            raise ValueError("ADJUSTMENT_FACTOR")
        if type(self.precision) is not int or not 0 <= self.precision <= 18:
            raise ValueError("ADJUSTMENT_PRECISION")
        if self.rounding_mode not in {"ROUND_HALF_EVEN", "ROUND_HALF_UP"}:
            raise ValueError("ADJUSTMENT_ROUNDING")
        _id(self.method_version, "METHOD")
        _id(self.source_id, "SOURCE")
        if not self.input_revision_ids:
            raise ValueError("ADJUSTMENT_INPUTS_REQUIRED")
        for revision_id in self.input_revision_ids:
            _id(revision_id, "REVISION")
        object.__setattr__(self, "input_revision_ids", tuple(self.input_revision_ids))


@dataclass(frozen=True)
class Adjudication:
    logical_key: str
    as_of: str
    selected_source_id: str | None
    candidate_source_ids: tuple[str, ...]
    state: str
    reason: str
    rule_version: str

    def __post_init__(self) -> None:
        _id(self.logical_key, "LOGICAL_KEY")
        _time(self.as_of, "AS_OF")
        if self.state not in {"SELECTED", "CONFLICT", "QUARANTINED", "UNRESOLVED"}:
            raise ValueError("ADJUDICATION_STATE")
        if self.selected_source_id is not None and self.selected_source_id not in self.candidate_source_ids:
            raise ValueError("SELECTED_SOURCE_NOT_CANDIDATE")
        if self.state in {"CONFLICT", "QUARANTINED", "UNRESOLVED"} and self.selected_source_id is not None:
            raise ValueError("CONFLICT_MUST_NOT_SELECT")
        if not self.reason:
            raise ValueError("ADJUDICATION_REASON")
        _id(self.rule_version, "RULE")
        object.__setattr__(self, "candidate_source_ids", tuple(self.candidate_source_ids))


def pit_select(revisions: Iterable[ObservationRevision], *, as_of: str) -> list[ObservationRevision]:
    """Return latest visible revision per logical key and source; never adjudicate implicitly."""
    cutoff = _time(as_of, "AS_OF")
    groups: dict[tuple[str, str], list[ObservationRevision]] = {}
    for row in revisions:
        if row.available_at is None:
            raise ValueError("PIT_UNKNOWN_AVAILABLE_AT")
        groups.setdefault((row.logical_key, row.provenance.source_id), []).append(row)
    out = []
    for key in sorted(groups):
        versions = groups[key]
        versions.sort(key=lambda row: (row.revision, _time(row.available_at, "AVAILABLE_AT")))
        if any(a.revision >= b.revision or _time(a.available_at, "AVAILABLE_AT") >= _time(b.available_at, "AVAILABLE_AT")
               for a, b in zip(versions, versions[1:])):
            raise ValueError("REVISION_ORDER")
        visible = [row for row in versions if _time(row.available_at, "AVAILABLE_AT") <= cutoff]
        if not visible:
            continue
        latest = visible[-1]
        if latest.quality is DataQuality.QUARANTINED:
            continue
        if not latest.pit_eligible:
            raise ValueError("PIT_UNKNOWN_UNIT")
        out.append(latest)
    return out


def pit_select_statements(statements: Iterable[FinancialStatement], *, as_of: str) -> list[FinancialStatement]:
    """PIT-select financial facts by instrument/report dimensions/source."""
    cutoff = _time(as_of, "AS_OF")
    groups: dict[tuple[str, ...], list[FinancialStatement]] = {}
    for row in statements:
        if row.available_at is None:
            raise ValueError("PIT_UNKNOWN_AVAILABLE_AT")
        key = (row.instrument_id, row.period_start, row.period_end, row.statement_type,
               row.scope, row.accounting_basis, row.provenance.source_id)
        groups.setdefault(key, []).append(row)
    result = []
    for key in sorted(groups):
        history = sorted(groups[key], key=lambda row: row.revision)
        if any(a.revision >= b.revision or _time(a.available_at, "AVAILABLE_AT") >= _time(b.available_at, "AVAILABLE_AT")
               for a, b in zip(history, history[1:])):
            raise ValueError("REVISION_ORDER")
        visible = [row for row in history if _time(row.available_at, "AVAILABLE_AT") <= cutoff]
        if not visible:
            continue
        latest = visible[-1]
        if latest.unit.state is UnitState.UNKNOWN:
            raise ValueError("PIT_UNKNOWN_UNIT")
        result.append(latest)
    return result


def pit_select_actions(actions: Iterable[CorporateAction], *, as_of: str) -> list[CorporateAction]:
    """Select action revisions by source; an unknown disclosure time is not queryable."""
    cutoff = _time(as_of, "AS_OF")
    groups: dict[tuple[str, str, str], list[CorporateAction]] = {}
    for row in actions:
        if row.available_at is None:
            raise ValueError("PIT_UNKNOWN_AVAILABLE_AT")
        groups.setdefault((row.instrument_id, row.action_id, row.provenance.source_id), []).append(row)
    result = []
    for key in sorted(groups):
        history = sorted(groups[key], key=lambda row: row.revision)
        if any(a.revision >= b.revision or _time(a.available_at, "AVAILABLE_AT") >= _time(b.available_at, "AVAILABLE_AT")
               for a, b in zip(history, history[1:])):
            raise ValueError("REVISION_ORDER")
        visible = [row for row in history if _time(row.available_at, "AVAILABLE_AT") <= cutoff]
        if visible:
            result.append(visible[-1])
    return result


def schema_fingerprint(schema: Mapping[str, Any]) -> str:
    encoded = json.dumps(schema, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def compatibility(old: Mapping[str, Any], new: Mapping[str, Any]) -> str:
    """Conservative JSON-record compatibility: only optional additions are backward compatible."""
    old_version = old.get("schema_version")
    new_version = new.get("schema_version")
    if type(old_version) is not int or type(new_version) is not int or old_version < 1 or new_version < 1:
        raise ValueError("SCHEMA_VERSION_REQUIRED")
    if old_version == new_version:
        return "SAME_VERSION" if schema_fingerprint(old) == schema_fingerprint(new) else "VERSION_REUSE"
    if new_version < old_version:
        raise ValueError("SCHEMA_VERSION_DOWNGRADE")
    old_fields = old.get("fields", {})
    new_fields = new.get("fields", {})
    if not isinstance(old_fields, Mapping) or not isinstance(new_fields, Mapping):
        raise ValueError("SCHEMA_FIELDS")
    if any(not isinstance(definition, Mapping) for definition in (*old_fields.values(), *new_fields.values())):
        raise ValueError("SCHEMA_FIELD_DEFINITION")
    for name, definition in old_fields.items():
        if name not in new_fields or new_fields[name] != definition:
            return "BREAKING"
    additions = set(new_fields) - set(old_fields)
    if any(type(new_fields[name].get("required", True)) is not bool for name in additions):
        raise ValueError("SCHEMA_FIELD_REQUIRED_FLAG")
    if any(new_fields[name].get("required", True) for name in additions):
        return "BREAKING"
    return "BACKWARD_COMPATIBLE"
