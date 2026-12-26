"""Inspect one already-imported TDX file without modifying its source or Raw store."""
import argparse
from collections import Counter
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3

from pfrt.datasets.day_store import read_source
from pfrt.datasets.tdx_real import FORMAT, read_raw_symbol, verify_original, compare_terminal, compare_terminal_batch


def inspect(ledger: Path, source: Path, symbol: str, reference=None):
    if ledger.is_symlink() or source.is_symlink():
        raise ValueError("SYMLINK_NOT_ALLOWED")
    with closing(sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        row = db.execute("SELECT relative,sha256,batch,version,records FROM files "
                         "WHERE symbol=? AND status='IMPORTED'", (symbol,)).fetchone()
    if not row:
        raise ValueError("LEDGER_SYMBOL_NOT_IMPORTED")
    relative, checksum, batch, version, count = row
    if Path(relative).name != relative or "/" in relative or "\x00" in relative:
        raise ValueError("LEDGER_PATH")
    # On Windows the ledger uses separators. On POSIX they may be literal filename bytes.
    original = source / relative
    if not original.is_file() and os.name == "nt":
        original = source.joinpath(*relative.split("\\"))
    if original.is_symlink() or not original.is_file():
        raise ValueError("SOURCE_FILE")
    store = ledger.parent / ("batch-%06d" % batch) / "store"
    saved = read_raw_symbol(store, version, symbol)
    rows = verify_original(read_source(original), checksum, saved)
    if len(rows) != count:
        raise ValueError("LEDGER_COUNT")
    result = dict(format_candidate=FORMAT, symbol=symbol, raw_version=version,
                original_sha256=checksum, records=len(rows),
                first_date=rows[0]["trade_date"], last_date=rows[-1]["trade_date"],
                flags=dict(Counter(flag for row in rows for flag in row["flags"])),
                raw_numeric_comparison="MATCH", exact_float_bits_preserved_in_report=False,
                semantic_status="UNKNOWN", authorization="UNKNOWN",
                independent_terminal_reference="NOT_PROVIDED",
                standard_publication_allowed=False, strict_pit_allowed=False)
    if reference is not None:
        result["terminal_comparison"] = (compare_terminal_batch(rows, reference, symbol=symbol)
            if "references" in reference else compare_terminal(rows, reference, symbol=symbol))
        result["independent_terminal_reference"] = "SUPPLIED_UNVERIFIED"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--symbol", required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--reference", type=Path, help="Independent terminal reference JSON")
    args = parser.parse_args()
    report = args.report.resolve()
    if report.is_relative_to(Path.cwd().resolve()) or report.is_relative_to(args.source.resolve()):
        raise ValueError("REPORT_MUST_BE_OUTSIDE_REPOSITORY_AND_SOURCE")
    reference = None
    if args.reference:
        if args.reference.is_symlink() or not args.reference.is_file() or args.reference.stat().st_size > 65536:
            raise ValueError("REFERENCE_FILE")
        reference = json.loads(args.reference.read_text(encoding="utf-8"))
    result = inspect(args.ledger, args.source, args.symbol, reference)
    fd = os.open(report, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
    print(json.dumps({k: result[k] for k in ("records", "flags", "raw_numeric_comparison",
          "semantic_status", "standard_publication_allowed")}))


if __name__ == "__main__":
    main()
