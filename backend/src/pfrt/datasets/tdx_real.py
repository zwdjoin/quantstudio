"""Read-only TDX candidate inspection. No financial units are inferred here.

The local Raw store preserves numeric values, not the original float bit pattern.
The original file is required when inspecting exact bytes.
"""
from contextlib import closing
from datetime import date
import hashlib
import math
import re
import sqlite3
import struct

import duckdb

from .day_store import bucket, manifest_at, verified_path

RECORD = struct.Struct("<5IfII")
BITS = struct.Struct("<8I")
FORMAT = "tdx-candidate-little-endian-v1"


def inspect_bytes(raw: bytes) -> list[dict]:
    if not isinstance(raw, bytes) or not raw or len(raw) > 64 * 1024**2:
        raise ValueError("TDX_FILE_SIZE")
    if len(raw) % RECORD.size:
        raise ValueError("TDX_TRUNCATED")
    rows = []
    previous = None
    for index, values in enumerate(RECORD.iter_unpack(raw)):
        day, o, h, low, c, amount, volume, tail = values
        flags = []
        try:
            parsed = date(day // 10000, day // 100 % 100, day % 100).isoformat()
        except ValueError:
            parsed = None
            flags.append("INVALID_DATE")
        if previous is not None and day <= previous:
            flags.append("DATE_ORDER")
        previous = day
        if not low <= min(o, c) <= max(o, c) <= h or low == 0:
            flags.append("OHLC")
        if not math.isfinite(amount) or amount < 0:
            flags.append("AMOUNT")
        words = BITS.unpack_from(raw, index * RECORD.size)
        rows.append(dict(source_row=index, trade_date=parsed, date_raw=day,
                         open_raw=o, high_raw=h, low_raw=low, close_raw=c,
                         amount_raw=amount, amount_bits=words[5], volume_raw=volume,
                         tail_raw=tail, flags=flags))
    return rows


def read_raw_symbol(directory, version: str, symbol: str, *, snapshot=None, verified_parts=None) -> list[dict]:
    """Read one committed Raw partition, checking its checksum before access."""
    if not re.fullmatch(r"[a-f0-9]{64}", version) or not re.fullmatch(r"(sh|sz|bj)[0-9]{6}", symbol):
        raise ValueError("TDX_RAW_QUERY")
    root, manifest = snapshot if snapshot is not None else manifest_at(directory, version)
    if manifest["summary"]["version"] != version:
        raise ValueError("TDX_RAW_VERSION")
    if symbol not in manifest["hashes"]:
        raise ValueError("TDX_SYMBOL_NOT_IN_VERSION")
    part = manifest["parts"][bucket(symbol)]
    if verified_parts is not None and part["id"] in verified_parts:
        path = verified_parts[part["id"]]
    else:
        path = verified_path(root, part)
        if verified_parts is not None:
            verified_parts[part["id"]] = path
    with duckdb.connect() as db:
        db.execute("SET threads=2")
        db.execute("SET memory_limit='256MB'")
        cursor = db.execute("""SELECT source_row,trade_date,open_raw,high_raw,low_raw,
            close_raw,amount_raw,volume_raw,tail_raw,quality FROM read_parquet(?)
            WHERE symbol=? ORDER BY source_row""", [str(path), symbol])
        columns = [c[0] for c in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]


def verify_original(raw: bytes, expected_sha256: str, stored: list[dict]) -> list[dict]:
    """Bind original bytes to the Raw ledger and compare all stored numeric fields."""
    if hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("TDX_ORIGINAL_FINGERPRINT")
    rows = inspect_bytes(raw)
    # Raw storage may quarantine structurally invalid rows. Never silently drop them.
    if len(rows) != len(stored):
        raise ValueError("TDX_RAW_ROW_COUNT")
    for row, saved in zip(rows, stored):
        for key in ("source_row", "open_raw", "high_raw", "low_raw", "close_raw",
                    "volume_raw", "tail_raw"):
            if row[key] != saved[key]:
                raise ValueError("TDX_RAW_MISMATCH")
        if str(row["date_raw"]) != str(saved["trade_date"]):
            raise ValueError("TDX_RAW_DATE_MISMATCH")
        a, b = row["amount_raw"], saved["amount_raw"]
        if not math.isfinite(a) or not math.isfinite(b) or a != b:
            raise ValueError("TDX_RAW_AMOUNT_MISMATCH")
    return rows


def compare_terminal(rows: list[dict], reference: dict, *, symbol: str) -> dict:
    """Compare an independently supplied terminal export under explicit hypotheses.

    Matching a rounded display is evidence for review, never automatic admission.
    Decimal strings and displayed precision are required for every reference value.
    """
    from decimal import Decimal, InvalidOperation

    required = {"symbol", "trade_date", "open", "high", "low", "close",
                "volume", "turnover", "price_divisor", "volume_multiplier",
                "amount_multiplier", "display_decimals", "reference_id"}
    if not isinstance(reference, dict) or set(reference) - {"display_quantum"} != required:
        raise ValueError("TDX_REFERENCE_SCHEMA")
    if (not re.fullmatch(r"(sh|sz|bj)[0-9]{6}", str(reference["symbol"]))
            or reference["symbol"] != symbol):
        raise ValueError("TDX_REFERENCE_SYMBOL")
    if not isinstance(reference["reference_id"], str) or not reference["reference_id"].strip():
        raise ValueError("TDX_REFERENCE_ID")
    try:
        on = date.fromisoformat(reference["trade_date"]).isoformat()
        if any(not isinstance(reference[k], str) for k in ("price_divisor", "volume_multiplier", "amount_multiplier")):
            raise ValueError("TDX_REFERENCE_SCALE")
        factors = [Decimal(reference[k]) for k in
                   ("price_divisor", "volume_multiplier", "amount_multiplier")]
        if any(not x.is_finite() or x <= 0 for x in factors):
            raise ValueError("TDX_REFERENCE_SCALE")
        decimals = reference["display_decimals"]
        fields = ("open", "high", "low", "close", "volume", "turnover")
        if not isinstance(decimals, dict) or set(decimals) != set(fields):
            raise ValueError("TDX_REFERENCE_PRECISION")
        if any(type(n) is not int or not 0 <= n <= 12 for n in decimals.values()):
            raise ValueError("TDX_REFERENCE_PRECISION")
        quantums = reference.get("display_quantum")
        if quantums is not None:
            if not isinstance(quantums, dict) or set(quantums) != set(fields):
                raise ValueError("TDX_REFERENCE_PRECISION")
            if any(not isinstance(v, str) for v in quantums.values()):
                raise ValueError("TDX_REFERENCE_PRECISION")
            quantums = {k: Decimal(v) for k, v in quantums.items()}
            if any(not v.is_finite() or v <= 0 for v in quantums.values()):
                raise ValueError("TDX_REFERENCE_PRECISION")
        matches = [r for r in rows if r["trade_date"] == on]
        if len(matches) != 1 or matches[0]["flags"]:
            raise ValueError("TDX_REFERENCE_ROW")
        row = matches[0]
        price, volume, amount = factors
        values = {k: Decimal(row[k + "_raw"]) / price for k in fields[:4]}
        values["volume"] = Decimal(row["volume_raw"]) * volume
        values["turnover"] = Decimal.from_float(row["amount_raw"]) * amount
        bits = row["amount_bits"]
        if bits >= 0x7f7fffff:
            raise ValueError("TDX_REFERENCE_AMOUNT_RANGE")
        # Adjacent positive binary32 values give the representation uncertainty.
        def float_at(word):
            return Decimal.from_float(struct.unpack("<f", struct.pack("<I", word))[0])
        center = float_at(bits)
        lower = float_at(max(0, bits - 1))
        upper = float_at(bits + 1)
        float_error = max(center - lower, upper - center) * amount / 2
        results = {}
        differences = {}
        for field in fields:
            if not isinstance(reference[field], str):
                raise ValueError("TDX_REFERENCE_DECIMAL_STRING")
            expected = Decimal(reference[field])
            if not expected.is_finite() or expected < 0:
                raise ValueError("TDX_REFERENCE_VALUE")
            display_step = Decimal(10) ** -decimals[field]
            if quantums and quantums[field] > max(display_step, abs(expected) * Decimal("0.01")):
                raise ValueError("TDX_REFERENCE_PRECISION")
            tolerance = (quantums[field] if quantums else display_step) / 2
            if field == "turnover":
                tolerance += float_error
            results[field] = abs(values[field] - expected) <= tolerance
            differences[field] = {"candidate": str(values[field]), "reference": str(expected),
                                  "difference": str(values[field] - expected),
                                  "tolerance": str(tolerance)}
    except (InvalidOperation, TypeError, OverflowError) as exc:
        raise ValueError("TDX_REFERENCE_VALUE") from exc
    return {"fields_match": results, "differences": differences, "matches": all(results.values()),
            "semantic_status": "PENDING_INDEPENDENT_REVIEW",
            "standard_publication_allowed": False}


def compare_terminal_batch(rows: list[dict], evidence: dict, *, symbol: str) -> dict:
    """Compare a documented unadjusted terminal sample without granting admission."""
    if not isinstance(evidence, dict) or set(evidence) != {
        "source", "price_view", "display_units", "references"
    }:
        raise ValueError("TDX_REFERENCE_BATCH_SCHEMA")
    if evidence["source"] != "THS" or evidence["price_view"] != "raw":
        raise ValueError("TDX_REFERENCE_BATCH_SCOPE")
    units = evidence["display_units"]
    if not isinstance(units, dict) or set(units) != {"price", "volume", "turnover"} or any(
        not isinstance(v, str) or not v.strip() for v in units.values()
    ):
        raise ValueError("TDX_REFERENCE_DISPLAY_UNITS")
    refs = evidence["references"]
    if not isinstance(refs, list) or not 3 <= len(refs) <= 100:
        raise ValueError("TDX_REFERENCE_BATCH_COUNT")
    if any(not isinstance(r, dict) for r in refs):
        raise ValueError("TDX_REFERENCE_BATCH_SCHEMA")
    dates = [r.get("trade_date") for r in refs]
    if any(not isinstance(d, str) for d in dates) or len(set(dates)) != len(dates):
        raise ValueError("TDX_REFERENCE_BATCH_DATES")
    comparisons = [{"trade_date": r["trade_date"],
                    **compare_terminal(rows, r, symbol=symbol)} for r in refs]
    scales = {(r["price_divisor"], r["volume_multiplier"], r["amount_multiplier"]) for r in refs}
    if len(scales) != 1:
        raise ValueError("TDX_REFERENCE_BATCH_SCALE")
    return {"source": "THS", "price_view": "raw", "display_units": units,
            "comparisons": comparisons, "matches": all(r["matches"] for r in comparisons),
            "semantic_status": "PARTIAL_CROSS_CHECK", "standard_publication_allowed": False}
