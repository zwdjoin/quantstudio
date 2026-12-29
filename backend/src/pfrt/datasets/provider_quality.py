"""Fail-closed normalization and lineage checks for provider daily-bar previews.

This module is for bounded QA and comparisons. It does not authorize a provider,
retain responses, or publish ``DailyBar`` records. Unknown source units remain
available as native values and are never converted or compared as canonical units.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Optional


INDEPENDENCE = frozenset({"BASELINE", "NOT_INDEPENDENT", "VERIFIED_INDEPENDENT", "UNVERIFIED"})


@dataclass(frozen=True)
class FieldUnitMapping:
    source_field: str
    native_unit: str
    canonical_unit: Optional[str]
    factor: Optional[Decimal]
    evidence_id: Optional[str]
    conversion_evidence_id: Optional[str] = None

    def __post_init__(self):
        if not self.source_field or not self.native_unit:
            raise ValueError("PROVIDER_FIELD_MAPPING")
        if self.canonical_unit is None:
            if self.factor is not None or self.conversion_evidence_id is not None:
                raise ValueError("UNVERIFIED_UNIT_CANNOT_CONVERT")
        elif (self.factor is None or self.factor <= 0 or not self.conversion_evidence_id):
            raise ValueError("VERIFIED_UNIT_EVIDENCE_REQUIRED")


@dataclass(frozen=True)
class ProviderContract:
    adapter_type: str
    upstream_source: Optional[str]
    independence: str
    price_basis: str
    volume: FieldUnitMapping
    amount: FieldUnitMapping

    def __post_init__(self):
        if self.independence not in INDEPENDENCE:
            raise ValueError("PROVIDER_INDEPENDENCE")


def _field(source_field, native_unit="UNKNOWN", canonical_unit=None, factor=None,
           evidence_id=None, conversion_evidence_id=None):
    return FieldUnitMapping(source_field, native_unit, canonical_unit,
                            Decimal(factor) if factor is not None else None, evidence_id,
                            conversion_evidence_id)


# Only Tushare's source-specific daily documentation is recorded as unit evidence
# in the repository. The adapter's previous labels for other providers are not
# treated as specifications.
PROVIDER_CONTRACTS = {
    "TUSHARE_DAILY": ProviderContract("TUSHARE_DAILY", None, "UNVERIFIED", "UNADJUSTED",
        _field("vol", "hands", evidence_id="M24.TUSHARE.DAILY.DOC"),
        _field("amount", "thousand_yuan", evidence_id="M24.TUSHARE.DAILY.DOC")),
    "AKSHARE_DAILY": ProviderContract("AKSHARE_DAILY", "sina", "NOT_INDEPENDENT", "UNADJUSTED",
        _field("volume"), _field("amount")),
    "BAOSTOCK_DAILY": ProviderContract("BAOSTOCK_DAILY", None, "UNVERIFIED", "UNADJUSTED",
        _field("volume"), _field("amount")),
    "SINA_DAILY": ProviderContract("SINA_DAILY", "sina", "BASELINE", "UNADJUSTED",
        _field("volume"), _field("amount", "UNAVAILABLE")),
    "EASTMONEY_DAILY": ProviderContract("EASTMONEY_DAILY", None, "UNVERIFIED", "UNADJUSTED",
        _field("line[5] (f56)"), _field("line[6] (f57)")),
    "XUEQIU_DAILY": ProviderContract("XUEQIU_DAILY", None, "UNVERIFIED", "UNADJUSTED",
        _field("volume"), _field("amount")),
}


@dataclass(frozen=True)
class UnifiedDailyRecord:
    instrument_id: str
    trade_date: str
    open: Optional[Decimal]
    high: Optional[Decimal]
    low: Optional[Decimal]
    close: Optional[Decimal]
    volume: Optional[Decimal]
    amount: Optional[Decimal]
    adjustment_type: str
    currency: str
    currency_status: str
    price_unit: str
    volume_unit: Optional[str]
    volume_unit_status: str
    amount_unit: Optional[str]
    amount_unit_status: str
    source_provider: str
    source_id: str
    upstream_source: Optional[str]
    independence: str
    reported_upstream_source: Optional[str]
    reported_independence: Optional[str]
    native_volume: Optional[Decimal]
    native_volume_unit: str
    reported_volume_unit: Optional[str]
    native_amount: Optional[Decimal]
    native_amount_unit: str
    reported_amount_unit: Optional[str]
    issues: tuple[str, ...]

    @property
    def quality_status(self):
        return "QUARANTINED" if self.issues else "VALID"


def _number(value):
    if value is None or value == "":
        return None
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return parsed if parsed.is_finite() else None


def _day(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = date.fromisoformat(value[:10])
    except ValueError:
        return None
    return parsed.isoformat() if parsed.isoformat() == value[:10] else None


def _basis(value):
    aliases = {"RAW": "UNADJUSTED", "UNADJUSTED": "UNADJUSTED", "NONE": "UNADJUSTED",
               "QFQ": "FRONT_ADJUSTED", "FRONT_ADJUSTED": "FRONT_ADJUSTED",
               "HFQ": "BACK_ADJUSTED", "BACK_ADJUSTED": "BACK_ADJUSTED"}
    return aliases.get(str(value or "").upper(), "UNKNOWN")


def normalize_record(adapter_type, record):
    """Map one adapter-native row without silently dropping unknown fields."""
    if adapter_type not in PROVIDER_CONTRACTS or not isinstance(record, dict):
        raise ValueError("PROVIDER_CONTRACT")
    contract = PROVIDER_CONTRACTS[adapter_type]
    issues = []
    instrument = record.get("instrument_id")
    if not isinstance(instrument, str) or not instrument:
        issues.append("INSTRUMENT_ID_INVALID")
    trade_date = _day(record.get("trade_date"))
    if trade_date is None:
        issues.append("TRADE_DATE_INVALID")
    prices = {key: _number(record.get(key)) for key in ("open", "high", "low", "close")}
    for key, value in prices.items():
        if value is None:
            issues.append(key.upper() + "_MISSING_OR_INVALID")
    if all(prices[key] is not None for key in ("open", "high", "low", "close")):
        if min(prices.values()) <= 0 or not (prices["low"] <= min(prices["open"], prices["close"])
                <= max(prices["open"], prices["close"]) <= prices["high"]):
            issues.append("OHLC_RELATION_INVALID")
    native_volume = _number(record.get("volume"))
    native_amount = _number(record.get("turnover", record.get("amount")))
    if record.get("volume") not in (None, "") and native_volume is None:
        issues.append("VOLUME_INVALID")
    if record.get("turnover", record.get("amount")) not in (None, "") and native_amount is None:
        issues.append("AMOUNT_INVALID")
    if native_volume is not None and native_volume < 0:
        issues.append("VOLUME_NEGATIVE")
    if native_amount is not None and native_amount < 0:
        issues.append("AMOUNT_NEGATIVE")
    volume = native_volume * contract.volume.factor if native_volume is not None and contract.volume.factor else None
    amount = native_amount * contract.amount.factor if native_amount is not None and contract.amount.factor else None
    if native_volume is not None and contract.volume.canonical_unit is None:
        issues.append("VOLUME_UNIT_UNVERIFIED")
    if native_amount is not None and contract.amount.canonical_unit is None:
        issues.append("AMOUNT_UNIT_UNVERIFIED")
    raw_basis = record.get("price_basis", contract.price_basis)
    basis = _basis(raw_basis)
    if basis == "UNKNOWN":
        issues.append("ADJUSTMENT_TYPE_UNKNOWN")
    source_id = record.get("source")
    if not isinstance(source_id, str) or not source_id:
        issues.append("SOURCE_ID_MISSING")
        source_id = "UNKNOWN"
    # Source ancestry comes from reviewed static metadata. A response field or
    # adapter row may preserve a hint, but cannot promote an unknown upstream.
    upstream = contract.upstream_source
    supplied_independence = record.get("source_independence")
    independence = ("NOT_INDEPENDENT" if adapter_type == "AKSHARE_DAILY" else
                    "BASELINE" if adapter_type == "SINA_DAILY" else contract.independence)
    if supplied_independence == "VERIFIED_INDEPENDENT":
        # A row claim cannot promote lineage; only reviewed source metadata can.
        issues.append("ROW_CANNOT_VERIFY_INDEPENDENCE")
    return UnifiedDailyRecord(
        instrument_id=instrument or "UNKNOWN", trade_date=trade_date or "UNKNOWN",
        open=prices["open"], high=prices["high"], low=prices["low"], close=prices["close"],
        volume=volume, amount=amount, adjustment_type=basis, currency="CNY",
        currency_status="A_SHARE_MARKET_CONVENTION",
        price_unit="CNY_PER_SHARE", volume_unit=contract.volume.canonical_unit,
        volume_unit_status="VERIFIED" if contract.volume.canonical_unit else "UNKNOWN",
        amount_unit=contract.amount.canonical_unit,
        amount_unit_status=("VERIFIED" if contract.amount.canonical_unit else
                            "UNAVAILABLE" if contract.amount.native_unit == "UNAVAILABLE" else "UNKNOWN"),
        source_provider=adapter_type,
        source_id=source_id, upstream_source=upstream, independence=independence,
        reported_upstream_source=record.get("upstream_source"),
        reported_independence=supplied_independence,
        native_volume=native_volume, native_volume_unit=contract.volume.native_unit,
        reported_volume_unit=record.get("source_volume_unit"),
        native_amount=native_amount, native_amount_unit=contract.amount.native_unit,
        reported_amount_unit=record.get("source_turnover_unit"),
        issues=tuple(issues))


def assess_records(records, expected_dates=None):
    """Return quality issues without dropping/rewriting malformed records."""
    rows = tuple(records)
    issues = []
    dates = [row.trade_date for row in rows]
    if len(dates) != len(set(dates)):
        issues.append("DUPLICATE_TRADE_DATE")
    if expected_dates is not None:
        expected = set(expected_dates)
        missing = sorted(expected - set(dates))
        unexpected = sorted(set(dates) - expected)
        if missing:
            issues.append("MISSING_TRADING_DATES:" + ",".join(missing))
        if unexpected:
            issues.append("UNEXPECTED_DATES:" + ",".join(unexpected))
    issues.extend(f"ROW_{index}:{issue}" for index, row in enumerate(rows) for issue in row.issues)
    return {"record_count": len(rows), "issues": tuple(issues),
            "quality_status": "QUARANTINED" if issues else "VALID"}


def compare_sources(left_records, right_records):
    """Compare aligned records only where the canonical unit and basis agree."""
    left_records, right_records = tuple(left_records), tuple(right_records)
    left_map = {r.trade_date: r for r in left_records}
    right_map = {r.trade_date: r for r in right_records}
    left_duplicates = len(left_records) - len(left_map)
    right_duplicates = len(right_records) - len(right_map)
    if left_duplicates or right_duplicates:
        return {"overlap_dates": 0, "left_only_dates": [], "right_only_dates": [],
                "metrics": {field: {"compared_dates": 0, "max_abs_difference": None,
                                    "max_abs_percent_difference": None}
                            for field in ("open", "high", "low", "close", "volume", "amount")},
                "skipped_reasons": tuple(x for x, count in
                    (("LEFT_DUPLICATE_DATES", left_duplicates), ("RIGHT_DUPLICATE_DATES", right_duplicates)) if count)}
    dates = sorted(set(left_map) & set(right_map))
    left_only = sorted(set(left_map) - set(right_map))
    right_only = sorted(set(right_map) - set(left_map))
    compared = {field: [] for field in ("open", "high", "low", "close", "volume", "amount")}
    skipped = set()
    for day in dates:
        left, right = left_map[day], right_map[day]
        if day == "UNKNOWN" or "TRADE_DATE_INVALID" in left.issues + right.issues:
            skipped.add("TRADE_DATE_INVALID")
            continue
        if left.adjustment_type != right.adjustment_type or left.adjustment_type == "UNKNOWN":
            skipped.add("PRICE_BASIS_MISMATCH")
        elif left.currency != right.currency or left.price_unit != right.price_unit:
            skipped.add("PRICE_UNIT_MISMATCH")
        elif any(issue in left.issues + right.issues for issue in
                 ("OHLC_RELATION_INVALID", "OPEN_MISSING_OR_INVALID", "HIGH_MISSING_OR_INVALID",
                  "LOW_MISSING_OR_INVALID", "CLOSE_MISSING_OR_INVALID")):
            skipped.add("PRICE_QUALITY_INVALID")
        else:
            for field in ("open", "high", "low", "close"):
                if getattr(left, field) is not None and getattr(right, field) is not None:
                    compared[field].append(abs(getattr(left, field) - getattr(right, field)))
        for field, unit_name in (("volume", "volume_unit"), ("amount", "amount_unit")):
            if getattr(left, unit_name) != getattr(right, unit_name) or getattr(left, unit_name) is None:
                skipped.add(field.upper() + "_UNIT_NOT_COMPARABLE")
            elif any(issue in left.issues + right.issues for issue in
                     (field.upper() + "_INVALID", field.upper() + "_NEGATIVE")):
                skipped.add(field.upper() + "_QUALITY_INVALID")
            elif getattr(left, field) is not None and getattr(right, field) is not None:
                compared[field].append(abs(getattr(left, field) - getattr(right, field)))
    metrics = {}
    for field, values in compared.items():
        percents = []
        for day in dates:
            left, right = left_map[day], right_map[day]
            a, b = getattr(left, field), getattr(right, field)
            if a is None or b is None:
                continue
            if field in ("volume", "amount") and (getattr(left, field + "_unit") is None
                                                       or getattr(left, field + "_unit") != getattr(right, field + "_unit")):
                continue
            if field in ("open", "high", "low", "close") and left.adjustment_type != right.adjustment_type:
                continue
            denominator = max(abs(a), abs(b))
            if denominator:
                percents.append(abs(a - b) / denominator * Decimal(100))
        metrics[field] = {"compared_dates": len(values),
            "max_abs_difference": str(max(values)) if values else None,
            "max_abs_percent_difference": str(max(percents).quantize(Decimal("0.0001"))) if percents else None}
    return {"overlap_dates": len(dates), "left_only_dates": left_only,
            "right_only_dates": right_only, "metrics": metrics,
            "skipped_reasons": tuple(sorted(skipped))}


def lineage_summary(adapter_types):
    """Count unique reviewed independent upstreams, never adapter names."""
    selected = [PROVIDER_CONTRACTS[name] for name in adapter_types]
    known = {c.upstream_source for c in selected if c.upstream_source and c.independence == "VERIFIED_INDEPENDENT"}
    groups = {}
    for contract in selected:
        if contract.upstream_source:
            groups.setdefault(contract.upstream_source, []).append(contract.adapter_type)
    return {"provider_count": len(selected), "unique_upstream_groups": groups,
            "verified_independent_source_count": len(known)}


def provider_unit_metadata(adapter_type):
    if adapter_type not in PROVIDER_CONTRACTS:
        raise ValueError("PROVIDER_CONTRACT")
    contract = PROVIDER_CONTRACTS[adapter_type]
    return {"volume": contract.volume.native_unit,
            "turnover": contract.amount.native_unit,
            "price": "CNY (A-share market convention)",
            "volume_unit_status": "VERIFIED" if contract.volume.canonical_unit else "UNKNOWN",
            "turnover_unit_status": ("VERIFIED" if contract.amount.canonical_unit else
                                      "UNAVAILABLE" if contract.amount.native_unit == "UNAVAILABLE" else "UNKNOWN"),
            "volume_evidence": contract.volume.evidence_id,
            "turnover_evidence": contract.amount.evidence_id,
            "canonical_volume": contract.volume.canonical_unit,
            "canonical_turnover": contract.amount.canonical_unit}
