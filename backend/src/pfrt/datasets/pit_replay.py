"""Read-only, evidence-bound research replay across historical data domains.

This is a research diagnostic. It never grants Standard or strict PIT admission.
"""
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from .evidence_registry import timestamp
from .model import day, number
from .standard_model import Instrument, InstrumentAlias, InstrumentName
from .trust_registry import digest

DOMAINS = ("BAR", "FINANCIAL", "ACTION", "IDENTITY", "POOL", "CALENDAR", "SUSPENSION")
RULE = "evidence-replay-v1"


@dataclass(frozen=True)
class ReplayRecord:
    record_id: str
    domain: str
    logical_key: str
    source_id: str
    source_version: str
    revision: int
    published_at: str
    first_available_at: str
    received_at: str
    ingested_at: str
    revised_at: str | None
    effective_from: str
    effective_until: str | None
    quality: str
    payload: dict

    def fingerprint(self):
        return digest(asdict(self))

    def validate(self):
        if self.domain not in DOMAINS or not all(isinstance(x, str) and x for x in
                (self.record_id, self.logical_key, self.source_id, self.source_version)):
            raise ValueError("REPLAY_IDENTITY")
        if type(self.revision) is not int or self.revision < 1 or self.quality not in ("VALID", "QUARANTINED"):
            raise ValueError("REPLAY_REVISION")
        p, a, r, i = map(timestamp, (self.published_at, self.first_available_at, self.received_at, self.ingested_at))
        if not p <= a <= r <= i:
            raise ValueError("REPLAY_TIME_ORDER")
        if self.revision > 1 and not self.revised_at:
            raise ValueError("REPLAY_REVISION_TIME")
        if self.revised_at and not p <= timestamp(self.revised_at) <= a:
            raise ValueError("REPLAY_REVISION_TIME")
        day(self.effective_from)
        if self.effective_until and day(self.effective_until) <= self.effective_from:
            raise ValueError("REPLAY_EFFECTIVE_RANGE")
        self.validate_payload()

    def validate_payload(self):
        p = self.payload
        if not isinstance(p, dict):
            raise ValueError("REPLAY_PAYLOAD")
        if self.domain == "BAR":
            if (p.get("price_basis"), p.get("price_unit"), p.get("volume_unit"), p.get("turnover_unit")) != (
                    "RAW", "CNY", "SHARES", "CNY"):
                raise ValueError("REPLAY_BAR_UNITS")
            day(p["trade_date"])
            if not p.get("instrument_id") or self.effective_from != p["trade_date"]:
                raise ValueError("REPLAY_BAR_DATE")
            try:
                o,h,l,c,v,t = [number(str(p[k])) for k in ("open","high","low","close","volume","turnover")]
                if not all(x.is_finite() for x in (o,h,l,c,v,t)) or not (
                        0 < l <= min(o,c) <= max(o,c) <= h and v >= 0 and v == v.to_integral_value() and t >= 0):
                    raise ValueError("REPLAY_BAR_RANGE")
            except (InvalidOperation, KeyError):
                raise ValueError("REPLAY_BAR_RANGE") from None
        elif self.domain == "FINANCIAL":
            day(p["period_end"])
            if p["period_end"] > timestamp(self.published_at).astimezone(ZoneInfo("Asia/Shanghai")).date().isoformat():
                raise ValueError("REPLAY_FINANCIAL_FUTURE_PERIOD")
            if (not all(p.get(k) for k in ("instrument_id","statement","field","unit","currency"))
                    or p["unit"] == "UNKNOWN" or p["currency"] == "UNKNOWN" or "value" not in p):
                raise ValueError("REPLAY_FINANCIAL")
            if p["value"] is not None and not Decimal(str(p["value"])).is_finite():
                raise ValueError("REPLAY_FINANCIAL")
        elif self.domain == "IDENTITY":
            if not all(p.get(k) for k in ("instrument_id", "market_id", "security_type", "currency", "listing_date", "status")):
                raise ValueError("REPLAY_IDENTITY_UNKNOWN")
            values = dict(p)
            values["aliases"] = tuple(InstrumentAlias(**a) for a in values.get("aliases", ()))
            values["names"] = tuple(InstrumentName(**a) for a in values.get("names", ()))
            Instrument(**values)
        elif self.domain == "POOL":
            if not p.get("pool_id") or not isinstance(p.get("members"), list) or not all(
                    isinstance(m, str) and m for m in p["members"]) or len(set(p["members"])) != len(p["members"]):
                raise ValueError("REPLAY_POOL")
        elif self.domain == "CALENDAR":
            from .trading_calendar import calendars_from_data
            if p.get('evidence_status') not in ('OFFICIAL_VERIFIED', 'SYNTHETIC'):
                raise ValueError('REPLAY_CALENDAR_EVIDENCE')
            cal = calendars_from_data([p]).get(p['calendar_id'], p['version'])
            if not cal or not cal.lookup(self.effective_from):
                raise ValueError('REPLAY_CALENDAR_RANGE')
        elif self.domain == "SUSPENSION":
            if (not p.get('instrument_id') or p.get('state') not in ('SUSPENDED', 'RESUMED')
                    or not p.get('source_notice_id') or p.get('effective_date') != self.effective_from):
                raise ValueError('REPLAY_SUSPENSION_EVIDENCE')
        elif self.domain == "ACTION":
            from .evidence_research import parse_terms
            terms = parse_terms(p)
            if (not terms.action.available_at or timestamp(terms.action.available_at) > timestamp(self.first_available_at)
                    or timestamp(terms.action.announced_at) > timestamp(self.published_at)):
                raise ValueError("REPLAY_ACTION_TIME")


def replay(records, *, scope, registry, authorized_sources, as_of, business_date,
           pool_id, formula_version, timezone="Asia/Shanghai", factor_runs=()):
    """Select only signed, currently authorized, system-visible revisions.

    authorized_sources maps source IDs to reviewed source versions. The caller
    obtains it from SourceRegistry, never from a request.
    """
    cutoff = timestamp(as_of)
    day(business_date)
    if not pool_id or not formula_version:
        raise ValueError("REPLAY_CONFIG")
    from datetime import datetime
    if business_date != cutoff.astimezone(ZoneInfo(timezone)).date().isoformat():
        raise ValueError("REPLAY_DECISION_DATE_MISMATCH")
    records = sorted(records, key=lambda r: (str(r.record_id), repr(r)) if isinstance(r, ReplayRecord)
                     else (str(r.get("record_id", "")), repr(r)))
    if len(records) > 100000:
        raise ValueError("REPLAY_RECORD_LIMIT")
    groups, issues, seen = {}, [], set()
    for record in records:
        try:
            r = record if isinstance(record, ReplayRecord) else ReplayRecord(**record)
            # Future receipts must not alter an earlier replay.
            if timestamp(r.ingested_at) >= cutoff:
                continue
            if r.record_id in seen:
                raise ValueError("REPLAY_DUPLICATE_ID")
            seen.add(r.record_id)
            if authorized_sources.get(r.source_id) != r.source_version:
                raise ValueError("REPLAY_SOURCE_NOT_AUTHORIZED")
            proof = registry.verified(scope, "PIT", r.record_id)
            if not proof or proof["details"].get("record_sha256") != r.fingerprint():
                raise ValueError("REPLAY_EVIDENCE")
            r.validate()
            if timestamp(r.first_available_at) >= cutoff:
                continue
            groups.setdefault((r.domain, r.logical_key), {}).setdefault(r.source_id, []).append(r)
        except (ValueError, TypeError, KeyError, ArithmeticError) as e:
            issues.append({"record_id": getattr(record, "record_id", None) or
                           (record.get("record_id") if isinstance(record, dict) else None),
                           "reason": str(e) if isinstance(e, ValueError) and str(e).startswith("REPLAY_")
                           else "REPLAY_INVALID"})
    selected, conflicts = [], []
    for (domain, key), sources in sorted(groups.items()):
        candidates = []
        for source, history in sorted(sources.items()):
            history.sort(key=lambda r: r.revision)
            if ([r.revision for r in history] != list(range(1, len(history) + 1)) or
                    any(timestamp(a.first_available_at) >= timestamp(b.first_available_at)
                        for a,b in zip(history, history[1:]))):
                issues.append({"domain":domain, "key":key, "source":source, "reason":"REPLAY_REVISION_ORDER"})
                continue
            latest = history[-1]
            if latest.quality == "QUARANTINED":
                issues.append({"record_id":latest.record_id, "reason":"REPLAY_QUARANTINED"})
                continue
            if latest.effective_from <= business_date and (
                    not latest.effective_until or business_date < latest.effective_until):
                candidates.append(latest)
        if len({digest(r.payload) for r in candidates}) > 1:
            conflicts.append({"domain":domain, "key":key, "candidates":[
                {"record_id":r.record_id,"source":r.source_id,"revision":r.revision,
                 "sha256":r.fingerprint()} for r in candidates]})
        elif candidates:
            # Equivalent values can share a result, while all lineage is retained.
            selected.append({"domain":domain, "key":key, "payload":candidates[0].payload,
                             "records":[r.record_id for r in candidates],
                             "fingerprints":[r.fingerprint() for r in candidates]})
    identity_rows = [r["payload"] for r in selected if r["domain"] == "IDENTITY"]
    identities = {r["instrument_id"]:r for r in identity_rows}
    if len(identities) != len(identity_rows):
        issues.append({"reason":"REPLAY_IDENTITY_AMBIGUOUS"})
    pools = [r for r in selected if r["domain"] == "POOL" and r["payload"]["pool_id"] == pool_id]
    members = []
    if len(pools) != 1:
        issues.append({"reason":"REPLAY_POOL_UNKNOWN"})
    else:
        for instrument in pools[0]["payload"]["members"]:
            identity = identities.get(instrument)
            if (not identity or identity.get("status") == "UNKNOWN" or identity["listing_date"] > business_date or
                    identity.get("delisting_date") and business_date >= identity["delisting_date"]):
                issues.append({"instrument":instrument, "reason":"REPLAY_IDENTITY_UNKNOWN_OR_INACTIVE"})
            else:
                members.append(instrument)
    metrics, factor_results = [], []
    if not issues and not conflicts:
        from pfrt.indicators import calc
        from collections import defaultdict
        bars_by_instrument = defaultdict(list)
        for row in selected:
            if row["domain"] == "BAR" and row["payload"]["trade_date"] <= business_date:
                bars_by_instrument[row["payload"]["instrument_id"]].append(row["payload"])
        for instrument in sorted(members):
            bars = sorted(bars_by_instrument[instrument], key=lambda p: p["trade_date"])
            dates = [b["trade_date"] for b in bars]
            if len(set(dates)) != len(dates):
                issues.append({"instrument":instrument, "reason":"REPLAY_DUPLICATE_BAR"})
                continue
            identity = identities[instrument]
            if any(d < identity["listing_date"] or
                   identity.get("delisting_date") and d >= identity["delisting_date"] for d in dates):
                issues.append({"instrument":instrument, "reason":"REPLAY_BAR_OUTSIDE_LISTING"})
                continue
            if not bars:
                issues.append({"instrument":instrument, "reason":"REPLAY_BAR_MISSING"})
                continue
            closes = [float(b["close"]) for b in bars]
            metrics.append({"instrument":instrument, "last_date":dates[-1] if dates else None,
                "bar_count":len(bars), "averages":{f"ma{n}":calc("MA", closes, n)[-1] if closes else None
                                                     for n in (5,10,20)}})
    if not issues and not conflicts:
        from .evidence_research import parse_terms
        from .adjustment_research import research_factors
        terms = []
        for row in selected:
            if row["domain"] == "ACTION":
                terms.append(parse_terms(row["payload"]))
        for run in factor_runs:
            if run.get("as_of") != as_of or run.get("instrument") not in members:
                continue
            try:
                if run["basis_date"] > business_date:
                    raise ValueError("REPLAY_FUTURE_BASIS")
                chosen = [t for t in terms if t.fingerprint() in run["term_hashes"]]
                if len(chosen) != len(run["term_hashes"]):
                    raise ValueError("REPLAY_ACTION_HISTORY")
                for _, revision in run["previous_closes"].values():
                    proof = registry.verified(scope, "PRICE", revision)
                    details = proof["details"] if proof else {}
                    if (not details.get("source_id") or
                            authorized_sources.get(details["source_id"]) != details.get("source_version")):
                        raise ValueError("REPLAY_PRICE_AUTHORIZATION")
                result = research_factors(chosen, run["previous_closes"], scope=scope, registry=registry,
                    instrument=run["instrument"], basis_date=run["basis_date"], as_of=as_of, mode=run["mode"])
                factor_results.append({"run_id":run["run_id"], "result":result})
            except (ValueError, KeyError, TypeError):
                issues.append({"reason":"REPLAY_FACTOR_EVIDENCE", "run_id":run.get("run_id")})
    lineage = [{k:r[k] for k in ("domain","key","records","fingerprints")} for r in selected]
    blocked = bool(issues or conflicts)
    issues.sort(key=lambda x: repr(sorted(x.items())))
    report = {"rule_version":RULE, "scope_version":scope.version, "as_of":as_of,
              "business_date":business_date, "timezone":timezone, "pool_id":pool_id,
              "formula_version":formula_version, "members":sorted(members) if not blocked else [],
              "selected":[r for r in selected if r["domain"] in ("POOL", "CALENDAR")
                  or r["payload"].get("instrument_id") in members
                  or r["domain"] == "ACTION" and r["payload"].get("action", {}).get("instrument_id") in members] if not blocked else [], "lineage":lineage,
              "metrics":metrics if not blocked else [], "factor_results":factor_results if not blocked else [],
              "pit_risks": {"visibility": "PARTIALLY_VERIFIED" if not blocked else "UNKNOWN",
                "revision_history":"UNKNOWN", "historical_identity":"UNKNOWN",
                "pool_history":"UNKNOWN", "survivorship":"UNKNOWN",
                "financial_disclosures":"UNKNOWN", "corporate_actions":"UNKNOWN"},
              "conflicts":conflicts, "issues":issues, "strict_pit_allowed":False,
              "standard_allowed":False, "status":"BLOCKED" if issues or conflicts else "RESEARCH_ONLY"}
    return report | {"sha256":digest(report)}


def compare_replays(previous, current):
    """Compare versioned lineage without revealing blocked payloads."""
    for key in ("as_of", "business_date", "pool_id", "formula_version", "rule_version", "timezone"):
        if previous[key] != current[key]:
            raise ValueError("REPLAY_COMPARE_SCOPE")
    def index(report):
        return {(r["domain"], r["key"]): r["fingerprints"] for r in report["lineage"]}
    a, b = index(previous), index(current)
    return {"previous_sha256":previous["sha256"], "current_sha256":current["sha256"],
            "previous_status":previous["status"], "current_status":current["status"],
            "changes":[{"domain":k[0], "key":k[1], "previous":a.get(k), "current":b.get(k)}
                       for k in sorted(a.keys() | b.keys()) if a.get(k) != b.get(k)]}


def resolve_symbol(report, *, market, symbol, on):
    """Resolve a historical alias using only the replay's visible identities."""
    day(on)
    if report["status"] != "RESEARCH_ONLY":
        raise ValueError("REPLAY_BLOCKED")
    matches = set()
    for r in report["selected"]:
        if r["domain"] != "IDENTITY":
            continue
        p = r["payload"]
        if p["market_id"] != market or on < p["listing_date"] or (
                p.get("delisting_date") and on >= p["delisting_date"]):
            continue
        for alias in p.get("aliases", []):
            if (alias["symbol"] == symbol and alias["market_id"] == market
                    and alias["valid_from"] <= on and (not alias.get("valid_to") or on < alias["valid_to"])):
                matches.add(p["instrument_id"])
    if len(matches) != 1:
        raise ValueError("REPLAY_ALIAS_UNKNOWN_OR_AMBIGUOUS")
    return matches.pop()
