"""Create a private, read-only inventory of a local TDX data directory.

The report contains filenames, hashes and per-file date/count metadata. Keep it
outside the repository in an owner-only directory. Parsing is diagnostic only:
it does not establish official TDX semantics, authorization or PIT.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import sys

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "backend/src"))

from pfrt.datasets.day_audit import discover, valid_date  # noqa: E402
from pfrt.datasets.tdx import DAY  # noqa: E402


def _candidate_day(path: Path) -> dict:
    """Read and diagnose one file without following symlinks or writing to it."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        if before.st_size > 64 * 1024 * 1024:
            raise ValueError("DAY_FILE_SIZE_LIMIT")
        digest = hashlib.sha256()
        raw = bytearray()
        while chunk := os.read(fd, 1024 * 1024):
            digest.update(chunk)
            raw.extend(chunk)
        after = os.fstat(fd)
    finally:
        os.close(fd)
    if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
        raise ValueError("SOURCE_CHANGED_DURING_READ")

    result = {
        "relative_path": path.name,
        "size_bytes": before.st_size,
        "sha256": digest.hexdigest(),
        "mtime_utc": datetime.fromtimestamp(before.st_mtime, timezone.utc).isoformat(),
        "record_size_candidate_bytes": DAY.size,
        "record_count_candidate": None,
        "first_trade_date_candidate": None,
        "last_trade_date_candidate": None,
        "quality_counts": {},
        "parse_status": "PASS_CANDIDATE_LAYOUT" if before.st_size and before.st_size % DAY.size == 0 else "FAIL_LAYOUT",
        "field_semantics": "UNKNOWN",
        "pit_status": "NOT_VERIFIED",
    }
    if not before.st_size or before.st_size % DAY.size:
        result["quality_counts"] = {"misaligned_or_empty_file": 1}
        return result

    counts: Counter[str] = Counter()
    previous = 0
    rows = list(DAY.iter_unpack(raw))
    result["record_count_candidate"] = len(rows)
    valid_rows = [row for row in rows if valid_date(row[0])]
    if valid_rows:
        result["first_trade_date_candidate"] = str(valid_rows[0][0])
        result["last_trade_date_candidate"] = str(valid_rows[-1][0])
    for day, open_raw, high_raw, low_raw, close_raw, amount_raw, volume_raw, tail_raw in rows:
        if not valid_date(day):
            counts["invalid_dates"] += 1
        elif day == previous:
            counts["duplicate_dates"] += 1
        elif previous and day < previous:
            counts["non_monotonic_dates"] += 1
        if valid_date(day):
            previous = day
        if low_raw <= 0 or not low_raw <= open_raw <= high_raw or not low_raw <= close_raw <= high_raw:
            counts["ohlc_relation_errors"] += 1
        if not math.isfinite(amount_raw) or amount_raw < 0:
            counts["amount_nonfinite_or_negative"] += 1
        if volume_raw == 0 or amount_raw == 0:
            counts["zero_activity_candidates"] += 1
        if tail_raw:
            counts["nonzero_opaque_tail"] += 1
    result["quality_counts"] = dict(sorted(counts.items()))
    if any(key not in {"zero_activity_candidates", "nonzero_opaque_tail"} for key in counts):
        result["parse_status"] = "PASS_LAYOUT_WITH_QUALITY_FLAGS"
    return result


def inventory(root: Path) -> dict:
    if root.is_symlink():
        raise ValueError("SOURCE_ROOT_SYMLINK")
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("SOURCE_ROOT_NOT_DIRECTORY")

    extension_counts: Counter[str] = Counter()
    file_count = symlink_count = other_count = 0
    for folder, dirs, names in os.walk(root, followlinks=False):
        current = Path(folder)
        for name in list(dirs):
            if (current / name).is_symlink():
                symlink_count += 1
                dirs.remove(name)
        for name in names:
            path = current / name
            try:
                info = path.lstat()
            except OSError:
                other_count += 1
                continue
            if stat.S_ISLNK(info.st_mode):
                symlink_count += 1
            elif stat.S_ISREG(info.st_mode):
                file_count += 1
                extension_counts[path.suffix.lower() or "<none>"] += 1
            else:
                other_count += 1

    discovery_totals: Counter[str] = Counter()
    files = []
    market_counts: Counter[str] = Counter()
    for symbol, path in discover(root, discovery_totals):
        item = _candidate_day(path)
        item["symbol"] = symbol
        item["market_prefix"] = symbol[:2]
        market_counts[symbol[:2]] += 1
        files.append(item)

    recognized = {(root / item["relative_path"]).resolve() for item in files}
    unrecognized = []
    for folder, _, names in os.walk(root, followlinks=False):
        for name in names:
            path = Path(folder) / name
            if path.suffix.lower() != ".day" or path.resolve() in recognized:
                continue
            try:
                info = path.lstat()
                if not stat.S_ISREG(info.st_mode):
                    continue
                relative = path.relative_to(root).as_posix()
                normalized = relative.replace("\\", "/")
                reason = "UNSUPPORTED_NAME_OR_MARKET_PATH"
                if not re.fullmatch(r"(?:(sh|sz|bj)/lday/)?(sh|sz|bj)[0-9]{6}\.day", normalized):
                    reason = "NAME_OR_LAYOUT_NOT_RECOGNIZED"
                unrecognized.append({
                    "relative_path": relative,
                    "size_bytes": info.st_size,
                    "sha256": _hash_file(path),
                    "reason": reason,
                })
            except OSError:
                unrecognized.append({"relative_path": path.name, "reason": "UNREADABLE"})

    record_count = sum(item["record_count_candidate"] or 0 for item in files)
    dates = [item[key] for item in files for key in
             ("first_trade_date_candidate", "last_trade_date_candidate") if item[key]]
    sizes = [item["size_bytes"] for item in files]
    return {
        "schema_version": 1,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "READ_ONLY_LOCAL_TDX_ASSET_INVENTORY",
        "source_root": str(root),
        "source_files_unchanged_by_tool": True,
        "admission": {
            "level": "LOCAL_REAL_CANDIDATE",
            "field_semantics": "UNKNOWN",
            "authorization": "NOT_ASSESSED_BY_INVENTORY",
            "strict_pit": "NOT_VERIFIED",
            "standard_publication": "DISABLED",
        },
        "directory_inventory": {
            "regular_file_count": file_count,
            "symlink_count_not_followed": symlink_count,
            "other_entry_count": other_count,
            "extension_counts": dict(sorted(extension_counts.items())),
            "recognized_day_file_count": len(files),
            "unrecognized_day_candidates": dict(discovery_totals),
            "unrecognized_day_files": unrecognized,
            "market_prefix_file_counts": dict(sorted(market_counts.items())),
            "aggregate_candidate_record_count": record_count,
            "candidate_date_min": min(dates) if dates else None,
            "candidate_date_max": max(dates) if dates else None,
            "aggregate_bytes": sum(sizes),
            "file_size_min_bytes": min(sizes) if sizes else None,
            "file_size_max_bytes": max(sizes) if sizes else None,
            "record_format_candidate_bytes": DAY.size,
            "other_data_types_present_in_scope": sorted(
                ext for ext in extension_counts if ext != ".day"),
        },
        "files": files,
        "limitations": [
            "Candidate binary parsing does not prove an official TDX format or field semantics.",
            "Filename market/code are source identifiers only; instrument type/name/lifecycle are not inferred.",
            "File modification time is not a vendor publication, download or historical availability time.",
            "An absent file/record is not evidence of suspension or non-trading.",
            "Only the exact source_root supplied to this command is inventoried.",
        ],
    }


def save_private_report(report: dict, output: Path, source_root: Path) -> None:
    if not output.is_absolute() or output.is_symlink():
        raise ValueError("REPORT_PATH_INVALID")
    parent = output.parent.resolve(strict=True)
    output = parent / output.name
    source = source_root.resolve(strict=True)
    if output == source or output.is_relative_to(source) or output.parent.is_relative_to(source):
        raise ValueError("REPORT_MUST_BE_OUTSIDE_SOURCE")
    mode = parent.stat().st_mode
    if not hasattr(os, "getuid") or parent.stat().st_uid != os.getuid() or mode & 0o077:
        raise ValueError("REPORT_DIRECTORY_NOT_PRIVATE")
    fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(report, stream, sort_keys=True, ensure_ascii=False, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())


def _hash_file(path: Path) -> str:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    digest = hashlib.sha256()
    try:
        before = os.fstat(fd)
        if before.st_size > 64 * 1024 * 1024:
            raise ValueError("DAY_FILE_SIZE_LIMIT")
        while chunk := os.read(fd, 1024 * 1024):
            digest.update(chunk)
        after = os.fstat(fd)
    finally:
        os.close(fd)
    if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
        raise ValueError("SOURCE_CHANGED_DURING_READ")
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True, help="one explicitly scoped local TDX root")
    parser.add_argument("--output", type=Path, required=True, help="new report in a private directory outside source")
    args = parser.parse_args()
    try:
        report = inventory(args.root)
        save_private_report(report, args.output, args.root)
    except (OSError, ValueError) as exc:
        print(str(exc) or type(exc).__name__, file=sys.stderr)
        return 2
    summary = report["directory_inventory"]
    print(json.dumps({
        "report_created": True,
        "regular_files": summary["regular_file_count"],
        "recognized_day_files": summary["recognized_day_file_count"],
        "candidate_records": summary["aggregate_candidate_record_count"],
        "field_semantics": report["admission"]["field_semantics"],
        "pit": report["admission"]["strict_pit"],
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
