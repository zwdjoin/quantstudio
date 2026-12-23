"""Read-only local .day structural audit. No paths, prices or identifiers in output."""
import argparse
from collections import Counter
from datetime import date
from functools import lru_cache
import json
import math
import os
from pathlib import Path
import re
import stat

from .catalog import external_root
from .tdx import DAY, MARKETS


FIELD_EVIDENCE = {
    "trading_date": "UNKNOWN",
    "open": "UNKNOWN",
    "high": "UNKNOWN",
    "low": "UNKNOWN",
    "close": "UNKNOWN",
    "volume": "UNKNOWN",
    "amount": "UNKNOWN",
    "tail": "UNKNOWN",
}


@lru_cache(maxsize=32768)
def valid_date(value):
    try:
        date(value // 10000, value // 100 % 100, value % 100)
        return True
    except ValueError:
        return False


def inspect_file(path):
    counts = Counter()
    previous = 0
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        before = os.fstat(stream.fileno())
        if not before.st_size or before.st_size % DAY.size:
            return Counter(malformed_files=1)
        while chunk := stream.read(DAY.size * 4096):
            if len(chunk) % DAY.size:
                return Counter(unstable_files=1)
            for day, o, h, low, c, amount, volume, extra in DAY.iter_unpack(chunk):
                valid = valid_date(day)
                if valid and day == previous:
                    counts["duplicate_dates"] += 1
                elif valid and previous and day < previous:
                    counts["non_monotonic_dates"] += 1
                if not valid or day <= previous:
                    counts["date_errors"] += 1
                if valid:
                    previous = day
                if low <= 0 or not low <= o <= h or not low <= c <= h:
                    counts["ohlc_errors"] += 1
                if not math.isfinite(amount) or amount < 0:
                    counts["amount_errors"] += 1
                if volume == 0 or amount == 0:
                    counts["zero_activity"] += 1
                if extra:
                    counts["nonzero_tail"] += 1
        after = os.fstat(stream.fileno())
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            return Counter(unstable_files=1)
        counts["records"] = before.st_size // DAY.size
    return counts


def discover(directory, totals):
    root = external_root(directory)
    if not root.is_dir():
        raise ValueError("DIRECTORY_REQUIRED")
    files = {}
    def fail(error):
        raise error
    for folder, dirs, names in os.walk(root, followlinks=False, onerror=fail):
        parent = Path(folder)
        dirs[:] = [d for d in dirs if not (parent/d).is_symlink() and
                   ((parent == root and d in MARKETS) or
                    (parent.parent == root and d == "lday"))]
        for name in names:
            if not name.endswith(".day"):
                continue
            path = parent/name
            key = path.relative_to(root).as_posix().replace(chr(92), "/")
            match = re.fullmatch(r"(?:(sh|sz|bj)/lday/)?(sh|sz|bj)([0-9]{6})\.day", key)
            if (not match or match[1] not in (None, match[2])
                    or path.is_symlink() or not path.is_file()):
                totals["rejected_files"] += 1
                continue
            files.setdefault((match[2], match[3]), []).append(path)
    for (market, code), candidates in sorted(files.items()):
        if len(candidates) != 1:
            totals["duplicate_files"] += len(candidates)
            continue
        yield market + code, candidates[0]


def audit(directory):
    totals = Counter()
    for symbol, path in discover(directory, totals):
        totals[symbol[:2]+"_files"] += 1
        try:
            totals.update(inspect_file(path))
        except OSError:
            totals["unreadable_files"] += 1
    return dict(totals)


def build_report(directory):
    """Build a local-safe summary; structural success never upgrades semantics."""
    totals = audit(directory)
    return {
        "schema_version": 1,
        "scope": "local-read-only-aggregate",
        "external_release_allowed": False,
        "evidence": {
            "layout_contract": "INTERNAL_TESTED_SYNTHETIC_ONLY",
            "official_real_tdx_specification": "UNKNOWN",
            "layout_reference": "M22.TDX.PROJECT.SYNTHETIC.CONTRACT",
        },
        "structural_checks": {
            "record_size_bytes": DAY.size,
            "byte_order": "little-endian candidate from project contract; real-source confirmation UNKNOWN",
            "checked": ["record-length-alignment", "date-parse", "date-order", "OHLC-relations",
                        "amount-finite-nonnegative", "zero-activity", "opaque-tail-preserved"],
            "counts": totals,
        },
        "field_assessment": {
            name: {"status": status, "standardized_value": "NOT_EMITTED",
                   "reason": "real TDX semantics/unit/precision evidence not established"}
            for name, status in FIELD_EVIDENCE.items()
        },
        "quality_follow_up": {
            "unit_verification_tasks": [
                "Confirm OHLC raw scale, currency, precision/tick and effective date from authoritative source.",
                "Confirm volume unit and board-lot applicability from authoritative source.",
                "Confirm amount currency, scale, rounding and scope from authoritative source.",
                "Identify tail field semantics or keep it opaque.",
            ],
            "calendar_comparison": "NOT_EVALUATED: no versioned authoritative calendar was supplied",
            "missing_sessions": "UNKNOWN",
            "pit_available_at": "UNKNOWN; strict PIT disabled",
            "history_revision": "UNKNOWN",
        },
        "privacy": {
            "contains_paths": False,
            "contains_instrument_identifiers": False,
            "contains_prices_or_raw_records": False,
            "aggregated_counts_may_fingerprint_source": True,
            "review_and_redact_before_external_sharing": True,
        },
    }


def save_report(report, output, source):
    """Create a new 0600 report outside both the repository and source tree."""
    target = Path(output).expanduser()
    if not target.is_absolute() or target.name in ("", ".", ".."):
        raise ValueError("REPORT_PATH_REQUIRED")
    parent = external_root(target.parent)
    target = parent / target.name
    root = external_root(source)
    if target == root or target.is_relative_to(root):
        raise ValueError("REPORT_MUST_BE_OUTSIDE_SOURCE")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(target, flags, stat.S_IRUSR | stat.S_IWUSR)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(report, sort_keys=True, ensure_ascii=False, indent=2) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        try:
            target.unlink()
        except OSError:
            pass
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory")
    parser.add_argument("--output", help="create a new 0600 aggregate report outside the source/repository")
    try:
        args = parser.parse_args()
        report = build_report(args.directory)
        if args.output:
            save_report(report, args.output, args.directory)
            print(json.dumps({"report_created": True, "external_release_allowed": False}))
        else:
            print(json.dumps(report, sort_keys=True, ensure_ascii=False))
    except (OSError, ValueError):
        parser.error("Cannot audit local directory")
