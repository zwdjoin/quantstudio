"""Synthetic-only TDX record-to-M2 mapping contract.

This module consumes one caller-supplied synthetic record buffer only. It does
not open files or directories and deliberately does not infer real TDX units.
"""
from __future__ import annotations

from datetime import date
import math

from .tdx import DAY


MAPPING_VERSION = "tdx-candidate-map-v1"
EVIDENCE_ID = "M22.TDX.PROJECT.SYNTHETIC.CONTRACT"


def map_synthetic_tdx_record(raw_record: bytes, *, source_record_id: str,
                             caller_asserts_synthetic: bool = False) -> dict:
    if caller_asserts_synthetic is not True:
        raise ValueError("TDX_SYNTHETIC_CALLER_ASSERTION_REQUIRED")
    if not isinstance(raw_record, bytes) or len(raw_record) != DAY.size:
        raise ValueError("TDX_RECORD_SIZE")
    if (not isinstance(source_record_id, str) or not source_record_id
            or len(source_record_id) > 128 or "/" in source_record_id or "\\" in source_record_id
            or ".." in source_record_id):
        raise ValueError("TDX_OPAQUE_RECORD_ID_REQUIRED")
    day_number, open_raw, high_raw, low_raw, close_raw, amount_raw, volume_raw, tail_raw = DAY.unpack(raw_record)
    try:
        trading_date = date(day_number // 10000, day_number // 100 % 100, day_number % 100).isoformat()
    except ValueError:
        raise ValueError("TDX_SYNTHETIC_DATE") from None
    if not math.isfinite(amount_raw):
        raise ValueError("TDX_SYNTHETIC_AMOUNT_NONFINITE")
    values = {
        "open": open_raw, "high": high_raw, "low": low_raw, "close": close_raw,
        "volume": volume_raw, "amount": amount_raw,
    }
    return {
        "synthetic_only": True,
        "synthetic_provenance": "caller-asserted; byte content is not authenticated",
        "mapping_version": MAPPING_VERSION,
        "evidence_id": EVIDENCE_ID,
        "source_id": "synthetic-tdx",
        "source_record_id": source_record_id,
        "trading_date": {
            "value": trading_date,
            "status": "INTERNAL_TESTED",
            "meaning": "record date only; not event_time or available_at",
        },
        "fields": {
            name: {
                "raw_value": value,
                "standardized_value": None,
                "unit_status": "UNKNOWN",
                "precision_status": "UNKNOWN",
                "status": "PENDING",
            }
            for name, value in values.items()
        },
        "reserved_raw": tail_raw,
        "available_at": None,
        "strict_pit_eligible": False,
    }
