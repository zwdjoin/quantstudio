"""In-memory canonical bar preview. No Center writes or publication authority."""
from decimal import Decimal
from dataclasses import asdict

from .pit_replay import ReplayRecord
from .standard_model import DailyBar, DataProvenance, Unit


def preview_bar(record, *, scope, registry, authorized_sources):
    r = record if isinstance(record, ReplayRecord) else ReplayRecord(**record)
    r.validate()
    if r.domain != "BAR" or r.quality != "VALID":
        raise ValueError("PREVIEW_BAR_REQUIRED")
    if authorized_sources.get(r.source_id) != r.source_version:
        raise PermissionError("PREVIEW_AUTHORIZATION")
    proofs = {}
    for kind in ("PIT", "FORMAT", "SEMANTICS", "CALENDAR"):
        proof = registry.verified(scope, kind, r.record_id)
        if not proof or proof["details"].get("record_sha256") != r.fingerprint():
            raise ValueError("PREVIEW_EVIDENCE_" + kind)
        proofs[kind] = proof
    details = proofs["SEMANTICS"]["details"]
    precision = details.get("price_precision")
    amount_precision = details.get("turnover_precision")
    if (details.get("units_verified") is not True or type(precision) is not int
            or type(amount_precision) is not int or not 0 <= precision <= 18
            or not 0 <= amount_precision <= 18 or proofs["FORMAT"]["details"].get("verified") is not True):
        raise ValueError("PREVIEW_SEMANTICS")
    p = r.payload
    prices = [Decimal(str(p[k])) for k in ("open","high","low","close")]
    turnover = Decimal(str(p["turnover"]))
    if any(max(0, -v.as_tuple().exponent) > precision for v in prices) or max(
            0, -turnover.as_tuple().exponent) > amount_precision:
        raise ValueError("PREVIEW_PRECISION")
    cal = proofs["CALENDAR"]["details"]
    if cal.get("trade_date") != p["trade_date"] or cal.get("is_trading_day") is not True or not cal.get("market"):
        raise ValueError("PREVIEW_CALENDAR")
    identity = registry.verified(scope, "SOURCE", p["instrument_id"])
    listing = identity["details"].get("listing", {}) if identity else {}
    if (not identity or identity["details"].get("source_id") not in authorized_sources
            or authorized_sources.get(identity["details"].get("source_id")) != identity["details"].get("source_version")
            or listing.get("instrument") != p["instrument_id"] or listing.get("market") != cal["market"]
            or not listing.get("listed_from") or p["trade_date"] < listing["listed_from"]
            or listing.get("listed_until") and p["trade_date"] >= listing["listed_until"]):
        raise ValueError("PREVIEW_IDENTITY")
    provenance = DataProvenance(r.source_id, r.record_id, r.source_version, "replay-record-v1",
                                "standard-preview-v1", r.ingested_at)
    bar = DailyBar(p["instrument_id"], p["trade_date"], *prices, Decimal(str(p["volume"])), turnover,
                   "CNY", Unit.verified("CNY", precision=precision), Unit.verified("SHARES"),
                   Unit.verified("CNY", precision=amount_precision), provenance)
    return {"classification":"RESEARCH_PREVIEW", "standard_allowed":False, "strict_pit_allowed":False,
            "bar":{k: str(v) for k,v in zip(("open","high","low","close","volume","turnover"),
                                              (*prices, bar.volume, turnover))} |
                  {"instrument_id":bar.instrument_id, "trade_date":bar.trading_date, "currency":bar.currency},
            "provenance":asdict(provenance), "record_sha256":r.fingerprint(),
            "evidence_ids":{k:v["evidence_id"] for k,v in proofs.items()},
            "identity_evidence_id":identity["evidence_id"]}
