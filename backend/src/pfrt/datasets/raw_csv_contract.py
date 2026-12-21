"""Versioned, non-publishing contract for user-authorized raw daily-bar CSV files.

This module deliberately does not map values into standardized financial bars.
It validates an explicit field/unit/source declaration and returns a digest and
row counts suitable for a later authorized staging workflow.
"""
from __future__ import annotations

import csv
import fcntl
import hashlib
import json
import os
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from io import StringIO
from pathlib import Path
import secrets
import stat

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


def stage_authorized_csv(raw: bytes, declaration: dict, staging_root) -> dict:
    """Atomically stage authorized bytes in a dedicated local directory only.

    The caller must obtain `raw` from an explicit user-selected upload. This
    function validates it, writes a 0600 immutable content-addressed object, and
    records metadata. It does not publish, convert units, or accept caller paths.

    The data object and its metadata use separate atomic links. If a process
    exits after linking the data but before linking metadata, a retry with the
    same bytes and declaration verifies the existing object's SHA-256 and
    completes the metadata link. A metadata file without a matching regular
    data object is treated as corruption and is never silently repaired.
    """
    checked = preflight_csv(raw, declaration)
    root = Path(staging_root)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("CSV_STAGING_ROOT")
    root = root.resolve(strict=True)
    lock_path = root / ".lock"
    lock_fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(lock_fd, "a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data_path = root / f"{checked.input_sha256}.csv"
        meta_path = root / f"{checked.input_sha256}.json"
        for path in (data_path, meta_path):
            try:
                mode = os.lstat(path).st_mode
            except FileNotFoundError:
                continue
            if stat.S_ISLNK(mode) or not stat.S_ISREG(mode):
                raise ValueError("CSV_STAGING_ENTRY")
        if meta_path.exists() and not data_path.exists():
            raise ValueError("CSV_STAGING_DATA_MISSING")
        if data_path.exists():
            if _hash_file(data_path) != checked.input_sha256:
                raise ValueError("CSV_STAGING_CORRUPT")
        else:
            temp = root / f".{checked.input_sha256}.{secrets.token_hex(8)}.tmp"
            fd = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
            try:
                with os.fdopen(fd, "wb") as stream:
                    stream.write(raw)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.link(temp, data_path, follow_symlinks=False)
            finally:
                try:
                    os.unlink(temp)
                except FileNotFoundError:
                    pass
        meta = {"staging_version": "authorized-csv-stage-v1", **checked.as_dict(),
                "filename": data_path.name, "staged_at_ns": __import__("time").time_ns(),
                "publishable": False}
        encoded = json.dumps(meta, sort_keys=True, separators=(",", ":")).encode()
        if meta_path.exists():
            try:
                old = json.loads(meta_path.read_text("utf-8"))
            except (OSError, ValueError):
                raise ValueError("CSV_STAGING_METADATA_CORRUPT") from None
            comparable = {key: value for key, value in meta.items() if key != "staged_at_ns"}
            existing = {key: value for key, value in old.items() if key != "staged_at_ns"}
            if existing != comparable:
                raise ValueError("CSV_STAGING_DECLARATION_CONFLICT")
            return {"path": str(data_path), "metadata": old, "created": False}
        temp_meta = root / f".{checked.input_sha256}.{secrets.token_hex(8)}.json.tmp"
        fd = os.open(temp_meta, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(encoded)
                stream.flush()
                os.fsync(stream.fileno())
            os.link(temp_meta, meta_path, follow_symlinks=False)
        finally:
            try:
                os.unlink(temp_meta)
            except FileNotFoundError:
                pass
        dir_fd = os.open(root, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
        return {"path": str(data_path), "metadata": meta, "created": True}


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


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
