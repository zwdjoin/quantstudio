"""Trusted local provider registration. Never accept grants from request bodies."""
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import Optional, Protocol

from .model import ID, day
from .provider import Authorization


@dataclass(frozen=True)
class DataRequest:
    dataset: str
    instruments: tuple
    start: str
    end: str
    frequency: str = "1d"
    cursor: Optional[str] = field(default=None, repr=False)
    batch_size: int = 1000

    def __post_init__(self):
        if day(self.start) > day(self.end):
            raise ValueError("DATE_RANGE")
        if type(self.batch_size) is not int or not 1 <= self.batch_size <= 10000:
            raise ValueError("BATCH_SIZE")
        if self.cursor is not None and (not isinstance(self.cursor, str) or not self.cursor):
            raise ValueError("CURSOR")
        if not isinstance(self.instruments, tuple) or not all(
            isinstance(i, str) and i for i in self.instruments
        ):
            raise ValueError("INSTRUMENTS")


@dataclass(frozen=True)
class DataBatch:
    records: tuple = field(repr=False)
    source: str
    license: str
    fetched_at: str
    next_cursor: Optional[str] = field(repr=False)
    provenance: DataRequest


class ProviderAccessDenied(PermissionError):
    pass


class ProviderRateLimited(RuntimeError):
    pass


class ProviderTransportError(RuntimeError):
    pass


class PagedProvider(Protocol):
    authorization: Authorization

    def fetch_page(self, request: DataRequest) -> tuple:
        """Return (records, next_cursor). None marks the last page."""
        ...


@dataclass(frozen=True)
class _Registration:
    provider: object = field(repr=False)
    authorization: Authorization
    capabilities: frozenset
    purposes: frozenset
    credential_ref: Optional[str] = field(repr=False)


class ProviderRegistry:
    """One partition per registry. Only the consuming transaction commits cursors."""

    def __init__(self, *, synthetic: bool):
        if type(synthetic) is not bool:
            raise ValueError("PARTITION")
        self._synthetic = synthetic
        self._entries = {}

    def register(self, provider, *, capabilities, purposes=(), credential_ref=None):
        auth = provider.authorization
        source = auth.provider_id
        if not ID.fullmatch(source) or source in self._entries:
            raise ValueError("PROVIDER_ID")
        if auth.synthetic is not self._synthetic or not isinstance(auth.datasets, tuple):
            raise PermissionError("PROVIDER_PARTITION")
        if not self._synthetic and auth.license_id == "project-test-only":
            raise PermissionError("PROVIDER_PARTITION")
        if credential_ref is not None and not ID.fullmatch(credential_ref):
            raise ValueError("CREDENTIAL_ALIAS")
        matrix = frozenset(capabilities)
        scopes = frozenset(purposes)
        if not matrix or any(not isinstance(pair, tuple) or len(pair) != 2
                             or not all(isinstance(s, str) and s for s in pair)
                             for pair in matrix):
            raise ValueError("CAPABILITIES")
        if scopes - {"read", "publish", "derive", "display", "sync", "ai", "raw"}:
            raise ValueError("PURPOSE")
        self._entries[source] = _Registration(provider, auth, matrix, scopes, credential_ref)

    def capabilities(self, source):
        return self._entries[source].capabilities

    def require(self, source, dataset, frequency, purpose):
        entry = self._entries.get(source)
        if not entry or purpose not in entry.purposes or (dataset, frequency) not in entry.capabilities:
            raise PermissionError("PROVIDER_SCOPE")
        auth = entry.authorization
        if auth != entry.provider.authorization or (purpose == "raw" and auth.raw_retention_allowed is not True):
            raise PermissionError("PROVIDER_GRANT")
        try:
            auth.require(dataset)
        except (AttributeError, ValueError, TypeError):
            raise PermissionError("PROVIDER_INVALID_GRANT") from None
        return auth

    def health(self, source):
        entry = self._entries.get(source)
        if not entry:
            return False
        for dataset, frequency in entry.capabilities:
            try:
                self.require(source, dataset, frequency, "read")
            except PermissionError:
                continue
            return True
        return False

    def source_fingerprint(self,source,request,cancelled):
        self.require(source,request.dataset,request.frequency,'read')
        fingerprint=getattr(self._entries[source].provider,'source_fingerprint',None)
        if not callable(fingerprint):raise ValueError('PROVIDER_FINGERPRINT_UNSUPPORTED')
        result=fingerprint(cancelled)
        import re
        if not isinstance(result,str) or not re.fullmatch('[a-f0-9]{64}',result):
            raise ValueError('PROVIDER_FINGERPRINT')
        self.require(source,request.dataset,request.frequency,'read')
        return result

    def confirm_complete(self,source,request,records_seen,cancelled):
        self.require(source,request.dataset,request.frequency,'read')
        verify=getattr(self._entries[source].provider,'verify_complete',None)
        if not callable(verify):raise ValueError('PROVIDER_COMPLETENESS_UNSUPPORTED')
        if verify(request,records_seen,cancelled) is not True:raise ValueError('PROVIDER_INCOMPLETE')
        self.require(source,request.dataset,request.frequency,'read')

    def fetch_batches(self, source, request, *, cancelled=lambda:False):
        """Retry transient errors before yielding. Legacy fetch is a bounded single page."""
        seen = {request.cursor}
        while True:
            auth = self.require(source, request.dataset, request.frequency, "read")
            provider = self._entries[source].provider
            for attempt in range(2):
                try:
                    if cancelled():raise RuntimeError("PROVIDER_CANCELLED")
                    if callable(getattr(type(provider), "fetch_page_cancelled", None)):
                        rows, cursor = provider.fetch_page_cancelled(request,cancelled)
                    elif hasattr(provider, "fetch_page"):
                        rows, cursor = provider.fetch_page(request)
                    else:
                        if request.cursor is not None or request.instruments:
                            raise ValueError("LEGACY_FILTER")
                        rows = provider.fetch(request.dataset, request.start, request.end)
                        cursor = None
                    break
                except (ProviderAccessDenied, ProviderRateLimited, ProviderTransportError):
                    raise
                except RuntimeError as exc:
                    if cancelled():raise RuntimeError("PROVIDER_CANCELLED") from None
                    raise RuntimeError("PROVIDER_FETCH_FAILED") from None
                except (TimeoutError, ConnectionError):
                    if attempt:
                        raise RuntimeError("PROVIDER_UNAVAILABLE") from None
                    self.require(source, request.dataset, request.frequency, "read")
                except Exception:
                    raise RuntimeError("PROVIDER_FETCH_FAILED") from None

            self.require(source, request.dataset, request.frequency, "read")
            if not isinstance(rows, (tuple, list)) or len(rows) > request.batch_size:
                raise ValueError("PAGE_SIZE")
            if not rows and cursor is not None:raise ValueError('PAGE_EMPTY_NONTERMINAL')
            if cursor is not None and (not isinstance(cursor, str) or not cursor or cursor in seen):
                raise ValueError("PAGE_CURSOR")
            for row in rows:
                if (not isinstance(row, dict) or row.get("source", source) != source
                        or row.get("license", auth.license_id) != auth.license_id
                        or (request.instruments and row.get("instrument_id") not in request.instruments)):
                    raise PermissionError("PAGE_SCOPE")
            yield DataBatch(tuple(rows), source, auth.license_id,
                            datetime.now(timezone.utc).isoformat(), cursor, request)
            if cursor is None:
                return
            seen.add(cursor)
            request = replace(request, cursor=cursor)
