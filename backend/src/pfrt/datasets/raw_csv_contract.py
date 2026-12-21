"""Versioned, non-publishing contract for user-authorized raw daily-bar CSV files.

This module deliberately does not map values into standardized financial bars.
It validates an explicit field/unit/source declaration and returns a digest and
row counts suitable for a later authorized staging workflow.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from io import StringIO

CONTRACT_VERSION = "raw-daily-csv-v1"
FIELDS = ("symbol", "trade_date", "open", "high", "low", "close", "volume", "turnover")
NUMERIC = frozenset(FIELDS[2:])
UNITS = {
    "open": frozenset({"price_currency_per_share", "price_scaled_integer", "unknown"}),
    "high": frozenset({"price_currency_per_share", "price_scaled_integer", "unknown"}),
    "low": frozenset({"price_currency_per_share", "price_scaled_integer", "unknown"}),
    "close": frozenset({"price_currency_per_share", "price_scaled_integer", "unknown"}),
    "volume": frozenset({"shares", "lots", "unknown"}),
    "turnover": frozenset({"currency", "thousand_currency", "unknown"}),
}
_SYMBOL = re.compile(r"^(?:sh|sz|bj)?[0-9A-Za-z._-]{1,24}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class CsvPreflight:
    contract_version: str
    source_id: str
    license_id: str
    input_sha256: str
    row_count: int
    field_mapping: dict[str, str]
    declared_units: dict[str, str]
    quality_status: str
    publishable: bool = False

    def as_dict(self):
        return {**self.__dict__, "field_mapping": dict(self.field_mapping),
                "declared_units": dict(self.declared_units)}


def preflight_csv(raw: bytes, declaration: dict) -> CsvPreflight:
    """Validate a bounded raw CSV and its provenance declaration; never publish."""
    if not isinstance(raw, bytes) or not raw or len(raw) > 8 * 1024 * 1024:
        raise ValueError("CSV_SIZE")
    required = {"contract_version", "source_id", "license_id", "encoding",
                "field_mapping", "units", "input_sha256", "authorized"}
    if not isinstance(declaration, dict) or set(declaration) != required:
        raise ValueError("CSV_DECLARATION")
    if declaration["contract_version"] != CONTRACT_VERSION:
        raise ValueError("CSV_CONTRACT_VERSION")
    if declaration["authorized"] is not True:
        raise ValueError("CSV_AUTHORIZATION_REQUIRED")
    for key in ("source_id", "license_id"):
        value = declaration[key]
        if not isinstance(value, str) or not value or len(value) > 128 or any(ord(c) < 32 for c in value):
            raise ValueError("CSV_PROVENANCE")
    if declaration["encoding"] not in ("utf-8-sig", "gb18030"):
        raise ValueError("CSV_ENCODING")
    digest = hashlib.sha256(raw).hexdigest()
    if not isinstance(declaration["input_sha256"], str) or not _SHA256.fullmatch(declaration["input_sha256"]):
        raise ValueError("CSV_DIGEST")
    if digest != declaration["input_sha256"]:
        raise ValueError("CSV_DIGEST_MISMATCH")
    mapping, units = declaration["field_mapping"], declaration["units"]
    if not isinstance(mapping, dict) or set(mapping) != set(FIELDS):
        raise ValueError("CSV_MAPPING")
    if any(not isinstance(v, str) or not v.strip() for v in mapping.values()) or len(set(mapping.values())) != len(FIELDS):
        raise ValueError("CSV_MAPPING")
    if not isinstance(units, dict) or set(units) != set(NUMERIC):
        raise ValueError("CSV_UNITS")
    if any(not isinstance(units[k], str) or units[k] not in UNITS[k] for k in NUMERIC):
        raise ValueError("CSV_UNITS")
    try:
        text = raw.decode(declaration["encoding"])
    except UnicodeDecodeError:
        raise ValueError("CSV_ENCODING") from None

    reader = csv.DictReader(StringIO(text, newline=""), strict=True)
    if reader.fieldnames is None or len(reader.fieldnames) != len(set(reader.fieldnames)):
        raise ValueError("CSV_HEADER")
    if set(reader.fieldnames) != set(mapping.values()):
        raise ValueError("CSV_HEADER")
    count = 0
    try:
        for row in reader:
            count += 1
            if count > 1_000_000:
                raise ValueError("CSV_ROW_LIMIT")
            if None in row or any(row.get(mapping[name]) is None or row[mapping[name]].strip() == "" for name in FIELDS):
                raise ValueError("CSV_ROW_WIDTH")
            symbol, raw_date = row[mapping["symbol"]], row[mapping["trade_date"]]
            if not _SYMBOL.fullmatch(symbol):
                raise ValueError("CSV_SYMBOL")
            try:
                date.fromisoformat(raw_date)
            except ValueError:
                raise ValueError("CSV_DATE") from None
            values = {}
            for field in NUMERIC:
                try:
                    value = Decimal(row[mapping[field]])
                except InvalidOperation:
                    raise ValueError("CSV_NUMBER") from None
                if not value.is_finite() or value < 0:
                    raise ValueError("CSV_NUMBER")
                values[field] = value
            if not (values["low"] <= values["open"] <= values["high"] and
                    values["low"] <= values["close"] <= values["high"]):
                raise ValueError("CSV_OHLC")
    except csv.Error:
        raise ValueError("CSV_SYNTAX") from None
    if count == 0:
        raise ValueError("CSV_EMPTY")
    status = "UNIT_UNVERIFIED" if "unknown" in units.values() else "DECLARATION_ONLY"
    return CsvPreflight(CONTRACT_VERSION, declaration["source_id"], declaration["license_id"],
                        digest, count, dict(mapping), dict(units), status)
