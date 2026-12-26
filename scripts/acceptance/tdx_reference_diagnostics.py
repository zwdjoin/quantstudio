"""Keep explicit TDX unit and float32 hypotheses for private reference analysis."""
import argparse
from decimal import Decimal
import hashlib
import json
import math
import os
import stat
import sys
from pathlib import Path
import struct

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tdx_local_audit import decode

ROOT = Path(__file__).resolve().parents[2]


def float32_precision(value):
    if not math.isfinite(value) or value < 0:
        raise ValueError("FLOAT32_FINITE_NONNEGATIVE_REQUIRED")
    bits = struct.unpack("<I", struct.pack("<f", value))[0]
    previous = struct.unpack("<f", struct.pack("<I", max(0, bits - 1)))[0]
    following = struct.unpack("<f", struct.pack("<I", min(0x7F7FFFFF, bits + 1)))[0]
    exact = Decimal.from_float(value)
    up = abs(Decimal.from_float(following) - exact)
    down = abs(exact - Decimal.from_float(previous))
    if bits == 0 and down == 0:
        down = up
    if bits == 0x7F7FFFFF and up == 0:
        up = down
    return {"bits_hex": f"{bits:08x}", "exact_decimal": str(exact),
            "ulp_below": str(down), "ulp_above": str(up),
            "half_ulp_bound": str(max(down, up) / 2)}


def internal_volume_amount_hypotheses(rows):
    """OHLC bounds constrain relative volume/amount scale, not their paired absolute units."""
    results = []
    for volume_multiplier in (1, 100, 10000):
        for amount_multiplier in (1, 1000, 10000):
            eligible = consistent = 0
            for row in rows:
                if not row.get("volume_raw") or not row.get("amount_raw"):
                    continue
                if not math.isfinite(row["amount_raw"]):
                    continue
                low = Decimal(row["low_raw"]) / 100
                high = Decimal(row["high_raw"]) / 100
                average = (Decimal.from_float(row["amount_raw"]) * amount_multiplier /
                           (Decimal(row["volume_raw"]) * volume_multiplier))
                eligible += 1
                if low <= average <= high:
                    consistent += 1
            results.append({"formula": f"volume_raw*{volume_multiplier} shares; amount_raw*{amount_multiplier} CNY",
                "ohlc_average_within_low_high": consistent, "eligible_rows": eligible})
    return results


def analyze(rows, reference):
    if not rows or reference.get("symbol") != rows[0]["symbol"]:
        raise ValueError("REFERENCE_INSTRUMENT")
    if reference.get("price_basis") not in ("RAW", "RAW_HYPOTHESIS"):
        raise ValueError("REFERENCE_BASIS")
    if reference.get("evidence_type") != "SEARCH_INDEX_EXCERPT":
        raise ValueError("REFERENCE_EVIDENCE_TYPE")
    if not reference.get("rows"):
        raise ValueError("REFERENCE_ROWS_EMPTY")
    indexed = {row["trade_date"]: row for row in rows}
    if len(indexed) != len(rows):
        raise ValueError("LOCAL_DATE_DUPLICATE")
    reference_dates = [item.get("date") for item in reference["rows"]]
    if len(reference_dates) != len(set(reference_dates)):
        raise ValueError("REFERENCE_DATE_DUPLICATE")
    details, summaries = [], {}
    scale_hypotheses = {
        "price_divisor": [1, 10, 100, 1000],
        "volume_raw_multiplier_to_shares": [1, 100, 10000],
        "amount_raw_multiplier_to_cny": [1, 1000, 10000],
    }
    for item in reference["rows"]:
        d = int(item["date"].replace("-", ""))
        row = indexed.get(d)
        if row is None:
            details.append({"date": item["date"], "status": "NOT VERIFIED", "reason": "LOCAL_DATE_MISSING"})
            continue
        record = {"date": item["date"], "sample_status": "FAIL",
                  "reference_source_status": "NOT VERIFIED", "price_basis": reference["price_basis"],
                  "evidence_type": reference["evidence_type"], "fields": {}}
        for field in ("open", "high", "low", "close"):
            raw = Decimal(row[field + "_raw"])
            shown = Decimal(str(item[field]))
            precision = reference["display_decimals"][field]
            reference_value = shown
            options = []
            for divisor in scale_hypotheses["price_divisor"]:
                candidate = raw / divisor
                delta = candidate - reference_value
                tolerance = Decimal(1).scaleb(-precision) / 2
                options.append({"formula": f"{field}_raw / {divisor}", "candidate": str(candidate),
                    "reference_display": str(shown), "delta": str(delta),
                    "display_rounding_bound": str(tolerance),
                    "within_display_bound": abs(delta) <= tolerance})
            selected = options[2]
            record["fields"][field] = {"candidate_hypotheses": options,
                "selected_hypothesis": selected["formula"],
                "display_error": selected["delta"],
                "display_rounding_error_bound": selected["display_rounding_bound"]}
        raw_volume = Decimal(row["volume_raw"])
        ref_volume = Decimal(str(item["volume"])) * Decimal(10000)
        volume_options = []
        for multiplier in scale_hypotheses["volume_raw_multiplier_to_shares"]:
            candidate = raw_volume * multiplier
            delta = candidate - ref_volume
            tolerance = Decimal(10000).scaleb(-reference["display_decimals"]["volume"]) / 2
            volume_options.append({"formula": f"volume_raw * {multiplier} shares",
                "candidate": str(candidate), "reference_display": str(item["volume"]),
                "reference_unit": "10,000 shares", "delta_shares": str(delta),
                "display_rounding_bound_shares": str(tolerance),
                "within_display_bound": abs(delta) <= tolerance})
        record["fields"]["volume"] = {"candidate_hypotheses": volume_options}
        raw_amount = row["amount_raw"]
        fp = float32_precision(raw_amount)
        ref_amount = Decimal(str(item["turnover"])) * Decimal(10000)
        amount_options = []
        for multiplier in scale_hypotheses["amount_raw_multiplier_to_cny"]:
            candidate = Decimal.from_float(raw_amount) * multiplier
            delta = candidate - ref_amount
            display_bound = Decimal(10000).scaleb(-reference["display_decimals"]["turnover"]) / 2
            float_bound = Decimal(fp["half_ulp_bound"]) * multiplier
            amount_options.append({"formula": f"amount_float32 * {multiplier} CNY",
                "candidate_cny": str(candidate), "reference_display": str(item["turnover"]),
                "reference_unit": "10,000 CNY", "delta_cny": str(delta),
                "display_rounding_bound_cny": str(display_bound),
                "float32_half_ulp_bound_cny": str(float_bound),
                "within_display_bound": abs(delta) <= display_bound,
                "within_display_plus_float_bound": abs(delta) <= display_bound + float_bound})
        record["fields"]["turnover"] = {"float32": fp, "candidate_hypotheses": amount_options}
        current = [record["fields"][k]["selected_hypothesis"] for k in ("open", "high", "low", "close")]
        current_match = all(record["fields"][k]["candidate_hypotheses"][2]["within_display_bound"]
                            for k in ("open", "high", "low", "close"))
        # The selected initial hypotheses remain the ones defined by the repository converter.
        current_match &= volume_options[0]["within_display_bound"] and amount_options[0]["within_display_bound"]
        record["current_candidate_hypothesis_status"] = "PASS" if current_match else "FAIL"
        record["sample_status"] = record["current_candidate_hypothesis_status"]
        details.append(record)
    fields = ("open", "high", "low", "close", "volume", "turnover")
    for field in fields:
        hypotheses = details[0]["fields"][field]["candidate_hypotheses"] if details and "fields" in details[0] else []
        if field in ("open", "high", "low", "close"):
            formulas = [x["formula"] for x in hypotheses]
            checks = [sum(d.get("fields", {}).get(field, {}).get("candidate_hypotheses", [])[i]
                          .get("within_display_bound", False) for d in details if "fields" in d)
                      for i in range(len(formulas))]
        else:
            key = "within_display_bound"
            formulas = [x["formula"] for x in hypotheses]
            checks = [sum(d.get("fields", {}).get(field, {}).get("candidate_hypotheses", [])[i].get(key, False)
                          for d in details if "fields" in d) for i in range(len(formulas))]
        summaries[field] = [{"formula": f, "matches_with_display_rounding": n,
                             "sample_days": len(reference["rows"])} for f, n in zip(formulas, checks)]
    return {"schema": "tdx-reference-diagnostics-v1",
        "source_status": "NOT VERIFIED: indexed excerpt is not a full source data file",
        "unit_authority": "TDX DAY field units UNKNOWN",
        "tdx_official_formula_context": "VOL is documented as lots and AMO as CNY in formula functions; this does not specify DAY file units",
        "price_basis": "RAW_HYPOTHESIS",
        "data_license": "UNKNOWN", "historical_availability": "NOT VERIFIED",
        "scale_hypotheses": scale_hypotheses, "hypothesis_summary": summaries,
        "internal_volume_amount_consistency": internal_volume_amount_hypotheses(rows),
        "internal_consistency_limit": "joint scale is ambiguous when amount and volume factors change together",
        "samples": details, "strict_pit_allowed": False, "standard_allowed": False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source-file", type=Path, required=True)
    p.add_argument("--symbol", required=True)
    p.add_argument("--reference", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--authorized-local", action="store_true")
    a = p.parse_args()
    if not a.authorized_local:
        p.error("explicit local read consent required")
    target = a.output.absolute()
    if target.is_symlink() or target.resolve().is_relative_to(ROOT) or target.resolve().is_relative_to(a.source_file.resolve().parent):
        p.error("output must be a new private file outside repository and source directory")
    if target.parent.stat().st_uid != os.getuid() or target.parent.stat().st_mode & 0o077:
        p.error("output parent must be private")
    if a.reference.is_symlink() or not a.reference.is_file() or a.reference.stat().st_size > 1024 * 1024:
        p.error("reference file invalid")
    fd = os.open(a.source_file, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= 64 * 1024**2:
            raise ValueError("SOURCE_FILE_SIZE")
        data = stream.read(64 * 1024**2 + 1)
        after = os.fstat(stream.fileno())
        if len(data) != before.st_size or (before.st_ino, before.st_size, before.st_mtime_ns) != (
                after.st_ino, after.st_size, after.st_mtime_ns):
            raise ValueError("SOURCE_CHANGED")
    if a.symbol not in a.source_file.name:
        raise ValueError("SOURCE_SYMBOL")
    reference = json.loads(a.reference.read_text(encoding="utf-8"))
    rows, issues = decode(data, a.symbol)
    if issues:
        raise ValueError("SOURCE_STRUCTURAL_ISSUES")
    result = analyze(rows, reference) | {"source_sha256": hashlib.sha256(data).hexdigest(),
                                         "source_records": len(rows)}
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as out:
        json.dump(result, out, ensure_ascii=False, indent=2, allow_nan=False)
    print(json.dumps({"samples": len(result["samples"]),
        "sample_status": result["hypothesis_summary"], "reference_source_status": result["source_status"]}))
    if not all(s["current_candidate_hypothesis_status"] == "PASS" for s in result["samples"]):
        return 1
    return 2  # Sample matches cannot verify an indexed excerpt as an independent source.


if __name__ == "__main__":
    raise SystemExit(main())
