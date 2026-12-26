"""Read-only access to the TDX DAY files that exist in one configured root.

Returned price/volume/turnover values are explicitly labelled hypotheses. This
module never writes to the source or creates Standard/PIT records.
"""
from __future__ import annotations

from collections import Counter
from datetime import date
import hashlib
import os
from pathlib import Path
import re
import stat

from .catalog import external_root
from .day_audit import discover
from .tdx_real import inspect_bytes
from .experimental_real import candidates

SYMBOL = re.compile(r"(?:sh|sz|bj)[0-9]{6}")
MAX_PAGE = 100


def _files(root: Path) -> tuple[Path, dict[str, Path]]:
    safe_root = external_root(root)
    totals: Counter[str] = Counter()
    found: dict[str, Path] = {}
    for symbol, path in discover(safe_root, totals):
        found[symbol] = path
    return safe_root, found


def list_assets(root: Path, *, query: str = "", offset: int = 0, limit: int = 50) -> dict:
    if not isinstance(query, str) or len(query) > 100 or not query.isascii():
        raise ValueError("LOCAL_TDX_QUERY_INVALID")
    if type(offset) is not int or not 0 <= offset <= 1_000_000:
        raise ValueError("LOCAL_TDX_QUERY_INVALID")
    if type(limit) is not int or not 1 <= limit <= MAX_PAGE:
        raise ValueError("LOCAL_TDX_QUERY_INVALID")
    root, files = _files(root)
    q = query.lower()
    symbols = sorted(symbol for symbol in files if q in symbol)
    page = symbols[offset:offset + limit]
    return {
        "scope": "LOCAL_REAL",
        "source": "TDX_LOCAL",
        "items": [{"symbol": symbol, "name": None, "asset_type": "UNKNOWN",
                   "market_prefix": symbol[:2]} for symbol in page],
        "total": len(symbols),
        "offset": offset,
        "limit": limit,
        "identity_status": "SOURCE_CODE_ONLY",
        "pit_status": "NOT_VERIFIED",
        "standard_allowed": False,
        "source_root_configured": bool(root),
    }


def _read_file(path: Path) -> bytes:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= 64 * 1024 * 1024:
            raise ValueError("LOCAL_TDX_FILE_INVALID")
        chunks = []
        remaining = before.st_size
        while remaining:
            chunk = os.read(fd, min(1024 * 1024, remaining))
            if not chunk:
                raise ValueError("LOCAL_TDX_SOURCE_CHANGED")
            chunks.append(chunk)
            remaining -= len(chunk)
        if os.read(fd, 1):
            raise ValueError("LOCAL_TDX_SOURCE_CHANGED")
        after = os.fstat(fd)
    finally:
        os.close(fd)
    if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
        raise ValueError("LOCAL_TDX_SOURCE_CHANGED")
    return b"".join(chunks)


def query_bars(root: Path, symbol: str, *, start: str = "0001-01-01",
               end: str = "9999-12-31") -> dict:
    if not isinstance(symbol, str) or not SYMBOL.fullmatch(symbol):
        raise ValueError("LOCAL_TDX_QUERY_INVALID")
    try:
        begin, finish = date.fromisoformat(start), date.fromisoformat(end)
    except (TypeError, ValueError):
        raise ValueError("LOCAL_TDX_QUERY_INVALID") from None
    if begin.isoformat() != start or finish.isoformat() != end or begin > finish:
        raise ValueError("LOCAL_TDX_QUERY_INVALID")
    _, files = _files(root)
    path = files.get(symbol)
    if path is None:
        raise KeyError("LOCAL_TDX_SYMBOL_NOT_FOUND")
    raw = _read_file(path)
    source_version = hashlib.sha256(raw).hexdigest()
    inspected = inspect_bytes(raw)
    for row in inspected:
        row["trade_date"] = str(row["date_raw"])
        row["quality"] = "UNCHECKED_UNITS"
    accepted, rejected = candidates(inspected, symbol, start, end)
    rows = [accepted[key] for key in sorted(accepted)]
    return {
        "scope": "LOCAL_REAL",
        "dataset": "TDX_DAY_CANDIDATE",
        "source": "TDX_LOCAL",
        "source_version": source_version,
        "source_file": path.name,
        "symbol": symbol,
        "identity_status": "SOURCE_CODE_ONLY",
        "price_basis": "ORIGINAL_FILE_CANDIDATE; adjustment status UNKNOWN",
        "semantics": {
            "trade_date": "candidate YYYYMMDD decode",
            "price": "candidate raw/100 CNY; not official .day semantics",
            "volume": "raw integer multiplier 1 candidate; unit UNKNOWN",
            "turnover": "float32 raw multiplier 1 candidate; unit UNKNOWN",
            "tail": "opaque raw integer preserved",
        },
        "hypotheses": {"price_divisor": "100", "volume_multiplier": "1",
                       "turnover_multiplier": "1"},
        "pit_status": "NOT_VERIFIED",
        "calendar_status": "NOT_VERIFIED",
        "corporate_actions_status": "NOT_VERIFIED",
        "quality_status": "CANDIDATE_ONLY",
        "standard_allowed": False,
        "historical_availability_claimed": False,
        "rows": rows,
        "quality": {"input_records": len(inspected), "candidate_records": len(rows),
                    "rejected_records": len(rejected), "rejected": rejected},
        "limitations": [
            "The file hash is an immutable identifier for these bytes, not a historical snapshot chain.",
            "Observed rows are not an official trading calendar; missing dates are unknown.",
            "Prices are original-file candidates; adjustment status and company actions are unknown.",
            "The source code is not a verified security identity, name, asset type or lifecycle.",
            "Candidate volume and turnover units must not be used as verified quantities or amounts.",
            "No historical available_at is created; strict PIT and Standard are disabled.",
        ],
    }
