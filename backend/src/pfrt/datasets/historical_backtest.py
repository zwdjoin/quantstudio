"""Bounded, read-only research replay. No Standard or strict PIT admission."""
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from .evidence_registry import timestamp
from .model import day
from .pit_replay import replay, ReplayRecord
from .standard_preview import preview_bar
from .trust_registry import digest
from pfrt.backtest import _simulate_single_asset

RULE = "historical-research-v1"
MAX_SESSIONS = 60
MAX_RECORDS = 5000

DEPENDENCY_PROOFS = {"IDENTITY":"SOURCE", "BAR":"SEMANTICS", "CALENDAR":"CALENDAR",
                     "SUSPENSION":"CALENDAR", "ACTION":"ACTION", "FACTOR":"PIT",
                     "AVAILABILITY":"AVAILABILITY"}


def evaluate_dependencies(declarations, *, instrument, start, end, scope, registry, authorized_sources):
    """Check declared coverage independently; a declaration never grants admission."""
    if not isinstance(declarations, dict) or not declarations:
        raise ValueError("DEPENDENCIES_REQUIRED")
    results = {}
    for domain, subject in declarations.items():
        if domain not in DEPENDENCY_PROOFS or not isinstance(subject, str) or not subject:
            raise ValueError("DEPENDENCY_INVALID")
        proof = registry.verified(scope, DEPENDENCY_PROOFS[domain], subject)
        details = proof["details"] if proof else {}
        results[domain] = bool(details.get("complete") is True
            and details.get("instrument") == instrument
            and details.get("start") == start and details.get("end") == end
            and details.get("source_id") in authorized_sources
            and authorized_sources[details["source_id"]] == details.get("source_version"))
    return results


def historical_backtest(*, spec, records, scope, registry, authorized_sources):
    """Execute a signed catalog run using information visible at each close.

    Calendar and action coverage must be independently reviewed. This model
    deliberately blocks action windows rather than silently using raw prices
    across an unsupported event.
    """
    def blocked(reason):
        body = {"status": "BLOCKED", "reason": reason, "rule_version": RULE,
                "version": scope.version, "strict_pit_allowed": False, "standard_allowed": False}
        return body | {"sha256": digest(body)}

    if not authorized_sources:
        return blocked("RESEARCH_AUTHORIZATION_UNKNOWN")
    proof = registry.verified(scope, "PIT", spec.get("run_id", ""))
    if not proof or proof["details"].get("backtest_sha256") != digest(spec):
        return blocked("BACKTEST_SPEC_EVIDENCE")
    try:
        instrument = spec["instrument"]
        start, end = day(spec["start"]), day(spec["end"])
        dependency_results = None
        if "dependencies" in spec:
            dependency_results = evaluate_dependencies(spec["dependencies"], instrument=instrument,
                start=start, end=end, scope=scope, registry=registry, authorized_sources=authorized_sources)
            if not all(dependency_results.values()):
                return blocked("STRATEGY_DEPENDENCY_UNKNOWN")
        cutoff = timestamp(spec["as_of"])
        sessions = spec["sessions"]
        if (not isinstance(sessions, list) or not 1 <= len(sessions) <= MAX_SESSIONS
                or len(records) > MAX_RECORDS or start > end):
            return blocked("BACKTEST_SCOPE_LIMIT")
        for kind, key, content in (
            ("CALENDAR", "calendar_subject", sessions),
            ("ACTION", "action_subject", spec["actions"]),
        ):
            p = registry.verified(scope, kind, spec[key])
            d = p["details"] if p else {}
            if (not d.get("source_id") or authorized_sources.get(d["source_id"]) != d.get("source_version")
                    or d.get("instrument") != instrument or d.get("start") != start
                    or d.get("end") != end or d.get("complete") is not True
                    or d.get("coverage_sha256") != digest(content)):
                return blocked(kind + "_COVERAGE_UNKNOWN")
        if spec["actions"] != []:
            return blocked("CORPORATE_ACTION_MODEL_UNSUPPORTED")
        if sessions[0]["date"] != start or sessions[-1]["date"] != end:
            return blocked("CALENDAR_RANGE")
        indexed = {}
        for raw in records:
            r = raw if isinstance(raw, ReplayRecord) else ReplayRecord(**raw)
            if r.record_id in indexed:
                return blocked("DUPLICATE_RECORD_ID")
            indexed[r.record_id] = r
        bars, lineage, previous = [], [], ""
        for session in sessions:
            d = day(session["date"])
            at = timestamp(session["decision_at"])
            if (d <= previous or at > cutoff or
                    at.astimezone(ZoneInfo("Asia/Shanghai")).date().isoformat() != d):
                return blocked("CALENDAR_DECISION_TIME")
            previous = d
            report = replay(records, scope=scope, registry=registry,
                authorized_sources=authorized_sources, as_of=session["decision_at"],
                business_date=d, pool_id=spec["pool_id"], formula_version="ma-close-v1")
            if report["status"] != "RESEARCH_ONLY" or report["members"] != [instrument]:
                return blocked("HISTORICAL_REPLAY_BLOCKED")
            identities = [r["payload"] for r in report["selected"] if r["domain"] == "IDENTITY"
                          and r["payload"]["instrument_id"] == instrument]
            if (len(identities) != 1 or identities[0].get("security_type") != "EQUITY"
                    or identities[0].get("currency") != "CNY"
                    or identities[0].get("market_id") not in ("SSE", "SZSE", "BSE")):
                return blocked("BACKTEST_IDENTITY_SCOPE")
            selected = [r for r in report["selected"] if r["domain"] == "BAR"
                        and r["payload"]["instrument_id"] == instrument and r["payload"]["trade_date"] == d]
            status = session["status"]
            if status == "SUSPENDED":
                if selected:
                    return blocked("SUSPENSION_BAR_CONFLICT")
                bar = {"open": None, "close": None}
            elif status == "TRADING":
                if len(selected) != 1:
                    return blocked("HISTORICAL_BAR_MISSING")
                # PIT signatures alone do not establish format or field semantics.
                for record_id in selected[0]["records"]:
                    preview_bar(indexed[record_id], scope=scope, registry=registry,
                                authorized_sources=authorized_sources)
                bar = dict(selected[0]["payload"])
            else:
                return blocked("SESSION_STATUS_UNKNOWN")
            bar.update(instrument_id=instrument, period="1d", trade_date=d,
                       available_at=session["decision_at"], status=status)
            if status == "TRADING":
                mode = session.get("limit_mode")
                if not ((mode == "NO_LIMIT" and session.get("limit_up") is None and session.get("limit_down") is None)
                        or (mode == "LIMITED" and session.get("limit_up") is not None and session.get("limit_down") is not None)):
                    return blocked("PRICE_LIMIT_UNKNOWN")
                lot = session.get("lot_size")
                if type(lot) is not int or lot <= 0 or type(spec.get("quantity")) is not int or spec["quantity"] % lot:
                    return blocked("LOT_SIZE_UNKNOWN_OR_INVALID")
                for key in ("tick_size", "limit_up", "limit_down", "open_buy_allowed", "open_sell_allowed"):
                    if key not in session:
                        return blocked("EXECUTION_RULES_UNKNOWN")
                    bar[key] = session[key]
            bars.append(bar)
            lineage.append({"date": d, "replay_sha256": report["sha256"],
                            "bar_records": selected[0]["records"] if selected else []})
        result = _simulate_single_asset(instrument_id=instrument, bars=bars,
            formula=spec["formula"], initial_cash=spec["initial_cash"], quantity=spec["quantity"],
            commission_per_fill=spec["commission_per_fill"], version=scope.version,
            as_of=spec["as_of"], _historical=True, slippage_bps=spec["slippage_bps"],
            buy_fee_bps=spec["buy_fee_bps"], sell_fee_bps=spec["sell_fee_bps"])
        peak = Decimal(result["initial_cash"])
        drawdown = Decimal(0)
        for mark in result["equity_curve"]:
            if mark["equity"] is None:
                continue
            equity = Decimal(mark["equity"])
            peak = max(peak, equity)
            drawdown = max(drawdown, (peak - equity) / peak)
        result["metrics"] = {
            "return_fraction": None if result["equity"] is None else
                str(Decimal(result["equity"]) / Decimal(result["initial_cash"]) - 1),
            "max_drawdown_fraction": str(drawdown),
            "drawdown_complete": all(m["equity"] is not None for m in result["equity_curve"]),
            "total_fees": str(sum((Decimal(f["commission"]) for f in result["fills"]), Decimal(0))),
        }
        body = {"status": "RESEARCH_ONLY", "rule_version": RULE, "version": scope.version,
                "run_id": spec["run_id"], "spec_sha256": digest(spec), "lineage": lineage,
                "declared_dependencies": dependency_results,
                "result": result, "strict_pit_allowed": False, "standard_allowed": False}
        return body | {"sha256": digest(body)}
    except (KeyError, TypeError, ValueError, ArithmeticError):
        return blocked("BACKTEST_INVALID_OR_UNSUPPORTED")
