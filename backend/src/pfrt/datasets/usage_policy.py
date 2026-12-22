"""Operation-level rights, evaluated separately from adapter admission."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable

from .admission import AdmissionResult, EVIDENCE_STATUSES, STATUSES
from .exchange_calendar import EffectiveDateRange
from .standard_model import _id


class Capability(Enum):
    API_ACCESS = "API_ACCESS"
    LOCAL_PERSISTENCE = "LOCAL_PERSISTENCE"
    CLOUD_STORAGE = "CLOUD_STORAGE"
    BACKUP = "BACKUP"
    DERIVED_DATA = "DERIVED_DATA"
    DISPLAY = "DISPLAY"
    REDISTRIBUTION = "REDISTRIBUTION"
    COMMERCIAL_USE = "COMMERCIAL_USE"


@dataclass(frozen=True)
class UsageScope:
    provider_id: str
    product_id: str
    dataset_id: str
    territory: str
    audience: str
    purpose: str

    def __post_init__(self) -> None:
        for key, value in vars(self).items():
            _id(value, key)


class Permission(Enum):
    UNKNOWN = "UNKNOWN"
    DENIED = "DENIED"
    ALLOWED = "ALLOWED"


@dataclass(frozen=True)
class ReviewedRight:
    """One trusted reviewer finding. Never construct grants from request parameters."""
    scope: UsageScope
    operation: Capability
    evidence_ids: tuple[str, ...]
    evidence_status: str = "UNKNOWN"
    decision: Permission = Permission.UNKNOWN
    coverage: EffectiveDateRange | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.scope, UsageScope) or not isinstance(self.operation, Capability):
            raise ValueError("INVALID_RIGHT_SCOPE")
        if not isinstance(self.decision, Permission) or self.evidence_status not in STATUSES:
            raise ValueError("INVALID_RIGHT_STATUS")
        if type(self.evidence_ids) is not tuple:
            raise ValueError("INVALID_REFERENCES")
        for ref in self.evidence_ids:
            _id(ref, "EVIDENCE")
        if self.decision is Permission.ALLOWED and (
            not self.evidence_ids or self.evidence_status not in EVIDENCE_STATUSES
            or not isinstance(self.coverage, EffectiveDateRange)
        ):
            raise ValueError("UNSUPPORTED_GRANT")


def permits(admission: AdmissionResult, scope: UsageScope, operations: Iterable[Capability],
            *, day: str, rights: Iterable[ReviewedRight], registered_ids: frozenset[str]) -> bool:
    """Require full dataset admission AND affirmative, exact, unambiguous rights."""
    if (admission.status != "ADMITTED" or admission.blockers
            or (admission.provider_id, admission.dataset_id) != (scope.provider_id, scope.dataset_id)):
        return False
    required = set(operations)
    if not required or scope.purpose not in {"commercial", "noncommercial"}:
        return False
    if scope.purpose == "commercial":
        required.add(Capability.COMMERCIAL_USE)
    applicable = [r for r in rights if r.scope == scope and (r.coverage is None or day in r.coverage)]
    if not isinstance(registered_ids, frozenset):
        return False
    for op in required:
        matches = [r for r in applicable if r.operation is op]
        if len(matches) != 1 or matches[0].decision is not Permission.ALLOWED:
            return False
        if not registered_ids.issuperset(matches[0].evidence_ids):
            return False
    return True


# Research findings are not grants. Each operation retains its own evidence.
# Product IDs here are local review labels, not authenticated provider IDs.
def research_rights() -> tuple[ReviewedRight, ...]:
    findings = []
    for provider, product, dataset, refs in (
        ("tdx", "AI_POINTS", "service", ("ta",)),
        ("tdx", "TQ", "stocks", ("tx", "mx")),
        ("ifind", "iFinD", "API", ("th", "ix")),
        ("choice", "Choice", "API", ("em",)),
        ("akshare", "1.20.88", "stock_zh_a_hist_em", ("ar", "aq")),
        ("tushare-pro", "Pro", "cn.a_share.daily_bars", ("tu",)),
        ("tushare-pro", "Pro", "income", ("ti",)),
        ("tushare-pro", "Pro", "forecast", ("tf",)),
        ("tushare-pro", "Pro", "express", ("tp",)),
        ("tushare-pro", "Pro", "dividend", ("tdv",)),
        ("baostock", "python", "query_history_k_data_plus", ("bp",)),
        ("sse", "trading_information", "cn.a_share.daily_bars", ("h6",)),
        ("szse", "trading_information", "cn.a_share.daily_bars", ("z6",)),
        ("worldbank", "WDI", "NY.GDP.MKTP.CD", ("bd", "wd", "cc")),
    ):
        scope = UsageScope(provider, product, dataset, "CN_MAINLAND", "self", "commercial")
        for op in Capability:
            restricted = product == "AI_POINTS" and op in (
                Capability.COMMERCIAL_USE, Capability.REDISTRIBUTION)
            findings.append(ReviewedRight(
                scope, op, refs, decision=Permission.DENIED if restricted else Permission.UNKNOWN,
                coverage=EffectiveDateRange("2026-11-01", "2026-12-22") if restricted else None,
            ))
    return tuple(findings)
