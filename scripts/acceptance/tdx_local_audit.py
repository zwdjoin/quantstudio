"""Read-only local TDX audit. Candidate units are hypotheses until independently verified."""
import argparse
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import struct
import sqlite3

ROOT = Path(__file__).resolve().parents[2]
FIELDS = ("open", "high", "low", "close", "amount", "volume", "tail")


def decode(data, symbol):
    if not data or len(data) % 32:
        raise ValueError("TDX_TRUNCATED_OR_EMPTY")
    rows, issues, previous = [], [], 0
    for i in range(len(data) // 32):
        offset = i * 32
        day, o, h, l, c = struct.unpack_from("<5I", data, offset)
        amount = struct.unpack_from("<f", data, offset + 20)[0]
        volume, tail = struct.unpack_from("<2I", data, offset + 24)
        try:
            iso = date(day // 10000, day // 100 % 100, day % 100).isoformat()
        except ValueError:
            iso = None
            issues.append({"row": i, "reason": "DATE_INVALID"})
        if day <= previous:
            issues.append({"row": i, "reason": "DATE_ORDER_OR_DUPLICATE"})
        if not 0 < l <= min(o, c) <= max(o, c) <= h:
            issues.append({"row": i, "reason": "OHLC_RANGE"})
        if not math.isfinite(amount) or amount < 0:
            issues.append({"row": i, "reason": "AMOUNT_RANGE"})
        try:
            date(day // 10000, day // 100 % 100, day % 100)
            valid = True
        except ValueError:
            valid = False
        quality = ("DATE" if not valid or day <= previous else
                   "OHLC" if not 0 < l <= min(o, c) <= max(o, c) <= h else
                   "AMOUNT" if not math.isfinite(amount) or amount < 0 else
                   "ZERO_ACTIVITY" if not volume or not amount else "UNCHECKED_UNITS")
        if valid:
            previous = max(previous, day)
        rows.append(dict(symbol=symbol, source_row=i, trade_date=day, open_raw=o,
                         high_raw=h, low_raw=l, close_raw=c, amount_raw=amount,
                         volume_raw=volume, tail_raw=tail, quality=quality))
    return rows, issues


def rows_fingerprint(rows, symbol):
    """Canonical numeric rows, including the original float32 bit pattern."""
    normalized = []
    for row in sorted(rows, key=lambda r: (r.get("source_row") is None, r.get("source_row", 0))):
        item = {k: row.get(k) for k in ("source_row", "trade_date", "open_raw", "high_raw",
                "low_raw", "close_raw", "volume_raw", "tail_raw", "quality")}
        item["symbol"] = row.get("symbol", symbol)
        amount = row.get("amount_raw")
        item["amount_float32"] = None if amount is None else struct.pack("<f", amount).hex()
        normalized.append(item)
    return hashlib.sha256(json.dumps(normalized, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def compare_raw(rows, raw_rows, manifest_hash, actual_hash):
    issues = []
    if manifest_hash != actual_hash:
        issues.append({"reason": "SOURCE_HASH_MISMATCH"})
    if len(rows) != len(raw_rows):
        issues.append({"reason": "ROW_COUNT", "original": len(rows), "raw": len(raw_rows)})
    by_index = defaultdict(list)
    for row in raw_rows:
        by_index[row.get("source_row")].append(row)
    expected_indices = {r["source_row"] for r in rows}
    for index in by_index.keys() - expected_indices:
        issues.append({"reason": "EXTRA_RAW_ROW", "row": index})
    for row in rows:
        i = row["source_row"]
        matches = by_index.get(i, [])
        if len(matches) != 1:
            issues.append({"reason": "MISSING_OR_DUPLICATE_RAW_ROW", "row": i})
            continue
        other = matches[0]
        if other.get("symbol", row["symbol"]) != row["symbol"]:
            issues.append({"reason": "SYMBOL_MISMATCH", "row": i})
        for key in ("trade_date", "open_raw", "high_raw", "low_raw", "close_raw",
                    "amount_raw", "volume_raw", "tail_raw", "quality"):
            a, b = row[key], other.get(key)
            bits_differ = (key == "amount_raw" and isinstance(b, (int, float)) and
                           struct.pack("<f", a) != struct.pack("<f", b))
            if a != b or bits_differ or isinstance(a, float) and not math.isfinite(a):
                issues.append({"reason": "FIELD_MISMATCH", "row": i, "field": key,
                               "original": a if not isinstance(a, float) or math.isfinite(a) else None,
                               "raw": b if not isinstance(b, float) or math.isfinite(b) else None})
    return issues


def compare_reference(rows, reference):
    """Compare displayed reference values under explicit candidate scales."""
    if (reference.get("price_basis") not in ("RAW", "RAW_HYPOTHESIS") or not reference.get("source")
            or not rows or reference.get("symbol") != rows[0]["symbol"]):
        raise ValueError("REFERENCE_SCOPE")
    scales = reference["display_to_candidate"]
    decimals = reference["display_decimals"]
    fields = ("open", "high", "low", "close", "volume", "turnover")
    if set(scales) != set(fields) or set(decimals) != set(fields):
        raise ValueError("REFERENCE_UNITS")
    factors = {k: Decimal(str(scales[k])) for k in fields}
    if any(not v.is_finite() or v <= 0 for v in factors.values()) or any(
            type(decimals[k]) is not int or not 0 <= decimals[k] <= 8 for k in fields):
        raise ValueError("REFERENCE_UNITS")
    by_day = defaultdict(list)
    for row in rows:
        by_day[row["trade_date"]].append(row)
    results, seen = [], set()
    for ref in reference["rows"]:
        d = date.fromisoformat(ref["date"])
        key = int(d.strftime("%Y%m%d"))
        if key in seen:
            raise ValueError("REFERENCE_DUPLICATE_DATE")
        seen.add(key)
        matches = by_day.get(key, [])
        if len(matches) != 1:
            results.append({"date": ref["date"], "status": "NOT VERIFIED", "reason": "DATE_MISSING_OR_DUPLICATE"})
            continue
        row = matches[0]
        values = {k: Decimal(row[k + "_raw"]) / 100 for k in fields[:4]}
        values.update(volume=Decimal(row["volume_raw"]),
                      turnover=Decimal.from_float(row["amount_raw"]))
        checks = {}
        for k in fields:
            observed = Decimal(str(ref[k])) * factors[k]
            if not observed.is_finite() or not values[k].is_finite():
                raise ValueError("REFERENCE_NUMBER")
            tolerance = factors[k] * Decimal(1).scaleb(-decimals[k]) / 2
            delta = values[k] - observed
            checks[k] = {"delta": str(delta), "within_display_rounding": abs(delta) <= tolerance}
            if k == "turnover":
                bits = struct.unpack("<I", struct.pack("<f", row["amount_raw"]))[0]
                adjacent = struct.unpack("<f", struct.pack("<I", min(bits + 1, 0x7f7fffff)))[0]
                half_ulp = abs(Decimal.from_float(adjacent) - values[k]) / 2
                checks[k]["within_display_and_float32_rounding"] = abs(delta) <= tolerance + half_ulp
        results.append({"date": ref["date"], "fields": checks,
                        "status": "PASS" if all(x["within_display_rounding"] for x in checks.values()) else "FAIL"})
    return results


def continuity_diagnostics(rows, events, symbol):
    """Price jumps are diagnostic only and cannot identify corporate actions."""
    if events and (events.get("symbol") != symbol or not events.get("source")):
        raise ValueError("EVENT_SCOPE")
    indexed = {}
    for event in (events or {}).get("events", []):
        d = date.fromisoformat(event["date"]).isoformat()
        if d in indexed:
            raise ValueError("EVENT_DUPLICATE")
        indexed[d] = event
    prior, jumps, observations = None, [], []
    for row in rows:
        if row["quality"] not in ("VALID", "UNCHECKED_UNITS"):
            continue
        raw_date = str(row["trade_date"])
        d = date(int(raw_date[:4]), int(raw_date[4:6]), int(raw_date[6:8])).isoformat()
        close = Decimal(row["close_raw"])
        change = (close / prior - 1) if prior else None
        if change is not None and abs(change) >= Decimal("0.10"):
            jumps.append({"date": d, "candidate_close_change": str(change)})
        if d in indexed:
            observations.append({"date": d, "event_type": indexed[d]["type"],
                                 "candidate_close_change": None if change is None else str(change)})
        prior = close
    return {"status": "NOT VERIFIED", "event_date_presence": bool(observations),
            "coverage": "UNKNOWN", "price_basis": "RAW_HYPOTHESIS",
            "source": events.get("source") if events else None, "jumps_at_least_10_percent": jumps,
            "event_observations": observations, "unmatched_events": sorted(set(indexed) -
                {r["date"] for r in observations})}


def compare_experimental(rows, converted, symbol):
    """Verify the existing experimental mapping, without treating it as Standard."""
    expected, seen, previous = {}, set(), ""
    for row in rows:
        value = str(row["trade_date"])
        try:
            d = date(int(value[:4]), int(value[4:6]), int(value[6:8])).isoformat()
            if len(value) != 8:
                continue
        except ValueError:
            continue
        ordered = not previous or d >= previous
        previous = max(previous, d)
        if d in seen:
            expected.pop(d, None)
            continue
        seen.add(d)
        if ordered and row["quality"] in ("VALID", "UNCHECKED_UNITS"):
            expected[d] = row
    issues = []
    indexed = defaultdict(list)
    for d, payload in converted:
        indexed[d].append(payload)
    for d in indexed.keys() - expected.keys():
        issues.append({"reason": "EXTRA_CONVERTED_DATE", "date": d})
    for d, raw in expected.items():
        found = indexed.get(d, [])
        if len(found) != 1:
            issues.append({"reason": "MISSING_OR_DUPLICATE_CONVERTED", "date": d})
            continue
        bar = found[0]
        if (bar.get("symbol"), bar.get("exchange"), bar.get("trade_date")) != (symbol[2:], symbol[:2].upper(), d):
            issues.append({"reason": "CONVERTED_IDENTITY", "date": d})
        saved = bar.get("raw", {})
        for field in ("source_row", "trade_date", "open_raw", "high_raw", "low_raw",
                      "close_raw", "amount_raw", "volume_raw", "tail_raw", "quality"):
            a, b = raw[field], saved.get(field)
            if a != b or field == "amount_raw" and b is not None and struct.pack("<f", a) != struct.pack("<f", b):
                issues.append({"reason": "CONVERTED_RAW_LINEAGE", "date": d, "field": field})
        values = {k: Decimal(raw[k + "_raw"]) / 100 for k in ("open", "high", "low", "close")}
        values.update(volume=Decimal(raw["volume_raw"]), turnover=Decimal.from_float(raw["amount_raw"]))
        for field, value in values.items():
            try:
                same = Decimal(str(bar[field])) == value
            except (KeyError, InvalidOperation):
                same = False
            if not same:
                issues.append({"reason": "CONVERTED_FIELD", "date": d, "field": field})
    return issues


def read_experimental(root, version, symbol, raw_version):
    path = root / "experimental.sqlite"
    if path.is_symlink() or not path.is_file():
        raise ValueError("EXPERIMENTAL_CATALOG")
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        entry = db.execute("SELECT manifest FROM versions WHERE id=?", (version,)).fetchone()
        if not entry:
            raise ValueError("EXPERIMENTAL_VERSION")
        manifest = json.loads(entry[0])
        spec = {k: v for k, v in manifest.items() if k not in ("version", "imported_at")}
        spec_hash = hashlib.sha256(json.dumps(spec, sort_keys=True, separators=(",", ":"),
                                              allow_nan=False).encode()).hexdigest()
        if spec_hash != version:
            raise ValueError("EXPERIMENTAL_MANIFEST_HASH")
        report = manifest.get("reports", {}).get(symbol, {})
        if (manifest.get("scope") != "LOCAL_REAL_NON_PIT" or report.get("raw_version") != raw_version):
            raise ValueError("EXPERIMENTAL_LINEAGE")
        rows = [(d, json.loads(p)) for d, p in db.execute(
            "SELECT day,payload FROM bars WHERE version=? AND symbol=? ORDER BY day", (version, symbol))]
    return rows, report


def read_reference(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024 * 1024:
        raise ValueError("REFERENCE_FILE")
    return json.loads(path.read_text(encoding="utf-8"))


def target_is_inside(path, root):
    return path.resolve().is_relative_to(root.resolve())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source-file", type=Path, required=True)
    p.add_argument("--symbol", required=True)
    p.add_argument("--raw-root", type=Path)
    p.add_argument("--raw-version")
    p.add_argument("--experimental-root", type=Path)
    p.add_argument("--experimental-version")
    p.add_argument("--reference", type=Path)
    p.add_argument("--events", type=Path, help="Optional independently supplied corporate-action reference")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--authorized-local", action="store_true")
    a = p.parse_args()
    if not a.authorized_local:
        p.error("explicit local read consent required")
    if not re.fullmatch(r"(sh|sz|bj)[0-9]{6}", a.symbol):
        p.error("invalid symbol")
    if a.raw_root and target_is_inside(a.output, a.raw_root):
        p.error("output must be outside Raw storage")
    for version in (a.raw_version, a.experimental_version):
        if version and not re.fullmatch(r"[a-f0-9]{64}", version):
            p.error("invalid version")
    if bool(a.experimental_root) != bool(a.experimental_version) or a.experimental_root and not a.raw_version:
        p.error("experimental audit requires both experimental options and a Raw version")
    if bool(a.raw_root) != bool(a.raw_version):
        p.error("raw root and version required together")
    target = a.output.absolute()
    if (target.resolve().is_relative_to(ROOT) or target.is_symlink()
            or target.resolve().is_relative_to(a.source_file.absolute().parent.resolve())):
        p.error("output must be new and outside repository")
    parent = target.parent.stat()
    if parent.st_uid != os.getuid() or parent.st_mode & 0o077:
        p.error("output directory must be private")
    name = a.source_file.name.replace(chr(92), "/").split("/")[-1]
    if name.lower() != a.symbol + ".day":
        p.error("source symbol mismatch")
    fd = os.open(a.source_file, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        before = os.fstat(f.fileno())
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= 64 * 1024**2:
            raise ValueError("SOURCE_SIZE")
        data = f.read(64 * 1024**2 + 1)
        after = os.fstat(f.fileno())
        if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
                after.st_size, after.st_mtime_ns, after.st_ctime_ns) or len(data) != before.st_size:
            raise ValueError("SOURCE_CHANGED")
    rows, issues = decode(data, a.symbol)
    sha = hashlib.sha256(data).hexdigest()
    raw_check = {"status": "NOT VERIFIED"}
    if a.raw_root:
        from pfrt.datasets.day_store import manifest_at
        from pfrt.datasets.tdx_real import read_raw_symbol
        _, manifest = manifest_at(a.raw_root, a.raw_version)
        raw_rows = read_raw_symbol(a.raw_root, a.raw_version, a.symbol)
        differences = compare_raw(rows, raw_rows, manifest["hashes"].get(a.symbol), sha)
        original_fingerprint = rows_fingerprint(rows, a.symbol)
        raw_fingerprint = rows_fingerprint(raw_rows, a.symbol)
        raw_check = {"status": "FAIL" if differences or original_fingerprint != raw_fingerprint else "PASS",
                     "version": a.raw_version, "records": len(raw_rows),
                     "original_rows_sha256": original_fingerprint, "raw_rows_sha256": raw_fingerprint,
                     "differences": differences}
    conversion_check = {"status": "NOT VERIFIED"}
    if a.experimental_root:
        if target_is_inside(a.output, a.experimental_root):
            p.error("output must be outside experimental storage")
        converted, manifest_report = read_experimental(a.experimental_root, a.experimental_version,
                                                       a.symbol, a.raw_version)
        differences = compare_experimental(rows, converted, a.symbol)
        conversion_check = {"status": "FAIL" if differences or len(converted) != manifest_report.get("accepted")
                            else "PASS", "version": a.experimental_version, "records": len(converted),
                            "converted_rows_sha256": hashlib.sha256(json.dumps(converted, sort_keys=True,
                                separators=(",", ":"), allow_nan=False).encode()).hexdigest(),
                            "manifest_input": manifest_report.get("input"),
                            "manifest_rejected": len(manifest_report.get("rejected", [])),
                            "differences": differences, "classification": "EXPERIMENTAL_NOT_STANDARD"}
    reference_check = {"status": "NOT VERIFIED"}
    if a.reference:
        reference = read_reference(a.reference)
        results = compare_reference(rows, reference)
        reference_check = {"source": reference["source"], "evidence_type": reference.get("evidence_type", "UNKNOWN"),
            "price_basis": reference["price_basis"], "status": "FAIL" if any(
            r["status"] == "FAIL" for r in results) else "NOT VERIFIED" if not results or any(
            r["status"] == "NOT VERIFIED" for r in results) else "PASS",
            "scope": "sample under candidate units and display rounding", "results": results}
    events = read_reference(a.events) if a.events else None
    continuity = continuity_diagnostics(rows, events, a.symbol)
    report = {"symbol": a.symbol, "source_sha256": sha, "records": len(rows),
              "first_date": rows[0]["trade_date"], "last_date": rows[-1]["trade_date"],
              "structural_issues": issues, "raw_ledger": raw_check, "experimental": conversion_check,
              "standard": "NOT VERIFIED", "reference": reference_check, "continuity": continuity,
              "candidate_mapping": "price/100, volume*1, amount*1; unverified",
              "vendor_license": "UNKNOWN", "historical_availability": "UNKNOWN",
              "strict_pit_allowed": False, "standard_allowed": False}
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as out:
        json.dump(report, out, ensure_ascii=False, indent=2, allow_nan=False)
    print(json.dumps({"records": len(rows), "structural_issues": len(issues),
                      "raw_ledger": raw_check["status"], "experimental": conversion_check["status"],
                      "reference": reference_check["status"]}))
    if issues or any(r["status"] == "FAIL" for r in (raw_check, conversion_check, reference_check)):
        return 1
    if (a.raw_root and raw_check["status"] != "PASS") or (a.reference and reference_check["status"] != "PASS"):
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
