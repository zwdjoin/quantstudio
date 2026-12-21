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

from .catalog import external_root
from .tdx import DAY, MARKETS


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
                if not valid_date(day) or day <= previous:
                    counts["date_errors"] += 1
                if low <= 0 or not low <= o <= h or not low <= c <= h:
                    counts["ohlc_errors"] += 1
                if not math.isfinite(amount) or amount < 0:
                    counts["amount_errors"] += 1
                if volume == 0 or amount == 0:
                    counts["zero_activity"] += 1
                if extra:
                    counts["nonzero_tail"] += 1
                previous = day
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory")
    try:
        print(json.dumps(audit(parser.parse_args().directory), sort_keys=True))
    except (OSError, ValueError):
        parser.error("Cannot audit local directory")
