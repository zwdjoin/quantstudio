"""Independent, read-only acceptance checks for explicitly supplied local snapshots.

No project calculation modules are imported. The caller supplies authorized inputs.
"""
import argparse
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_FLOOR
import hashlib
import json
import os
from pathlib import Path
import re

FIELDS = ("open", "high", "low", "close", "volume", "turnover")
ROOT = Path(__file__).resolve().parents[2]
MAX_BYTES = 32 * 1024 * 1024


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def timestamp(value):
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError("timezone required")
    return t.astimezone(timezone.utc)


def day(value):
    if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
        raise ValueError("invalid date")
    return value


def number(value):
    if isinstance(value, bool) or value is None:
        raise ValueError("missing numeric value")
    result = Decimal(str(value))
    if not result.is_finite() or abs(result.adjusted()) > 30 or result.as_tuple().exponent < -50:
        raise ValueError("numeric range")
    return result


def report(kind, payload, findings, checks, extra=None):
    failed = any(x["status"] == "FAIL" for x in findings)
    blocked = any(x["status"] in ("BLOCKED", "NOT VERIFIED") for x in findings)
    return {"schema": "independent-acceptance-v1", "kind": kind,
            "classification": payload.get("classification", "UNKNOWN"),
            "input_sha256": fingerprint(payload), "status": "FAIL" if failed else "BLOCKED" if blocked else "PASS",
            "checks": checks, "findings": findings, **(extra or {})}


def finding(code, status="FAIL", **context):
    return dict(code=code, status=status, **context)


def check_data(payload):
    """Check explicit raw/standard mapping. Calendar and security status are independent inputs."""
    issues, checks = [], []
    if payload.get("classification") not in ("SYNTHETIC", "LOCAL_AUTHORIZED"):
        issues.append(finding("CLASSIFICATION_UNKNOWN", "BLOCKED"))
    mapping = payload.get("mapping", {})
    if (mapping.get("price_unit") != "CNY" or mapping.get("volume_unit") != "SHARES"
            or mapping.get("turnover_unit") != "CNY" or mapping.get("price_basis") != "RAW"):
        issues.append(finding("UNITS_OR_BASIS_UNKNOWN", "BLOCKED"))
        return report("data", payload, issues, checks)
    try:
        scales = {f: number(mapping["price_scale"] if f in FIELDS[:4] else
                            mapping["volume_scale"] if f == "volume" else mapping["turnover_scale"])
                  for f in FIELDS}
        if any(v <= 0 for v in scales.values()):
            raise ValueError("scale")
    except (KeyError, ValueError, InvalidOperation):
        issues.append(finding("SCALE_UNKNOWN", "BLOCKED"))
        return report("data", payload, issues, checks)
    raw, standard = payload.get("raw", []), payload.get("standard", [])
    if not raw or not standard:
        issues.append(finding("EMPTY_DATA", "BLOCKED"))
    def index(rows, label):
        result = {}
        for row in rows:
            try:
                key = day(row["trade_date"])
                if key in result:
                    issues.append(finding("DUPLICATE_DATE", layer=label, date=key))
                else:
                    result[key] = row
            except (KeyError, TypeError, ValueError):
                issues.append(finding("INVALID_DATE", layer=label))
        return result
    a, b = index(raw, "raw"), index(standard, "standard")
    for d in sorted(a.keys() | b.keys()):
        if d not in a or d not in b:
            issues.append(finding("ROW_MISSING", date=d, layer="raw" if d not in a else "standard"))
            continue
        if b[d].get("instrument_id") != payload.get("instrument_id") or not payload.get("instrument_id"):
            issues.append(finding("IDENTITY_MISMATCH", date=d))
        try:
            values = {f: number(a[d][f]) * scales[f] for f in FIELDS}
            observed = {f: number(b[d][f]) for f in FIELDS}
            for f in FIELDS:
                if values[f] != observed[f]:
                    issues.append(finding("FIELD_MISMATCH", date=d, field=f))
            o,h,l,c,v,t = (observed[f] for f in FIELDS)
            if not 0 < l <= min(o,c) <= max(o,c) <= h or v < 0 or t < 0 or v != v.to_integral_value():
                issues.append(finding("OHLC_ACTIVITY_RANGE", date=d))
        except (KeyError, ValueError, InvalidOperation):
            issues.append(finding("MISSING_OR_INVALID_FIELD", date=d))
    checks.append({"name":"raw_standard_comparison", "raw_count":len(raw), "standard_count":len(standard)})
    calendar = payload.get("calendar")
    listing = payload.get("listing", {})
    if not calendar or not listing.get("listed_from"):
        issues.append(finding("CALENDAR_OR_LISTING_UNKNOWN", "NOT VERIFIED"))
    else:
        try:
            start = day(listing["listed_from"])
            end = day(listing["delisted_on"]) if listing.get("delisted_on") else None
            states = {}
            for entry in calendar:
                d = day(entry["date"])
                if d in states:
                    issues.append(finding("CALENDAR_DUPLICATE", date=d))
                states[d] = entry["state"]
                if states[d] not in ("TRADING_DAY", "HALF_DAY", "CLOSED", "UNKNOWN"):
                    issues.append(finding("CALENDAR_STATE_INVALID", date=d))
            status = payload.get("status_by_date", {})
            for d in sorted(b):
                if d < start or end and d >= end:
                    issues.append(finding("OUTSIDE_LISTING", date=d))
                if d not in states or states[d] == "UNKNOWN":
                    issues.append(finding("CALENDAR_UNKNOWN", "NOT VERIFIED", date=d))
                elif states[d] not in ("TRADING_DAY", "HALF_DAY"):
                    issues.append(finding("NON_TRADING_BAR", date=d))
            if b:
                cursor, last = date.fromisoformat(min(b)), date.fromisoformat(max(b))
                if (last - cursor).days > 36600:
                    raise ValueError("calendar range too large")
                while cursor <= last:
                    d = cursor.isoformat()
                    if d not in states:
                        issues.append(finding("CALENDAR_UNKNOWN", "NOT VERIFIED", date=d))
                    cursor += timedelta(days=1)
                for d, state in sorted(states.items()):
                    if min(b) <= d <= max(b) and start <= d and (not end or d < end):
                        if state == "UNKNOWN":
                            issues.append(finding("CALENDAR_UNKNOWN", "NOT VERIFIED", date=d))
                        elif state in ("TRADING_DAY", "HALF_DAY") and d not in b:
                            if status.get(d) == "SUSPENDED":
                                continue
                            issues.append(finding("MISSING_BAR", "FAIL" if status.get(d) == "ACTIVE"
                                                  else "NOT VERIFIED", date=d))
            checks.append({"name":"calendar_listing", "calendar_count":len(states)})
        except (KeyError, TypeError, ValueError):
            issues.append(finding("CALENDAR_INVALID"))
    reference = payload.get("independent_reference")
    if reference is None:
        if payload.get("classification") == "LOCAL_AUTHORIZED":
            issues.append(finding("INDEPENDENT_REFERENCE_MISSING", "NOT VERIFIED"))
    elif isinstance(reference, list):
        ref = index(reference, "independent_reference")
        if set(ref) != set(b):
            issues.append(finding("REFERENCE_DATE_COVERAGE", "NOT VERIFIED"))
        for d in sorted(ref.keys() & b.keys()):
            if ref[d].get("instrument_id") != payload.get("instrument_id"):
                issues.append(finding("REFERENCE_IDENTITY_MISMATCH", date=d))
            for field in FIELDS:
                try:
                    if number(ref[d][field]) != number(b[d][field]):
                        issues.append(finding("REFERENCE_FIELD_MISMATCH", date=d, field=field))
                except (KeyError, ValueError, InvalidOperation):
                    issues.append(finding("REFERENCE_FIELD_INVALID", date=d, field=field))
    else:
        issues.append(finding("REFERENCE_INVALID", "NOT VERIFIED"))
    if not payload.get("evidence_reference") or payload.get("classification") == "LOCAL_AUTHORIZED":
        issues.append(finding("SOURCE_AUTHORITY_NOT_VERIFIED", "NOT VERIFIED"))
    # The reference is an input assertion; this checker does not authenticate documents.
    return report("data", payload, issues, checks, {"authority":"NOT VERIFIED BY THIS PROGRAM"})


def reference_backtest(payload):
    """Independent close/MA(C,n) next-open fixed-fee ledger, no production imports."""
    formula = payload["formula"]
    match = re.fullmatch(r"MA\(C,([1-9][0-9]{0,3})\)", formula)
    if formula == "C":
        window = 1
    elif match:
        window = int(match.group(1))
    else:
        raise ValueError("UNSUPPORTED_REFERENCE_FORMULA")
    cash, fee, quantity = number(payload["initial_cash"]), number(payload["commission_per_fill"]), payload["quantity"]
    if cash <= 0 or fee < 0 or type(quantity) is not int or quantity <= 0:
        raise ValueError("INVALID_PARAMETERS")
    model = payload.get("model", "SYNTHETIC_DAILY_NEXT_OPEN_FIXED_QUANTITY_FIXED_FEE_V1")
    historical = model == "EVIDENCED_DAILY_NEXT_OPEN_RESEARCH_V1"
    if not historical and model != "SYNTHETIC_DAILY_NEXT_OPEN_FIXED_QUANTITY_FIXED_FEE_V1":
        raise ValueError("UNSUPPORTED_MODEL")
    slip, buy_fee, sell_fee = (number(payload.get(k, "0")) for k in
                              ("slippage_bps", "buy_fee_bps", "sell_fee_bps"))
    if min(slip, buy_fee, sell_fee) < 0 or max(slip, buy_fee, sell_fee) > 1000:
        raise ValueError("INVALID_COST")
    if not historical and any((slip, buy_fee, sell_fee)):
        raise ValueError("UNSUPPORTED_COST")
    cutoff = timestamp(payload["as_of"])
    rows = payload["bars"]
    if not rows or len(rows) > 10000:
        raise ValueError("INVALID_BAR_COUNT")
    position, pending, previous = 0, None, ""
    closes, fills, orders, marks = [], [], [], []
    for row in rows:
        d = day(row["trade_date"])
        if d <= previous or row["instrument_id"] != payload["instrument_id"] or row["period"] != "1d":
            raise ValueError("BAR_SCOPE_OR_ORDER")
        previous = d
        available = timestamp(row["available_at"])
        if available > cutoff:
            raise ValueError("FUTURE_BAR")
        available_text = available.isoformat(timespec="microseconds")
        status = row["status"]
        if status not in ("TRADING", "SUSPENDED"):
            raise ValueError("BAR_STATUS")
        op = number(row["open"]) if status == "TRADING" else None
        close = number(row["close"]) if status == "TRADING" else None
        if status == "TRADING" and (op <= 0 or close <= 0):
            raise ValueError("BAR_PRICE")
        if status == "SUSPENDED" and (row.get("open") is not None or row.get("close") is not None):
            raise ValueError("SUSPENSION_PRICE")
        execution = None
        if historical and status == "TRADING":
            tick = number(row["tick_size"])
            upper = None if row.get("limit_up") is None else number(row["limit_up"])
            lower = None if row.get("limit_down") is None else number(row["limit_down"])
            if tick <= 0 or (upper is None) != (lower is None) or (upper is not None and not 0 < lower <= upper):
                raise ValueError("INVALID_EXECUTION_LIMIT")
            if type(row.get("open_buy_allowed")) is not bool or type(row.get("open_sell_allowed")) is not bool:
                raise ValueError("INVALID_EXECUTION_PERMISSION")
            execution = tick, lower, upper
        if pending:
            order, pending = pending, None
            if status != "TRADING":
                orders.append(order | {"status":"CANCELLED", "reason":"NEXT_BAR_NOT_TRADING", "fill_date":d})
            else:
                side = order["side"]
                price = op
                if historical:
                    tick, lower, upper = execution
                    direction = Decimal(1) if side == "BUY" else Decimal(-1)
                    rounding = ROUND_CEILING if side == "BUY" else ROUND_FLOOR
                    price = ((op + op * direction * slip / 10000) / tick).to_integral_value(rounding=rounding) * tick
                commission = fee + price * quantity * (buy_fee if side == "BUY" else sell_fee) / 10000 if historical else fee
                allowed = row.get("open_buy_allowed") if side == "BUY" else row.get("open_sell_allowed")
                if historical and (not allowed or price <= 0 or upper is not None and not lower <= price <= upper):
                    orders.append(order | {"status":"REJECTED","reason":"OPEN_RULE_OR_LIMIT","fill_date":d})
                elif side == "BUY" and (position != 0 or cash < price * quantity + commission):
                    orders.append(order | {"status":"REJECTED","reason":"POSITION_OR_CASH_LIMIT","fill_date":d})
                elif side == "SELL" and (position != quantity or price * position - commission < 0):
                    orders.append(order | {"status":"REJECTED","reason":"POSITION_OR_FEE_LIMIT","fill_date":d})
                else:
                    if side == "BUY":
                        cash -= price * quantity + commission
                        position = quantity
                    else:
                        cash += price * position - commission
                        position = 0
                    fill = order | {"status":"FILLED","fill_date":d,"bar_available_at":available_text,
                                    "price":format(price,"f"),"quantity":quantity,"commission":format(commission,"f"),
                                    "cash_after":format(cash,"f"),"position_after":position}
                    fills.append(fill)
                    orders.append(fill)
        equity = cash if position == 0 else None if close is None else cash + close * position
        marks.append({"trade_date":d,"cash":format(cash,"f"),"position":position,
                      "close":None if close is None else format(close,"f"),
                      "equity":None if equity is None else format(equity,"f"),
                      "mark_status":"UNKNOWN_SUSPENDED" if close is None else "VALUED"})
        closes.append(close)
        history = closes[-window:]
        if close is None or len(history) != window or any(x is None for x in history):
            continue
        mean = sum(history, Decimal(0)) / window
        side = "BUY" if position == 0 and close > mean else "SELL" if position == quantity and close < mean else None
        if side:
            pending = {"side":side,"signal_date":d,"signal_available_at":available_text,
                       "rule":"CLOSE_GT_FORMULA" if side == "BUY" else "CLOSE_LT_FORMULA","formula":formula}
    if pending:
        orders.append(pending | {"status":"PENDING","reason":"NO_NEXT_BAR"})
    known = all(m["equity"] is not None for m in marks)
    peak, drawdown = number(payload["initial_cash"]), Decimal(0)
    for mark in marks:
        if mark["equity"] is None:
            continue
        equity = number(mark["equity"])
        peak = max(peak, equity)
        drawdown = max(drawdown, (peak-equity)/peak)
    return {"fills":fills,"orders":orders,"equity_curve":marks,"cash":format(cash,"f"),
            "position":position,"equity":marks[-1]["equity"],
            "status":"COMPLETED" if known else "COMPLETED_WITH_UNKNOWN_MARKS",
            "reference_return":None if marks[-1]["equity"] is None else str(number(marks[-1]["equity"])/number(payload["initial_cash"])-1),
            "reference_max_drawdown":str(drawdown), "drawdown_complete":known,
            "total_fees":str(sum((number(f["commission"]) for f in fills), Decimal(0)))}


NUMERIC = {"price","commission","cash_after","cash","close","equity"}


def compare_backtest(payload):
    issues, checks = [], []
    if payload.get("classification") not in ("SYNTHETIC", "LOCAL_AUTHORIZED"):
        issues.append(finding("CLASSIFICATION_UNKNOWN", "BLOCKED"))
    if payload.get("classification") == "LOCAL_AUTHORIZED":
        issues.append(finding("INPUT_AUTHORITY_NOT_VERIFIED", "NOT VERIFIED"))
    try:
        expected = reference_backtest(payload)
    except (KeyError, TypeError, ValueError, InvalidOperation) as exc:
        issues.append(finding("REFERENCE_INPUT_INVALID", "BLOCKED", reason=str(exc)))
        return report("backtest", payload, issues, checks)
    actual = payload.get("result")
    if not isinstance(actual, dict):
        return report("backtest", payload, [finding("RESULT_MISSING", "NOT VERIFIED")], checks)
    def same(key, left, right):
        if left is None or right is None:
            return left is right
        if key in NUMERIC:
            try:
                return number(left) == number(right)
            except (ValueError, InvalidOperation):
                return False
        if key in ("signal_available_at","bar_available_at","as_of"):
            try:
                return timestamp(left) == timestamp(right)
            except (ValueError, TypeError):
                return False
        return left == right
    expected_metadata = {
        "version":payload.get("version"), "instrument_id":payload.get("instrument_id"),
        "formula":payload.get("formula"), "as_of":payload.get("as_of"),
        "initial_cash":payload.get("initial_cash"), "quantity":payload.get("quantity"),
        "commission_per_fill":payload.get("commission_per_fill"),
        "model":payload.get("model", "SYNTHETIC_DAILY_NEXT_OPEN_FIXED_QUANTITY_FIXED_FEE_V1"),
    }
    for key, value in expected_metadata.items():
        numeric_key = "cash" if key == "initial_cash" else "commission" if key == "commission_per_fill" else key
        if value is None or key not in actual or not same(numeric_key, value, actual[key]):
            issues.append(finding("METADATA_MISMATCH", field=key))
    for name in ("fills", "orders", "equity_curve"):
        left, right = expected[name], actual.get(name)
        if not isinstance(right, list) or len(left) != len(right):
            issues.append(finding("LENGTH_MISMATCH", section=name))
            continue
        for i, (e, a) in enumerate(zip(left, right)):
            if not isinstance(a, dict):
                issues.append(finding("ROW_INVALID", section=name, index=i))
                continue
            for key, value in e.items():
                if key not in a or not same(key, value, a[key]):
                    issues.append(finding("LEDGER_MISMATCH", section=name, index=i, field=key))
        checks.append({"name":name,"rows":len(left)})
    for key in ("cash","position","equity","status"):
        if key not in actual or not same(key, expected[key], actual[key]):
            issues.append(finding("FINAL_MISMATCH", field=key))
    if expected_metadata["model"] == "EVIDENCED_DAILY_NEXT_OPEN_RESEARCH_V1" or "metrics" in actual:
        metrics = actual.get("metrics")
        if not isinstance(metrics, dict):
            issues.append(finding("METRICS_MISSING", "NOT VERIFIED"))
        else:
            for key, ref in (("return_fraction","reference_return"),
                             ("max_drawdown_fraction","reference_max_drawdown"),
                             ("total_fees","total_fees")):
                try:
                    valid = (metrics.get(key) is None if expected[ref] is None else
                             key in metrics and number(metrics[key]) == number(expected[ref]))
                except (ValueError, InvalidOperation):
                    valid = False
                if not valid:
                    issues.append(finding("METRIC_MISMATCH", field=key))
            if metrics.get("drawdown_complete") is not expected["drawdown_complete"]:
                issues.append(finding("METRIC_MISMATCH", field="drawdown_complete"))
    if not payload.get("evidence_reference"):
        issues.append(finding("INPUT_PROVENANCE_NOT_VERIFIED", "NOT VERIFIED"))
    return report("backtest", payload, issues, checks, {"reference_metrics":{
        k:expected[k] for k in ("reference_return","reference_max_drawdown","drawdown_complete","total_fees")},
        "limitations":["Reference covers raw single-asset next-open models with C or MA(C,n)",
                       "Corporate actions and intraday matching are not modeled",
                       "Evidence references are not independently authenticated"]})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=("data","backtest"))
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--authorized-local", action="store_true",
                        help="Confirm authorization to read the explicitly supplied local input")
    args = parser.parse_args()
    if not args.authorized_local:
        parser.error("--authorized-local is required")
    target = args.output.absolute()
    if target.is_symlink() or target.resolve().is_relative_to(ROOT):
        parser.error("output must be a new file outside the repository")
    parent = target.parent.stat()
    if parent.st_uid != os.getuid() or parent.st_mode & 0o077:
        parser.error("output directory must be private and owned by the current user")
    with args.input.open("rb") as f:
        data = f.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        parser.error("input exceeds size limit")
    payload = json.loads(data)
    result = (check_data if args.kind == "data" else compare_backtest)(payload)
    result["file_sha256"] = hashlib.sha256(data).hexdigest()
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as out:
        json.dump(result, out, ensure_ascii=False, indent=2, allow_nan=False)
    print(result["status"])
    return 0 if result["status"] == "PASS" else 1 if result["status"] == "FAIL" else 2


if __name__ == "__main__":
    raise SystemExit(main())
