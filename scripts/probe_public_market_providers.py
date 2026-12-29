"""Bounded, non-persistent public connectivity probe for A-share daily bars.

This script deliberately does not load the trusted provider configuration, change
authorization state, or write provider responses. It reports metadata and aggregate
quality differences only. Network access is opt-in via --run-public-probes.
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import json
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

TICKERS = ("600000.SH", "000001.SZ")
INSTRUMENTS = {"600000.SH": ("XSHG:600000", "sh600000"),
               "000001.SZ": ("XSHE:000001", "sz000001")}
MIN_INTERVAL_SECONDS = 7.0
MAX_RESPONSE_BYTES = 8 * 1024 * 1024


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def dec(value):
    if value is None or value == "":
        return None
    try:
        result = Decimal(str(value).replace(",", ""))
    except (InvalidOperation, ValueError):
        return None
    return result if result.is_finite() else None


def normalize(rows, *, volume_scale=None, amount_scale=None, volume_unit=None, amount_unit=None):
    output = []
    for row in rows:
        day = str(row.get("date", row.get("day", "")))[:10]
        try:
            parsed_day = date.fromisoformat(day)
        except ValueError:
            continue
        values = {key: dec(row.get(key)) for key in
                  ("open", "high", "low", "close", "volume", "amount")}
        if any(values[k] is None for k in ("open", "high", "low", "close", "volume")):
            continue
        source_volume, source_amount = values["volume"], values["amount"]
        canonical_volume = source_volume * volume_scale if volume_scale is not None and volume_unit else None
        canonical_amount = source_amount * amount_scale if source_amount is not None and amount_scale is not None and amount_unit else None
        output.append({"date": parsed_day, "open": values["open"], "high": values["high"],
            "low": values["low"], "close": values["close"], "volume": canonical_volume,
            "amount": canonical_amount, "source_volume": source_volume,
            "source_amount": source_amount, "volume_unit": volume_unit, "amount_unit": amount_unit})
    output.sort(key=lambda r: r["date"])
    return output[-10:]


def http_json(url, *, headers=None):
    request = Request(url, headers={"User-Agent": "QuantStudio-public-connectivity-probe/1.0",
                                    **(headers or {})})
    with urlopen(request, timeout=20) as response:
        if response.status != 200:
            raise RuntimeError(f"HTTP_STATUS_{response.status}")
        body = response.read(MAX_RESPONSE_BYTES + 1)
        if len(body) > MAX_RESPONSE_BYTES:
            raise RuntimeError("RESPONSE_SIZE_LIMIT")
        return body


def request_record(provider, ticker, operation, started):
    return {"provider": provider, "ticker": ticker, "operation": operation,
            "started_at_utc": started, "status": "PENDING", "error": None}


def set_error(record, exc):
    if isinstance(exc, HTTPError):
        record["status"] = f"HTTP_{exc.code}"
        record["error"] = f"HTTP_STATUS_{exc.code}"
    elif isinstance(exc, URLError):
        record["status"] = "TRANSPORT_ERROR"
        record["error"] = type(exc.reason).__name__
    else:
        record["status"] = "ERROR"
        message = str(exc).upper()
        if "BAOSTOCK_LOGIN_FAILED" in message:
            record["status"], record["error"] = "SDK_LOGIN_FAILED", "BAOSTOCK_LOGIN_FAILED"
        elif "BAOSTOCK_QUERY_FAILED" in message:
            record["status"], record["error"] = "SDK_QUERY_FAILED", "BAOSTOCK_QUERY_FAILED"
        elif "403" in message:
            record["status"], record["error"] = "HTTP_403", "HTTP_STATUS_403"
        elif "429" in message:
            record["status"], record["error"] = "HTTP_429", "HTTP_STATUS_429"
        elif any(word in message for word in ("LOGIN", "AUTH", "COOKIE")):
            record["status"], record["error"] = "ACCESS_RESTRICTED", type(exc).__name__
        else:
            record["error"] = str(exc)[:100] if str(exc).startswith(("HTTP_STATUS_", "BAOSTOCK_", "RESPONSE_")) else type(exc).__name__


def probe_sina(ticker, start, end):
    symbol = INSTRUMENTS[ticker][1]
    url = "https://quotes.sina.cn/cn/api/json_v2.php/CN_MarketData.getKLineData?" + urlencode(
        {"symbol": symbol, "scale": "240", "ma": "no", "datalen": "10"})
    raw = http_json(url, headers={"Referer": "https://finance.sina.com.cn/"})
    text = raw.decode("utf-8-sig").strip()
    if "=(" in text and ");" in text:
        text = text.split("=(", 1)[1].split(");", 1)[0]
    elif text.startswith("var ") and "=" in text:
        text = text.split("=", 1)[1].rstrip(" ;")
    payload = json.loads(text)
    if isinstance(payload, dict):
        raise ValueError("SINA_RESPONSE_SHAPE")
    return normalize(payload)


def probe_eastmoney(ticker, start, end):
    code = ticker.split(".")[0]
    market = "1" if ticker.endswith(".SH") else "0"
    url = "https://push2his.eastmoney.com/api/qt/stock/kline/get?" + urlencode({
        "secid": market + "." + code, "fields1": "f1,f2,f3,f4,f5,f6",
        "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
        "klt": "101", "fqt": "0", "beg": start.strftime("%Y%m%d"),
        "end": end.strftime("%Y%m%d"), "lmt": "10"})
    payload = json.loads(http_json(url, headers={"Referer": "https://quote.eastmoney.com/"}))
    if not isinstance(payload, dict) or not payload.get("data"):
        raise ValueError("EASTMONEY_RESPONSE_SHAPE")
    result = []
    for line in payload["data"].get("klines", []):
        fields = line.split(",")
        if len(fields) < 7:
            raise ValueError("EASTMONEY_ROW_SHAPE")
        result.append({"date": fields[0], "open": fields[1], "close": fields[2],
                       "high": fields[3], "low": fields[4], "volume": fields[5],
                       "amount": fields[6]})
    return normalize(result)  # units remain unknown until source documentation is admitted


def probe_akshare(ticker, start, end):
    import akshare
    symbol = INSTRUMENTS[ticker][1]
    frame = akshare.stock_zh_a_hist_sina(symbol=symbol, period="daily",
        start_date=start.strftime("%Y%m%d"), end_date=end.strftime("%Y%m%d"), adjust="")
    if frame is None or not hasattr(frame, "to_dict"):
        raise ValueError("AKSHARE_RESPONSE_SHAPE")
    rows = frame.to_dict("records")
    return normalize(rows), len(rows)


def probe_baostock(ticker, start, end):
    import baostock
    symbol = ("sh." if ticker.endswith(".SH") else "sz.") + ticker.split(".")[0]
    login = baostock.login()
    if getattr(login, "error_code", None) != "0":
        raise RuntimeError("BAOSTOCK_LOGIN_FAILED")
    try:
        result = baostock.query_history_k_data_plus(symbol,
            "date,open,high,low,close,volume,amount",
            start_date=start.isoformat(), end_date=end.isoformat(),
            frequency="d", adjustflag="3")
        if getattr(result, "error_code", None) != "0":
            raise RuntimeError("BAOSTOCK_QUERY_FAILED")
        rows = []
        while result.next():
            fields = result.get_row_data()
            if len(fields) != 7:
                raise ValueError("BAOSTOCK_ROW_SHAPE")
            rows.append(dict(zip(("date", "open", "high", "low", "close", "volume", "amount"), fields)))
        return normalize(rows), len(rows)
    finally:
        baostock.logout()


def quality(rows):
    dates = [row["date"] for row in rows]
    invalid_ohlc = sum(row["high"] < max(row["open"], row["close"], row["low"])
                       or row["low"] > min(row["open"], row["close"], row["high"])
                       for row in rows)
    return {"rows": len(rows), "duplicate_dates": len(dates) - len(set(dates)),
            "ohlc_invalid_rows": invalid_ohlc,
            "negative_volume_rows": sum(row["volume"] < 0 for row in rows),
            "negative_amount_rows": sum(row["amount"] is not None and row["amount"] < 0 for row in rows),
            "date_span": [dates[0].isoformat(), dates[-1].isoformat()] if dates else None,
            "volume_present_rows": sum(row["source_volume"] is not None for row in rows),
            "amount_present_rows": sum(row["source_amount"] is not None for row in rows),
            "volume_unit_verified_rows": sum(row["volume"] is not None for row in rows),
            "amount_unit_verified_rows": sum(row["amount"] is not None for row in rows)}


def pairwise(sources):
    result = []
    names = sorted(sources)
    for i, left_name in enumerate(names):
        for right_name in names[i + 1:]:
            left, right = sources[left_name], sources[right_name]
            dates = sorted(set(r["date"] for r in left) & set(r["date"] for r in right))
            if not dates:
                continue
            lm, rm = ({r["date"]: r for r in rows} for rows in (left, right))
            stats = {"close_abs_pct_max": None, "volume_abs_pct_max": None,
                     "amount_abs_pct_max": None}
            for field in ("close", "volume", "amount"):
                diffs = []
                for day in dates:
                    a, b = lm[day][field], rm[day][field]
                    if field in ("volume", "amount"):
                        unit_key = field + "_unit"
                        if not lm[day].get(unit_key) or lm[day].get(unit_key) != rm[day].get(unit_key):
                            continue
                    if a is not None and b is not None and max(abs(a), abs(b)) != 0:
                        diffs.append(abs(a - b) / max(abs(a), abs(b)) * 100)
                stats[field + "_abs_pct_max"] = str(max(diffs).quantize(Decimal("0.0001"))) if diffs else None
            result.append({"left": left_name, "right": right_name,
                           "overlap_dates": len(dates), **stats})
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-public-probes", action="store_true",
                        help="perform a maximum of 8 public daily-history requests")
    args = parser.parse_args()
    if not args.run_public_probes:
        print(json.dumps({"network_enabled": False, "hint": "pass --run-public-probes"}))
        return 0
    now = date.today()
    start, end = now - timedelta(days=24), now
    probes = {"AKShare": probe_akshare, "BaoStock": probe_baostock,
              "Sina": probe_sina, "Eastmoney": probe_eastmoney}
    records, data, last_call = [], {}, 0.0
    for provider, probe in probes.items():
        data[provider] = {}
        failed = False
        for ticker in TICKERS:
            if last_call:
                time.sleep(max(0, MIN_INTERVAL_SECONDS - (time.monotonic() - last_call)))
            record = request_record(provider, ticker, "PUBLIC_DAILY_HISTORY", stamp())
            records.append(record)
            try:
                last_call = time.monotonic()
                result = probe(ticker, start, end)
                if isinstance(result, tuple):
                    rows, raw_count = result
                    record["raw_row_count"] = raw_count
                else:
                    rows = result
                if not rows:
                    raise ValueError("NO_DAILY_ROWS")
                data[provider][ticker] = rows
                record["status"] = {"AKShare": "AKSHARE_CALL_OK_HTTP_STATUS_OPAQUE",
                                     "BaoStock": "BAOSTOCK_LOGIN_QUERY_OK",
                                     "Sina": "HTTP_200", "Eastmoney": "HTTP_200"}[provider]
                record["quality"] = quality(rows)
                record["adjustment"] = {"AKShare": "unadjusted adjust=''", "BaoStock": "unadjusted adjustflag=3",
                                         "Sina": "unadjusted endpoint", "Eastmoney": "unadjusted fqt=0"}[provider]
                record["units"] = {"AKShare": {"volume": "UNKNOWN", "amount": "UNKNOWN"},
                                   "BaoStock": {"volume": "UNKNOWN", "amount": "UNKNOWN"},
                                   "Sina": {"volume": "UNKNOWN", "amount": "UNAVAILABLE"},
                                   "Eastmoney": {"volume": "UNKNOWN", "amount": "UNKNOWN"}}[provider]
                record["completed_at_utc"] = stamp()
            except Exception as exc:  # Report category/status only; never persist response bodies.
                set_error(record, exc)
                record["completed_at_utc"] = stamp()
                failed = True
                break  # No second request to a provider that failed or signaled a restriction.
        if failed:
            data[provider] = {}
    pairwise_results = []
    for ticker in TICKERS:
        by_source = {provider: values[ticker] for provider, values in data.items() if ticker in values}
        pairwise_results.extend({"ticker": ticker, **item} for item in pairwise(by_source))
    result = {"checked_at_utc": stamp(), "data_window_requested": [start.isoformat(), end.isoformat()],
              "latest_rows_kept_in_memory": 10, "raw_response_persisted": False,
              "authorization_state_changed": False, "requests": records,
              "pairwise_differences": pairwise_results,
              "known_upstream_relationships": {"AKShare": "uses Sina stock_zh_a_hist_sina; not independent from Sina"},
              "formal_use_authorized": False}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
