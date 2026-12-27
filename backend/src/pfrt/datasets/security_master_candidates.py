"""Exact-code security-master candidate matching with fail-closed decisions.

TDX filename strings provide a candidate numeric code only. Venue and asset
type are always supplied by an independently acquired structured source row.
This module never reads files or fetches data.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Iterable
import re


@dataclass(frozen=True)
class SecurityMasterRow:
    source_id: str
    source_version: str
    evidence_id: str
    code: str
    exchange: str
    instrument_type: str
    name: str
    listed_date: str | None
    delisted_date: str | None = None
    historical_alias: bool = False

    def __post_init__(self):
        if not all(isinstance(v, str) and v for v in (
                self.source_id, self.source_version, self.evidence_id, self.code,
                self.exchange, self.instrument_type, self.name)):
            raise ValueError("SECURITY_MASTER_REQUIRED_FIELD")
        if not re.fullmatch(r"\d{6}", self.code):
            raise ValueError("SECURITY_MASTER_CODE")
        if self.listed_date:
            _date(self.listed_date)
        if self.delisted_date:
            _date(self.delisted_date)
            if not self.listed_date or self.delisted_date <= self.listed_date:
                raise ValueError("SECURITY_MASTER_INTERVAL")


def _date(value: str) -> date:
    try:
        parsed = date.fromisoformat(value)
    except (ValueError, TypeError):
        raise ValueError("SECURITY_MASTER_DATE") from None
    if parsed.isoformat() != value:
        raise ValueError("SECURITY_MASTER_DATE")
    return parsed


def candidate_code(file_identifier: str) -> str | None:
    """Extract only a six-digit candidate; do not infer venue/type from prefix."""
    if not isinstance(file_identifier, str):
        return None
    match = re.fullmatch(r"[A-Za-z]+(\d{6})", file_identifier)
    return match.group(1) if match else None


def candidate_exchange_hint(file_identifier: str) -> str | None:
    """Return a weak venue hint from the TDX file identifier, never an identity."""
    if not isinstance(file_identifier, str):
        return None
    match = re.fullmatch(r"([A-Za-z]+)\d{6}", file_identifier)
    if not match:
        return None
    return {"sh": "SSE", "sz": "SZSE", "bj": "BSE"}.get(match.group(1).lower())


def match_security_candidates(file_identifiers: Iterable[str],
                              source_rows: Iterable[SecurityMasterRow]) -> list[dict]:
    rows = tuple(source_rows)
    by_code: dict[str, list[SecurityMasterRow]] = {}
    for row in rows:
        by_code.setdefault(row.code, []).append(row)
    output = []
    for file_id in sorted(set(file_identifiers)):
        code = candidate_code(file_id)
        candidates = by_code.get(code, []) if code else []
        current = [row for row in candidates if not row.historical_alias]
        exchange_hint = candidate_exchange_hint(file_id)
        exchanges = {row.exchange for row in current}
        # A TDX prefix may disambiguate multiple independently sourced exact-code
        # records only when it agrees with the venue explicitly stated by a source.
        # It cannot create a candidate or override a source contradiction.
        if exchange_hint and current:
            matching = [row for row in current if row.exchange == exchange_hint]
            if not matching:
                output.append({"source_file_id": file_id, "candidate_code": code,
                               "status": "CONFLICT", "candidates": candidates,
                               "selected_candidate": None,
                               "conflict_reason": "FILE_VENUE_HINT_DISAGREES_WITH_SOURCE"})
                continue
            if len(exchanges) > 1:
                current = matching
        identities = {(row.exchange, row.code, row.instrument_type, row.name,
                       row.listed_date, row.delisted_date) for row in current}
        if len(identities) == 1 and current and current[0].instrument_type == "UNKNOWN":
            status = "MANUAL_REVIEW_UNCLASSIFIED_INSTRUMENT_TYPE"
        elif len(identities) == 1 and current:
            status = "AUTO_CONFIRMED_CURRENT_IDENTITY"
        elif len(identities) > 1:
            status = "CONFLICT"
        elif candidates:
            status = "MANUAL_REVIEW_HISTORICAL_ALIAS"
        else:
            status = "UNKNOWN"
        output.append({"source_file_id": file_id, "candidate_code": code,
                       "status": status, "candidates": candidates,
                       "selected_candidate": current[0] if status == "AUTO_CONFIRMED_CURRENT_IDENTITY" else None,
                       "conflict_reason": "SOURCE_ROWS_DISAGREE" if status == "CONFLICT" else None})
    return output


def summarize_matches(matches: Iterable[dict]) -> dict:
    from collections import Counter
    items = tuple(matches)
    counts = Counter(item["status"] for item in items)
    by_market = Counter()
    by_type = Counter()
    by_source = Counter()
    for item in items:
        if item["status"] != "AUTO_CONFIRMED_CURRENT_IDENTITY":
            continue
        row = item.get("selected_candidate")
        if row is None:
            chosen = [candidate for candidate in item["candidates"] if not candidate.historical_alias]
            row = chosen[0] if chosen else None
        if row is not None:
            by_market[row.exchange] += 1
            by_type[row.instrument_type] += 1
            by_source[row.source_id] += 1
    return {"file_count": len(items), "status_counts": dict(sorted(counts.items())),
            "confirmed_by_market": dict(sorted(by_market.items())),
            "confirmed_by_type": dict(sorted(by_type.items())),
            "confirmed_by_source": dict(sorted(by_source.items()))}
