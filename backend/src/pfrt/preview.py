"""Offline synthetic daily bar preflight. Never publish or update a catalog."""
import argparse
import hashlib
import json
import re
from pathlib import Path

from .datasets.center_model import KEYS, validate
from .datasets.model import utc

MAX_BYTES = 65536


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("DUPLICATE_JSON_KEY")
        result[key] = value
    return result


def preview(raw: bytes, as_of: str):
    if len(raw) > MAX_BYTES:
        raise ValueError("INPUT_TOO_LARGE")
    cutoff = utc(as_of)
    data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_object)
    if not isinstance(data, dict) or any(
        data.get(k, []) != [] for k in ("facts", "actions", "factors", "action_corrections")
    ):
        raise ValueError("DAILY_BARS_ONLY")
    snapshot = validate(data)
    bars = snapshot["market_bar"]
    if not bars:
        raise ValueError("EMPTY_BARS")
    visible = {}
    for row in bars:
        if row["available_at"] > cutoff:
            continue
        key = tuple(row[field] for field in KEYS["market_bar"])
        if key not in visible or visible[key]["revision"] < row["revision"]:
            visible[key] = row

    # Never fall back to an older valid price when a correction is quarantined.
    rows = [visible[key] for key in sorted(visible)]
    rejected = [r for r in rows if r["quality"] != "VALID"]
    return {
        "synthetic": True,
        "source": snapshot["source"],
        "license": snapshot["license"],
        "input_sha256": hashlib.sha256(raw).hexdigest(),
        "as_of": cutoff,
        "price_mode": "raw",
        "quarantined": [{k: r[k] for k in ("instrument_id", "trade_date", "revision")}
                        for r in rejected],
        "rows": [r for r in rows if r["quality"] == "VALID"],
    }


def main():
    parser = argparse.ArgumentParser(description="预览合成日线，仅读取本地 JSON")
    parser.add_argument("file", type=Path)
    parser.add_argument("--as-of", required=True)
    args = parser.parse_args()
    try:
        if not args.file.is_file():
            raise ValueError("FILE_REQUIRED")
        with args.file.open("rb") as stream:
            result = preview(stream.read(MAX_BYTES + 1), args.as_of)
    except (OSError, ValueError, TypeError, RecursionError, OverflowError) as error:
        code = str(error)
        parser.error(code if re.fullmatch("[A-Z_]{1,64}", code) else "INVALID_INPUT")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
