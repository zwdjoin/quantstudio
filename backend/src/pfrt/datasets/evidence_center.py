"""Read-only evidence views and independent admission conditions."""
from dataclasses import asdict
from datetime import datetime, timezone
from .evidence_registry import EvidenceRegistry, Scope, USES, STATES
from .tdx_spec import CANDIDATE, field_dictionary
from .validation_evidence import matrix
from .trust_registry import digest

DIMENSIONS = ("source", "authorization", "format", "semantics", "calendar", "actions",
              "availability", "pit")
REQUIRED_CHECKS = {
    "source": ("identity", "acquisition", "content"),
    "format": ("layout", "parser", "independent_sample"),
    "semantics": ("units", "precision", "meaning", "market_scope"),
    "calendar": ("market", "coverage", "historical_revisions"),
    "actions": ("coverage", "event_dates", "factor_reproduction"),
    "availability": ("first_available", "revision_history"),
    "pit": ("first_available", "revision_history", "identity", "actions", "pool_history",
            "survivorship", "no_lookahead"),
}
LEVELS = {"LEVEL 0": "raw", "LEVEL 1": "format", "LEVEL 2": "semantics",
          "LEVEL 3": "calendar", "LEVEL 4": "actions", "LEVEL 5": "authorization", "LEVEL 6": "pit"}


def calendar_fingerprint(calendar):
    return digest({"summary": calendar.summary(), "entries": [
        {"date": e.day.trading_date, "state": e.state,
         "sessions": [asdict(s) for s in e.day.sessions]} for e in calendar.entries]})


def calendar_report(calendar, rows, *, instrument, listed_from, listed_until=None, status_by_date=None):
    """Report coverage without inferring suspension or missing trades from weekdays."""
    from .model import day
    if listed_from:
        day(listed_from)
    if listed_until:
        day(listed_until)
    dates = {r["trade_date"] for r in rows}
    missing, nontrading, outside, unknown, suspended = [], [], [], [], []
    status_by_date = status_by_date or {}
    for d in sorted(dates):
        day(d)
        entry = calendar.lookup(d) if calendar else None
        if listed_from and d < listed_from or listed_until and d > listed_until:
            outside.append(d)
        if entry is None:
            unknown.append(d)
        elif entry.state == "UNKNOWN":
            unknown.append(d)
        elif not entry.day.is_trading_day:
            nontrading.append(d)
    expected = present = 0
    first, last = (min(dates), max(dates)) if dates else (None, None)
    if calendar and dates:
        for entry in calendar.entries:
            d = entry.day.trading_date
            if first <= d <= last and (not listed_from or d >= listed_from) and (not listed_until or d <= listed_until):
                if entry.day.is_trading_day:
                    if status_by_date.get(d) == "SUSPENDED":
                        suspended.append(d)
                        continue
                    expected += 1
                    if d in dates:
                        present += 1
                    else:
                        missing.append(d)
    return {"instrument": instrument, "missing_candidates": missing, "nontrading": nontrading,
            "outside_listing": outside, "unknown_dates": unknown, "suspended_dates": suspended,
            "listing_status": "PROVIDED" if listed_from else "UNKNOWN",
            "market_open_days": expected, "observed_open_days": present,
            "coverage": present / expected if expected else None,
            "missing_classification": "UNKNOWN; requires independent suspension evidence",
            "calendar_version": calendar.version if calendar else None}


def build_center(manifest, *, symbol=None, market=None, source=None, registry=None, sources=None, research=None):
    registry = registry or EvidenceRegistry()
    symbols = sorted(manifest["identities"])
    if symbol and symbol not in symbols:
        raise ValueError("EVIDENCE_SYMBOL")
    # Source names here describe the existing experimental manifest only.
    source_name = manifest["source"]
    if source and source != source_name:
        raise ValueError("EVIDENCE_SOURCE")
    selected = [s for s in symbols if (not symbol or s == symbol)
                and (not market or {"SH": "SSE", "SZ": "SZSE", "BJ": "BSE"}.get(s[:2].upper()) == market)]
    if market and market not in ("SSE", "SZSE", "BSE", "HKEX"):
        raise ValueError("EVIDENCE_MARKET")
    fields = matrix(manifest)
    scope = Scope("TDX_LOCAL", "experimental", manifest["version"])
    evidence = registry.items(scope)
    rows = []
    manifest_hash = digest(manifest)
    declared = sources.describe(scope, "TDX_LOCAL") if sources else None
    license_id = declared.get("license_id") if declared and declared["verification_status"] == "VERIFIED" else None
    uses = {u: registry.license_use(scope, license_id, u, "CN") if license_id else "UNKNOWN" for u in USES}
    for s in selected:
        raw = manifest["reports"][s]
        # Only explicit scoped, independently reviewed assertions can verify a dimension.
        raw_proof = registry.verified(scope, "RAW", s)
        raw_verified = (raw_proof and raw_proof["details"].get("manifest_sha256") == manifest_hash
                        and raw_proof["details"].get("fingerprint_checked") is True
                        and raw_proof["details"].get("integrity_checked") is True)
        dims = {"raw": "VERIFIED" if raw_verified else "PARTIALLY_VERIFIED"
                if raw.get("input", 0) > 0 else "UNKNOWN"}
        for dimension, kind in (("source", "SOURCE"), ("authorization", "LICENSE"),
                                ("format", "FORMAT"), ("semantics", "SEMANTICS"),
                                ("calendar", "CALENDAR"), ("actions", "ACTION"),
                                ("availability", "AVAILABILITY"), ("pit", "PIT")):
            proof = registry.verified(scope, kind, s)
            details = proof["details"] if proof else {}
            checks = details.get("checks", {})
            dims[dimension] = "VERIFIED" if (dimension in REQUIRED_CHECKS
                and details.get("manifest_sha256") == manifest_hash and details.get("complete") is True
                and isinstance(checks, dict) and all(checks.get(k) == "VERIFIED"
                                                    for k in REQUIRED_CHECKS[dimension])) else "UNKNOWN"
            if any(e["subject"] == s and e["evidence_type"] == kind and e["status"] == "CONFLICTED"
                   for e in evidence):
                dims[dimension] = "CONFLICTED"
        if dims["authorization"] != "CONFLICTED" and all(
                uses[u] == "ALLOWED" for u in ("personal_local", "persistence", "conversion")):
            dims["authorization"] = "VERIFIED"
        elif dims["authorization"] != "CONFLICTED":
            dims["authorization"] = "UNKNOWN"
        from .admission_decisions import evaluate_decisions
        decisions = evaluate_decisions(dims, version=manifest["version"], symbol=s,
            evidence_ids=[e["evidence_id"] for e in evidence if e["subject"] == s],
            research_authorized=uses["research_backtest"] == "ALLOWED")
        rows.append({"symbol": s, "dimensions": dims,
                     "levels": {level: dims[key] for level, key in LEVELS.items()},
                     "fields": fields.get(s, {}), "decisions": decisions,
                     "raw_lineage": {"raw_version":raw.get("raw_version", manifest.get("raw_version")),
                         "file_sha256":raw.get("source_sha256"), "manifest_sha256":manifest_hash},
                     "quality": {"input":raw.get("input"), "accepted":raw.get("accepted"),
                         "rejected":len(raw.get("rejected", [])), "duplicates":raw.get("duplicates")},
                     "standard_allowed": False,
                     "strict_pit_allowed": False, "formal_adjustment_allowed": False})
    history = research.admission_history(scope, symbol) if research else []
    research_allowed = sources.authorized_sources(scope, "research_backtest") if sources else {}
    catalog = research.view(scope, symbol, research_allowed) if research and research_allowed else {
        "calendars": [], "actions": [], "factors": []}
    return {"version": manifest["version"], "scope": manifest["scope"],
            "evaluated_at": datetime.now(timezone.utc).isoformat(),
            "source": source_name, "sources": [declared] if declared else [{"source_id": "TDX_LOCAL", "source_name": source_name,
             "source_type": "LOCAL_HISTORY", "acquisition_method": "UNKNOWN", "original_format": "TDX_DAY_CANDIDATE",
             "market_scope": ["SSE", "SZSE"], "security_scope": "A_SHARE_CANDIDATE",
             "frequency": "DAILY", "acquisition_time": None, "source_version": manifest.get("raw_version"),
             "content_hash": None, "license_id": None, "evidence_references": [],
             "verification_status": "UNKNOWN"}],
            "license_uses": uses, "authorization_target": ["personal_local", "persistence", "conversion"],
            "license_expiring_30d": registry.license_expiring(scope, license_id) if license_id else None, "formats": [asdict(CANDIDATE) |
             {"fingerprint": CANDIDATE.fingerprint}], "evidence": evidence, "rows": rows,
            "field_dictionary": field_dictionary(), "dimensions": DIMENSIONS, "admission_history": history, **catalog,
            "unresolved": ["正式数据许可及用途范围", "TDX 本地二进制规格和字段单位",
                           "市场完整历史日历与证券停复牌记录", "公司行为完整历史及首次可用时间"],
            "standard_allowed": False, "strict_pit_allowed": False, "formal_adjustment_allowed": False}
