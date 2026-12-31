"""Opt-in, fail-closed adapters for public A-share daily-bar candidates.

These adapters are deliberately preview-only: upstream APIs do not expose a
stable snapshot/completeness contract here, so they do not implement
source_fingerprint/verify_complete and cannot be used for durable raw ingestion.
No provider terms or data-use rights are inferred from API reachability.
"""
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation
from multiprocessing import get_context
from multiprocessing.connection import Connection
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler
import hashlib
import importlib
import json
import re
import threading
import time

from .registry import ProviderAccessDenied, ProviderRateLimited, ProviderTransportError

MAX_RESPONSE = 8 * 1024 * 1024
IDENTITY = re.compile(r"(?:XSHG|XSHE|XBSE):[0-9]{6}\Z")


class AdapterUnavailable(ProviderTransportError):
    def __init__(self, code, *, provider_error_code=None, http_status_code=None):
        super().__init__(code)
        self.provider_error_code = (provider_error_code
            if isinstance(provider_error_code, str) and provider_error_code.isdigit() else None)
        self.http_status_code = http_status_code if type(http_status_code) is int else None


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise PermissionError("PROVIDER_REDIRECT_DENIED")


def _http_get(url, headers=None):
    request = Request(url, headers={"User-Agent": "QuantStudio/1.0", **(headers or {})})
    try:
        with build_opener(_NoRedirect).open(request, timeout=20) as response:
            payload = response.read(MAX_RESPONSE + 1)
    except HTTPError as exc:
        if exc.code in (401, 403):
            error = ProviderAccessDenied("PROVIDER_AUTHORIZATION")
            error.http_status_code = exc.code
            raise error from None
        if exc.code == 429:
            error = ProviderRateLimited("PROVIDER_RATE_LIMITED")
            error.http_status_code = exc.code
            raise error from None
        raise AdapterUnavailable("PROVIDER_HTTP_ERROR", http_status_code=exc.code) from None
    except (URLError, TimeoutError, OSError):
        raise AdapterUnavailable("PROVIDER_UNAVAILABLE") from None
    if len(payload) > MAX_RESPONSE:
        raise ValueError("PROVIDER_RESPONSE_LIMIT")
    return payload


def _decimal(value, *, optional=False):
    if value in (None, "", "-", "None"):
        if optional:
            return None
        raise ValueError("PROVIDER_NUMBER_MISSING")
    try:
        number = Decimal(str(value).replace(",", ""))
    except (InvalidOperation, ValueError):
        raise ValueError("PROVIDER_NUMBER_INVALID") from None
    if number.is_nan() and optional:
        return None
    if not number.is_finite() or number < 0 or len(str(number)) > 64:
        raise ValueError("PROVIDER_NUMBER_INVALID")
    return str(number)


def _date(value):
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    raw = str(value).strip()
    if re.fullmatch(r"[0-9]{8}", raw):
        return date.fromisoformat(raw[:4] + "-" + raw[4:6] + "-" + raw[6:]).isoformat()
    return date.fromisoformat(raw[:10]).isoformat()


def _identity(code):
    if not isinstance(code, str) or not IDENTITY.fullmatch(code):
        raise ValueError("PROVIDER_INSTRUMENT_MAP")
    market, symbol = code.split(":")
    prefix = {"XSHG": "sh", "XSHE": "sz", "XBSE": "bj"}[market]
    return symbol, prefix + symbol, market


def _bar(source, license_id, instrument, day, open_, high, low, close, volume,
         turnover=None, *, volume_unit, turnover_unit="UNKNOWN", price_basis="UNADJUSTED", response_hash=None,
         upstream_source=None, source_independence="UNVERIFIED"):
    values = {name: _decimal(value) for name, value in (
        ("open", open_), ("high", high), ("low", low), ("close", close))}
    if Decimal(values["high"]) < max(Decimal(values["open"]), Decimal(values["close"]), Decimal(values["low"])):
        raise ValueError("PROVIDER_OHLC_INVALID")
    if Decimal(values["low"]) > min(Decimal(values["open"]), Decimal(values["close"]), Decimal(values["high"])):
        raise ValueError("PROVIDER_OHLC_INVALID")
    turnover_value = _decimal(turnover, optional=True)
    row = {
        "source": source, "license": license_id, "instrument_id": instrument,
        "trade_date": _date(day), **values, "volume": _decimal(volume),
        "turnover": turnover_value,
        "source_volume_unit": volume_unit, "source_turnover_unit": turnover_unit if turnover_value is not None else "UNAVAILABLE",
        "source_price_unit": "CNY", "price_basis": price_basis, "source_independence": source_independence,
        "upstream_source": upstream_source,
        "response_sha256": response_hash,
        "response_hash_kind": "RAW_HTTP_RESPONSE" if response_hash else "NORMALIZED_ADAPTER_ROW",
    }
    if not response_hash:
        stable = {key: value for key, value in row.items() if key != "response_sha256"}
        row["response_sha256"] = hashlib.sha256(
            json.dumps(stable, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        ).hexdigest()
    return row


class _RemoteBase:
    stable_cursor = False
    source_name = "REMOTE"

    def __init__(self, authorization, instruments, *, requests_per_minute=30, transport=None):
        if type(requests_per_minute) is not int or not 1 <= requests_per_minute <= 120:
            raise ValueError("PROVIDER_RATE_LIMIT")
        if not isinstance(instruments, dict) or not instruments or len(instruments) > 10000:
            raise ValueError("PROVIDER_INSTRUMENT_MAP")
        for key, value in instruments.items():
            _identity(key)
            if not isinstance(value, str) or not re.fullmatch(r"[0-9]{6}", value):
                raise ValueError("PROVIDER_INSTRUMENT_MAP")
        self.authorization = authorization
        self.instruments = dict(instruments)
        self.interval = 60 / requests_per_minute
        self._transport = transport or _http_get
        self._lock = threading.Lock()
        self._next = 0.0

    def _wait(self):
        with self._lock:
            delay = self._next - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            self._next = time.monotonic() + self.interval

    def _request(self, request):
        self.authorization.require("daily")
        if request.dataset != "daily" or request.frequency != "1d" or len(request.instruments) != 1:
            raise ValueError("PROVIDER_SCOPE")
        if request.cursor is not None:
            raise ValueError("PROVIDER_CURSOR_UNSUPPORTED")
        instrument = request.instruments[0]
        if instrument not in self.instruments:
            raise ValueError("PROVIDER_INSTRUMENT_UNKNOWN")
        start, end = date.fromisoformat(request.start), date.fromisoformat(request.end)
        return instrument, self.instruments[instrument], start, end

    def _finish(self, rows, request):
        rows = [row for row in rows if request.start <= row["trade_date"] <= request.end]
        rows.sort(key=lambda row: row["trade_date"])
        if len(rows) > request.batch_size:
            raise ValueError("PROVIDER_PAGE_SIZE")
        if len({row["trade_date"] for row in rows}) != len(rows):
            raise ValueError("PROVIDER_DUPLICATE_DATE")
        return rows, None

    def fetch_page(self, request):
        raise NotImplementedError


class EastmoneyDailyProvider(_RemoteBase):
    """Eastmoney historical daily K-line endpoint; raw (unadjusted) prices only."""
    source_name = "EASTMONEY"

    def check(self):
        self.authorization.require("daily")

    def fetch_page(self, request):
        instrument, code, start, end = self._request(request)
        if instrument.startswith("XBSE:"):
            raise ValueError("EASTMONEY_MARKET_UNSUPPORTED")
        market = "1" if instrument.startswith("XSHG:") else "0"
        params = urlencode({
            "secid": market + "." + code, "fields1": "f1,f2,f3,f4,f5,f6",
            "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
            "klt": "101", "fqt": "0", "beg": start.strftime("%Y%m%d"),
            "end": end.strftime("%Y%m%d"), "lmt": str(request.batch_size),
        })
        self._wait()
        raw = self._transport("https://push2his.eastmoney.com/api/qt/stock/kline/get?" + params,
                              {"Referer": "https://quote.eastmoney.com/"})
        digest = hashlib.sha256(raw).hexdigest()
        try:
            payload = json.loads(raw)
            lines = payload["data"]["klines"]
            rows = []
            if len(lines) >= request.batch_size:
                raise ValueError("PROVIDER_PAGE_MAY_BE_TRUNCATED")
            for line in lines:
                fields = line.split(",")
                if len(fields) < 7:
                    raise ValueError("PROVIDER_ROW")
                rows.append(_bar(self.authorization.provider_id, self.authorization.license_id,
                    instrument, fields[0], fields[1], fields[3], fields[4], fields[2],
                    fields[5], fields[6], volume_unit="UNKNOWN", turnover_unit="UNKNOWN",
                    response_hash=digest, upstream_source="eastmoney-public-api",
                    source_independence="UNVERIFIED"))
        except (KeyError, TypeError, json.JSONDecodeError):
            raise ValueError("EASTMONEY_RESPONSE_INVALID") from None
        return self._finish(rows, request)


class SinaDailyProvider(_RemoteBase):
    """Sina unadjusted daily K-lines; turnover amount is not provided by this endpoint."""
    source_name = "SINA"

    def check(self):
        self.authorization.require("daily")

    def fetch_page(self, request):
        instrument, code, start, end = self._request(request)
        market = {"XSHG":"sh", "XSHE":"sz", "XBSE":"bj"}[instrument.split(":")[0]]
        symbol = market + code
        params = urlencode({"symbol": symbol, "scale": "240", "ma": "no",
                            "datalen": "1970"})
        url = "https://quotes.sina.cn/cn/api/json_v2.php/CN_MarketData.getKLineData?" + params
        self._wait()
        raw = self._transport(url, {"Referer": "https://finance.sina.com.cn/"})
        digest = hashlib.sha256(raw).hexdigest()
        try:
            text = raw.decode("utf-8-sig").strip()
            if "=(" in text and ");" in text:
                text = text.split("=(", 1)[1].split(");", 1)[0]
            elif text.startswith("var ") and "=" in text:
                text = text.split("=", 1)[1].rstrip(" ;")
            payload = json.loads(text)
            if not isinstance(payload, list):
                raise ValueError("SINA_RESPONSE_INVALID")
            if len(payload) >= 1970:
                raise ValueError("PROVIDER_PAGE_MAY_BE_TRUNCATED")
            rows = [_bar(self.authorization.provider_id, self.authorization.license_id,
                instrument, row["day"], row["open"], row["high"], row["low"], row["close"],
                row["volume"], None, volume_unit="UNKNOWN", response_hash=digest,
                upstream_source="sina", source_independence="BASELINE") for row in payload]
        except (KeyError, TypeError, json.JSONDecodeError):
            raise ValueError("SINA_RESPONSE_INVALID") from None
        return self._finish(rows, request)


class XueqiuDailyProvider(_RemoteBase):
    """Xueqiu K-line adapter. Requires a user-provided private xq_a_token cookie."""
    source_name = "XUEQIU"

    def __init__(self, authorization, instruments, credential_ref, *, credentials=None,
                 requests_per_minute=20, transport=None):
        from .provider_management import CredentialReferences
        super().__init__(authorization, instruments, requests_per_minute=requests_per_minute,
                         transport=transport)
        self.credential_ref = credential_ref
        self.credentials = credentials or CredentialReferences()

    def check(self):
        self.authorization.require("daily")
        self.credentials.resolve(self.credential_ref)

    def fetch_page(self, request):
        instrument, code, start, end = self._request(request)
        if instrument.startswith("XBSE:"):
            raise ValueError("XUEQIU_MARKET_UNSUPPORTED")
        market = "SH" if instrument.startswith("XSHG:") else "SZ"
        symbol = market + code
        market_tz = timezone(timedelta(hours=8))
        begin = int(datetime.combine(end, datetime.max.time(), tzinfo=market_tz).timestamp() * 1000)
        lookback = max(request.batch_size, (end - start).days + 20)
        if lookback > 10000:
            raise ValueError("XUEQIU_RANGE_LIMIT")
        params = urlencode({"symbol": symbol, "begin": begin,
                            "period": "day", "type": "normal", "count": str(-lookback),
                            "indicator": "kline"})
        self._wait()
        token = self.credentials.resolve(self.credential_ref)
        if "\r" in token or "\n" in token:
            raise PermissionError("XUEQIU_COOKIE_INVALID")
        cookie = token if token.startswith("xq_a_token=") else "xq_a_token=" + token
        if "xq_a_token=" not in cookie:
            raise PermissionError("XUEQIU_COOKIE_INVALID")
        raw = self._transport("https://stock.xueqiu.com/v5/stock/chart/kline.json?" + params,
                              {"Cookie": cookie, "Referer": "https://xueqiu.com/"})
        digest = hashlib.sha256(raw).hexdigest()
        try:
            data = json.loads(raw)["data"]
            columns, items = data["column"], data["item"]
            if len(items) >= lookback:
                raise ValueError("PROVIDER_PAGE_MAY_BE_TRUNCATED")
            index = {name: columns.index(name) for name in
                     ("timestamp", "open", "high", "low", "close", "volume")}
            amount_index = columns.index("amount") if "amount" in columns else None
            rows = []
            for item in items:
                stamp = datetime.fromtimestamp(item[index["timestamp"]] / 1000, timezone(timedelta(hours=8))).date()
                amount = item[amount_index] if amount_index is not None else None
                rows.append(_bar(self.authorization.provider_id, self.authorization.license_id,
                    instrument, stamp, item[index["open"]], item[index["high"]], item[index["low"]],
                    item[index["close"]], item[index["volume"]], amount,
                    volume_unit="UNKNOWN", turnover_unit="UNKNOWN", response_hash=digest))
        except (KeyError, ValueError, TypeError, IndexError, json.JSONDecodeError):
            raise ValueError("XUEQIU_RESPONSE_INVALID") from None
        return self._finish(rows, request)


class AKShareDailyProvider(_RemoteBase):
    """AKShare stock_zh_a_hist_sina wrapper; AKShare and Sina remain one upstream."""
    source_name = "AKSHARE"

    def __init__(self, authorization, instruments, *, client=None, requests_per_minute=10):
        super().__init__(authorization, instruments, requests_per_minute=requests_per_minute)
        self.client = client

    def check(self):
        self.authorization.require("daily")
        if self.client is None:
            importlib.import_module("akshare")

    def fetch_page(self, request):
        instrument, code, start, end = self._request(request)
        self._wait()
        client = self.client or importlib.import_module("akshare")
        market = {"XSHG":"sh", "XSHE":"sz", "XBSE":"bj"}[instrument.split(":")[0]]
        symbol = market + code
        frame = client.stock_zh_a_hist_sina(symbol=symbol, period="daily",
            start_date=start.strftime("%Y%m%d"), end_date=end.strftime("%Y%m%d"), adjust="")
        if frame is None or not hasattr(frame, "to_dict"):
            raise ValueError("AKSHARE_RESPONSE_INVALID")
        rows = []
        for row in frame.to_dict("records"):
            rows.append(_bar(self.authorization.provider_id, self.authorization.license_id,
                instrument, row.get("date"), row.get("open"), row.get("high"), row.get("low"),
                row.get("close"), row.get("volume"), row.get("amount"),
                volume_unit="UNKNOWN", turnover_unit="UNKNOWN", response_hash=None, upstream_source="sina",
                source_independence="NOT_INDEPENDENT_AKSHARE_WRAPPER"))
        return self._finish(rows, request)


class BaoStockDailyProvider(_RemoteBase):
    """BaoStock SDK adapter. Uses documented anonymous login/logout lifecycle."""
    source_name = "BAOSTOCK"
    # BaoStock keeps its socket and session in module-global state. Serialize
    # sessions across adapter instances, not only within one instance.
    _sdk_session_lock = threading.RLock()

    def __init__(self, authorization, instruments, *, client=None, requests_per_minute=10):
        super().__init__(authorization, instruments, requests_per_minute=requests_per_minute)
        self.client = client
        self._session_lock = threading.Lock()

    def check(self):
        self.authorization.require("daily")
        if self.client is None:
            importlib.import_module("baostock")

    @staticmethod
    def _session(client, symbol, start, end):
        login_attempted = False
        primary_error = None
        try:
            login_attempted = True
            login = client.login()
            login_code = getattr(login, "error_code", None)
            if login_code != "0":
                raise AdapterUnavailable("BAOSTOCK_LOGIN_FAILED", provider_error_code=login_code)
            result = client.query_history_k_data_plus(
                symbol, "date,open,high,low,close,volume,amount",
                start_date=start.isoformat(), end_date=end.isoformat(),
                frequency="d", adjustflag="3")
            query_code = getattr(result, "error_code", None)
            if query_code != "0":
                raise AdapterUnavailable("BAOSTOCK_QUERY_FAILED", provider_error_code=query_code)
            rows = []
            while result.next():
                fields = result.get_row_data()
                if len(fields) != 7:
                    raise ValueError("BAOSTOCK_ROW_INVALID")
                rows.append(fields)
            return rows
        except BaseException as exc:
            primary_error = exc
            raise
        finally:
            # BaoStock's SDK stores connection state globally. Call only its
            # public logout API; an isolated worker exit closes any socket the
            # SDK itself failed to release after a broken login connection.
            if login_attempted:
                try:
                    logout = client.logout()
                    logout_code = getattr(logout, "error_code", None)
                    if logout_code != "0" and primary_error is None:
                        raise AdapterUnavailable("BAOSTOCK_LOGOUT_FAILED",
                            provider_error_code=logout_code)
                except Exception:
                    if primary_error is None:
                        raise AdapterUnavailable("BAOSTOCK_LOGOUT_FAILED") from None

    @staticmethod
    def _worker(connection: Connection, symbol, start, end, timeout_seconds):
        # The SDK does not set a connect/read timeout or honor HTTP proxy
        # variables. Keep the standard-library timeout scoped to this child.
        import socket
        import io
        from contextlib import redirect_stdout, redirect_stderr
        socket.setdefaulttimeout(timeout_seconds)
        try:
            import baostock
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                rows = BaoStockDailyProvider._session(baostock, symbol, start, end)
            connection.send(("OK", rows, None))
        except AdapterUnavailable as exc:
            connection.send((str(exc), None, exc.provider_error_code))
        except Exception:
            connection.send(("BAOSTOCK_WORKER_FAILURE", None, None))
        finally:
            connection.close()

    @classmethod
    def _isolated_session(cls, symbol, start, end, timeout_seconds=15):
        context = get_context("spawn")
        parent, child = context.Pipe(duplex=False)
        process = context.Process(target=cls._worker,
            args=(child, symbol, start, end, timeout_seconds), daemon=True)
        process.start()
        child.close()
        try:
            deadline = time.monotonic() + timeout_seconds + 5
            while not parent.poll(0.1):
                if not process.is_alive():
                    raise AdapterUnavailable("BAOSTOCK_WORKER_EXITED")
                if time.monotonic() >= deadline:
                    raise AdapterUnavailable("BAOSTOCK_TIMEOUT")
            status, rows, error_code = parent.recv()
            process.join(timeout=1)
            if process.is_alive():
                process.terminate()
                process.join(timeout=2)
            if status != "OK":
                raise AdapterUnavailable(status, provider_error_code=error_code)
            return rows
        finally:
            parent.close()
            if process.is_alive():
                process.terminate()
                process.join(timeout=2)

    def fetch_page(self, request):
        instrument, code, start, end = self._request(request)
        if instrument.startswith("XBSE:"):
            raise ValueError("BAOSTOCK_MARKET_UNSUPPORTED")
        market = "sh" if instrument.startswith("XSHG:") else "sz"
        client = self.client or importlib.import_module("baostock")
        self._wait()
        with self._session_lock, self._sdk_session_lock:
            if self.client is None:
                native_rows = self._isolated_session(market + "." + code, start, end)
            else:
                native_rows = self._session(client, market + "." + code, start, end)
            if len(native_rows) > request.batch_size:
                raise ValueError("PROVIDER_PAGE_SIZE")
            rows = [_bar(self.authorization.provider_id, self.authorization.license_id,
                instrument, fields[0], fields[1], fields[2], fields[3], fields[4],
                fields[5], fields[6], volume_unit="UNKNOWN", turnover_unit="UNKNOWN", response_hash=None)
                for fields in native_rows]
            return self._finish(rows, request)
