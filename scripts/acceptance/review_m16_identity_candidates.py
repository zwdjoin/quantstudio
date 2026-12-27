#!/usr/bin/env python3
"""Create a private, read-only M1.6 review of an existing identity candidate file.

The source candidate file is never modified. Detailed security identifiers and
source evidence stay in a caller-selected directory outside the repository.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date, datetime
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _parse_lines(path: Path) -> list[dict]:
    if path.is_symlink() or not path.is_file():
        raise ValueError("INPUT_NOT_REGULAR_FILE")
    result = []
    with path.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                raise ValueError(f"INPUT_JSONL:{line_number}") from None
            if not isinstance(item, dict) or not isinstance(item.get("status"), str):
                raise ValueError(f"INPUT_RECORD:{line_number}")
            result.append(item)
    return result


def _parse_source_date(value: str) -> date:
    if isinstance(value, str) and len(value) == 8 and value.isdigit():
        try:
            return datetime.strptime(value, "%Y%m%d").date()
        except ValueError:
            raise ValueError("PRELISTING_DATE") from None
    try:
        parsed = date.fromisoformat(value)
    except (ValueError, TypeError):
        raise ValueError("PRELISTING_DATE") from None
    if parsed.isoformat() != value:
        raise ValueError("PRELISTING_DATE")
    return parsed


def review(items: list[dict], as_of: str) -> tuple[dict, list[dict]]:
    evaluated = date.fromisoformat(as_of)
    if evaluated.isoformat() != as_of:
        raise ValueError("AS_OF_DATE")
    status_counts = Counter(item["status"] for item in items)
    conflict_by_hint_and_source = Counter()
    conflicts = []
    unknown_prefixes = Counter()
    unknown_candidate_count = Counter()
    unknowns = []
    prelisting = []
    prelisting_by_type_and_gap = Counter()
    for item in items:
        status = item["status"]
        file_id = item.get("source_file_id")
        code = item.get("candidate_code")
        candidates = item.get("candidates") or []
        if status == "CONFLICT":
            sources = sorted({row.get("exchange", "UNKNOWN") for row in candidates})
            hint = {"sh": "SSE", "sz": "SZSE", "bj": "BSE"}.get(
                file_id[:2].lower() if isinstance(file_id, str) else "", "UNKNOWN")
            key = (item.get("conflict_reason", "UNKNOWN"), hint, ",".join(sources))
            conflict_by_hint_and_source[key] += 1
            conflicts.append({
                "source_file_id": file_id,
                "candidate_code": code,
                "file_venue_hint": hint,
                "source_exchanges": sources,
                "reason": item.get("conflict_reason", "UNKNOWN"),
                "review_decision": "KEEP_CONFLICTED; filename hint cannot override structured source",
                "evidence_ids": sorted({row.get("evidence_id") for row in candidates if row.get("evidence_id")}),
            })
        elif status == "UNKNOWN":
            count = len(candidates)
            prefix = code[:2] if isinstance(code, str) and len(code) >= 2 else "UNKNOWN"
            unknown_prefixes[prefix] += 1
            unknown_candidate_count[count] += 1
            unknowns.append({"source_file_id": file_id, "candidate_code": code,
                             "current_source_candidate_count": count,
                             "review_decision": "KEEP_UNKNOWN; no current structured-source match"})
        elif status == "MANUAL_REVIEW_PRE_LISTING_RECORDS":
            interval = item.get("range_check") or {}
            listed_text, first_text = interval.get("listed_date"), interval.get("first_date")
            if not listed_text or not first_text:
                gap_days = None
                gap_group = "DATE_EVIDENCE_MISSING"
            else:
                listed = _parse_source_date(listed_text)
                first = _parse_source_date(first_text)
                gap_days = (listed - first).days
                if gap_days <= 0:
                    raise ValueError("PRELISTING_ORDER")
                gap_group = "8_TO_90_DAYS" if gap_days <= 90 else "OVER_90_DAYS"
            instrument_type = candidates[0].get("instrument_type", "UNKNOWN") if candidates else "UNKNOWN"
            prelisting_by_type_and_gap[(instrument_type, gap_group)] += 1
            prelisting.append({
                "source_file_id": file_id,
                "candidate_code": code,
                "instrument_type": instrument_type,
                "first_raw_date": first_text,
                "source_listed_date": listed_text,
                "days_before_source_listing": gap_days,
                "evidence_ids": sorted({row.get("evidence_id") for row in candidates if row.get("evidence_id")}),
                "review_decision": "KEEP_MANUAL_REVIEW; verify historical identity/listing evidence",
            })
    summary = {
        "schema_version": 1,
        "evaluation_date": as_of,
        "input_record_count": len(items),
        "status_counts": dict(sorted(status_counts.items())),
        "conflict_classification": [
            {"reason": reason, "file_venue_hint": hint, "source_exchanges": source,
             "count": count, "decision": "KEEP_CONFLICTED"}
            for (reason, hint, source), count in sorted(conflict_by_hint_and_source.items())
        ],
        "unknown": {
            "count": status_counts.get("UNKNOWN", 0),
            "candidate_count_distribution": {str(k): v for k, v in sorted(unknown_candidate_count.items())},
            "two_digit_code_prefix_distribution": dict(sorted(unknown_prefixes.items())),
            "interpretation": "descriptive code buckets only; not venue, instrument type, or identity evidence",
        },
        "prelisting_review": {
            "count": status_counts.get("MANUAL_REVIEW_PRE_LISTING_RECORDS", 0),
            "type_and_gap_distribution": [
                {"instrument_type": kind, "gap": gap, "count": count}
                for (kind, gap), count in sorted(prelisting_by_type_and_gap.items())
            ],
        },
        "raw_mutated": False,
        "automatic_identity_promotions": 0,
        "standard_or_pit_admission": False,
    }
    detailed = conflicts + prelisting + unknowns
    return summary, detailed


def _write_private(path: Path, data: bytes) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
    os.chmod(path, 0o600)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate_jsonl", type=Path)
    parser.add_argument("--as-of", required=True, help="ISO calendar date for the review run")
    parser.add_argument("--output-dir", required=True, type=Path,
                        help="new private directory outside the repository")
    args = parser.parse_args(argv)
    output = args.output_dir.absolute()
    if output.exists() or output.is_symlink():
        raise ValueError("OUTPUT_MUST_NOT_EXIST")
    resolved_parent = output.parent.resolve(strict=True)
    output = resolved_parent / output.name
    if output == ROOT or ROOT in output.parents:
        raise ValueError("PRIVATE_OUTPUT_MUST_BE_OUTSIDE_REPOSITORY")
    items = _parse_lines(args.candidate_jsonl)
    summary, detailed = review(items, args.as_of)
    output.mkdir(mode=0o700)
    os.chmod(output, 0o700)
    try:
        _write_private(output / "summary.json", (json.dumps(summary, indent=2, sort_keys=True) + "\n").encode())
        _write_private(output / "review-items.jsonl", b"".join(
            (json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()
            for item in detailed))
    except Exception:
        # Preserve any successfully written private evidence for inspection.
        raise
    print(json.dumps({"status_counts": summary["status_counts"],
                      "private_review_items": len(detailed),
                      "raw_mutated": False,
                      "admission_opened": False}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
