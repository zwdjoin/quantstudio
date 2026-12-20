"""Read-only preflight for a user-selected synthetic M1.2 daily-bar file."""
import hashlib
import json

from .center_model import validate
from .model import utc

MAX_BYTES = 65536
DAILY_TABLES = ("facts", "actions", "factors")
BAR_FIELDS = (
    "instrument_id", "period", "trade_date", "open", "high", "low", "close",
    "volume", "turnover", "status", "currency", "quality", "event_time",
    "available_at", "revision", "source",
)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("DUPLICATE_JSON_KEY")
        result[key] = value
    return result


def parse_selected(raw: bytes, context=None, as_of=None):
    """Parse one explicitly selected schema-v2 synthetic daily-bar payload."""
    if not isinstance(raw, bytes) or len(raw) > MAX_BYTES:
        raise ValueError("INPUT_TOO_LARGE")
    try:
        data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_object)
    except UnicodeDecodeError:
        raise ValueError("INVALID_UTF8") from None
    except (json.JSONDecodeError, RecursionError):
        raise ValueError("INVALID_JSON") from None
    if not isinstance(data, dict):
        raise ValueError("INVALID_DATASET")
    if any(data.get(name) for name in DAILY_TABLES) or data.get("action_corrections"):
        raise ValueError("DAILY_BARS_ONLY")
    try:
        if context and data.get("format") == "synthetic-day-v1":
            from .tdx import decode_day
            data = decode_day(data, context[1], context[2], as_of)
        if context and data.get("format") == "synthetic-csv-v1":
            from .csv_daily import decode_csv
            data = decode_csv(data, context[1], context[2], as_of)
        snapshot = validate(data)
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
        # Do not echo source text or nested input values through API errors.
        raise ValueError("INVALID_DATASET") from None
    if snapshot["source"] != "synthetic-m11" or snapshot["license"] != "project-test-only":
        raise ValueError("UNAUTHORIZED_SOURCE")
    return snapshot


def preview_snapshot(snapshot, raw: bytes, as_of: str):
    cutoff = utc(as_of)
    visible = {}
    for row in snapshot["market_bar"]:
        if row["available_at"] > cutoff:
            continue
        key = tuple(row[field] for field in ("instrument_id", "period", "trade_date", "source"))
        current = visible.get(key)
        if current is None or (row["revision"], row["available_at"]) > (
            current["revision"], current["available_at"]
        ):
            visible[key] = row

    selected = [visible[key] for key in sorted(visible)]
    quarantined = [row for row in selected if row["quality"] != "VALID"]
    return {
        "synthetic": True,
        "source": snapshot["source"],
        "license": snapshot["license"],
        "input_sha256": hashlib.sha256(raw).hexdigest(),
        "as_of": cutoff,
        "price_mode": "raw",
        "rows": [
            {field: row[field] for field in BAR_FIELDS}
            for row in selected if row["quality"] == "VALID"
        ],
        "quarantined": [
            {field: row[field] for field in ("instrument_id", "trade_date", "revision")}
            for row in quarantined
        ],
    }


def preview(raw: bytes, as_of: str):
    snapshot = parse_selected(raw)
    return preview_snapshot(snapshot, raw, as_of)
