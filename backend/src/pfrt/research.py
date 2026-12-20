"""Read-only Python client for the authenticated local synthetic research API.

This module sends explicitly versioned/PIT queries to the loopback service. It
never writes datasets or executes user supplied Python.
"""
from __future__ import annotations

import json
import re
from itertools import islice
from typing import Any, Callable, Dict, Iterable, Mapping, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from pfrt.market.api import NATIVE

MAX_REQUEST_BYTES = 65536
MAX_RESPONSE_BYTES = 8 * 1024 * 1024
ALLOWED_DATASETS = frozenset(("market_bar", "facts", "actions", "factors"))


class ResearchClientError(RuntimeError):
    """Base class for local API client failures."""


class ResearchAPIError(ResearchClientError):
    def __init__(self, status: int, code: str):
        self.status = status
        self.code = code
        super().__init__("research API returned HTTP %d (%s)" % (status, code))


class ResearchProtocolError(ResearchClientError):
    """Response exceeded the client limit or was not valid JSON."""


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req: Request, fp: Any, code: int, msg: str,
                         headers: Any, newurl: str) -> None:
        return None


Transport = Callable[[Request, float], Tuple[int, bytes]]


class ResearchClient:
    """Small, authenticated, read-only wrapper for local QuantStudio queries."""

    def __init__(self, token: str, base_url: str = "http://127.0.0.1:8785",
                 timeout: float = 5.0, _transport: Optional[Transport] = None):
        if (not isinstance(token, str) or not 32 <= len(token) <= 256 or
                any(ord(char) < 33 or ord(char) > 126 for char in token)):
            raise ValueError("TOKEN_LENGTH")
        if not isinstance(timeout, (int, float)) or not 0.1 <= float(timeout) <= 15.0:
            raise ValueError("TIMEOUT_RANGE")
        parsed = urlsplit(base_url)
        if (parsed.scheme != "http" or parsed.hostname != "127.0.0.1" or
                parsed.username or parsed.password or parsed.query or parsed.fragment or
                parsed.path not in ("", "/") or parsed.port is None):
            raise ValueError("LOOPBACK_URL_REQUIRED")
        self._token = token
        self._base_url = "http://127.0.0.1:%d" % parsed.port
        self._timeout = float(timeout)
        self._transport = _transport or self._open
        # The client is restricted to loopback. Ignore HTTP(S)_PROXY entirely
        # so a proxy cannot receive the bearer token for a localhost request.
        self._opener = build_opener(ProxyHandler({}), _NoRedirect())

    def _open(self, request: Request, timeout: float) -> Tuple[int, bytes]:
        try:
            with self._opener.open(request, timeout=timeout) as response:
                data = response.read(MAX_RESPONSE_BYTES + 1)
                return response.status, data
        except HTTPError as error:
            return error.code, error.read(MAX_RESPONSE_BYTES + 1)
        except URLError as error:
            reason = getattr(error, "reason", None)
            if isinstance(reason, TimeoutError):
                raise ResearchClientError("local research API timed out") from None
            raise ResearchClientError("local research API unavailable") from None

    def _request(self, path: str, method: str = "GET",
                 body: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
        data = None if body is None else json.dumps(body, separators=(",", ":"),
                                                   ensure_ascii=False, allow_nan=False).encode("utf-8")
        if data is not None and len(data) > MAX_REQUEST_BYTES:
            raise ValueError("REQUEST_SIZE")
        request = Request(self._base_url + path, data=data, method=method,
                          headers={"Authorization": "Bearer " + self._token,
                                   "Origin": NATIVE,
                                   **({"Content-Type": "application/json"} if data is not None else {})})
        status, raw = self._transport(request, self._timeout)
        if len(raw) > MAX_RESPONSE_BYTES:
            raise ResearchProtocolError("research API response exceeded 8 MiB")
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ResearchProtocolError("research API returned invalid JSON") from None
        if not isinstance(payload, dict):
            raise ResearchProtocolError("research API returned a non-object response")
        if status < 200 or status >= 300:
            code = payload.get("code")
            raise ResearchAPIError(status, code if isinstance(code, str) else "API_ERROR")
        return payload

    @staticmethod
    def _version(version: str) -> None:
        if not isinstance(version, str) or re.fullmatch(r"[a-f0-9]{32}", version) is None:
            raise ValueError("VERSION_ID")

    def versions(self, limit: int = 50) -> Tuple[Dict[str, Any], ...]:
        if not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ValueError("VERSION_LIST_LIMIT")
        payload = self._request("/api/v1/versions?" + urlencode({"limit": limit}))
        rows = payload.get("versions")
        if not isinstance(rows, list):
            raise ResearchProtocolError("version response shape is invalid")
        for row in rows:
            if (not isinstance(row, dict) or row.get("synthetic") is not True or row.get("source") != "synthetic-m11" or
                    row.get("license") != "project-test-only" or
                    row.get("quality_status") != "VALIDATED_SYNTHETIC"):
                raise ResearchProtocolError("version response exceeded synthetic-only scope")
        return tuple(rows)

    def query(self, version: str, dataset: str, as_of: str,
              instruments: Iterable[str] = (), start: Optional[str] = None,
              end: Optional[str] = None, limit: int = 1000) -> Dict[str, Any]:
        self._version(version)
        if dataset not in ALLOWED_DATASETS:
            raise ValueError("DATASET")
        if not isinstance(as_of, str) or not as_of:
            raise ValueError("AS_OF_REQUIRED")
        if isinstance(instruments, (str, bytes)):
            raise ValueError("INSTRUMENT_SCOPE")
        # Bound iteration itself: callers may pass a lazy or unbounded iterable.
        ids = list(islice(iter(instruments), 101))
        if len(ids) > 100 or any(not isinstance(item, str) or not item or len(item) > 80 for item in ids):
            raise ValueError("INSTRUMENT_SCOPE")
        if len(ids) != len(set(ids)):
            raise ValueError("DUPLICATE_INSTRUMENT")
        if not isinstance(limit, int) or not 1 <= limit <= 10000:
            raise ValueError("QUERY_LIMIT")
        body: Dict[str, Any] = {"version": version, "dataset": dataset,
                                "as_of": as_of, "instruments": ids, "limit": limit}
        if start is not None:
            body["start"] = start
        if end is not None:
            body["end"] = end
        payload = self._request("/api/v1/query", "POST", body)
        if payload.get("version") != version or not isinstance(payload.get("rows"), list):
            raise ResearchProtocolError("query response did not match requested version")
        return payload

    def screen(self, definition: Mapping[str, Any]) -> Dict[str, Any]:
        if not isinstance(definition, Mapping):
            raise ValueError("SCREEN_DEFINITION")
        version = definition.get("version")
        self._version(version)
        payload = self._request("/api/v1/screen", "POST", definition)
        if (payload.get("version") != version or payload.get("synthetic") is not True or
                payload.get("license") != "project-test-only" or
                payload.get("quality_status") != "VALIDATED_SYNTHETIC"):
            raise ResearchProtocolError("screen response exceeded synthetic-only scope")
        return payload
