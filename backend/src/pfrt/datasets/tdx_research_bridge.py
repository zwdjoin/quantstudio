"""Prepare TDX research candidates from an authorized immutable Raw partition.

This does not sign records, publish Standard data or infer historical availability.
The independent reviewer must separately attest each resulting replay record.
"""
from decimal import Decimal, ROUND_HALF_EVEN
import math

from .evidence_registry import Scope, timestamp
from .model import day
from .pit_replay import ReplayRecord
from .tdx_real import read_raw_symbol, FORMAT
from .trust_registry import digest


def prepare_candidate(*, root, raw_version, symbol, trade_date, instrument, scope,
                      registry, sources):
    raw_scope = Scope("TDX_LOCAL", "raw", raw_version)
    if not sources or any("TDX_LOCAL" not in sources.authorized_sources(s, use)
                         for s in (raw_scope, scope) for use in ("personal_local", "conversion")):
        raise PermissionError("TDX_CONVERSION_AUTHORIZATION")
    allowed = sources.authorized_sources(scope, "research_backtest")
    if "TDX_LOCAL" not in allowed:
        raise PermissionError("TDX_RESEARCH_AUTHORIZATION")
    day(trade_date)
    if scope.provider != "TDX_LOCAL" or scope.dataset != "experimental":
        raise PermissionError("TDX_SCOPE")
    subject = "tdx-map:" + symbol
    format_proof = registry.verified(scope, "FORMAT", subject)
    semantic_proof = registry.verified(scope, "SEMANTICS", subject)
    identity_proof = registry.verified(scope, "SOURCE", instrument)
    f = format_proof["details"] if format_proof else {}
    m = semantic_proof["details"] if semantic_proof else {}
    i = identity_proof["details"] if identity_proof else {}
    if (f.get("format") != FORMAT or f.get("verified") is not True or
            f.get("raw_version") != raw_version or f.get("symbol") != symbol or
            m.get("format_sha256") != digest(f) or m.get("units_verified") is not True or
            m.get("price_divisor") != "100" or m.get("volume_multiplier") != "1" or
            m.get("amount_multiplier") != "1" or m.get("turnover_rounding") != "HALF_EVEN" or
            (m.get("price_basis"), m.get("price_unit"), m.get("volume_unit"), m.get("turnover_unit"))
                != ("RAW", "CNY", "SHARES", "CNY") or
            type(m.get("price_precision")) is not int or not 0 <= m["price_precision"] <= 8 or
            type(m.get("turnover_precision")) is not int or not 0 <= m["turnover_precision"] <= 8):
        raise ValueError("TDX_MAPPING_EVIDENCE")
    listing = i.get("listing", {})
    if (i.get("source_id") != "TDX_LOCAL" or i.get("source_version") != allowed["TDX_LOCAL"] or
            listing.get("instrument") != instrument or listing.get("symbol") != symbol or
            not listing.get("listed_from") or trade_date < listing["listed_from"] or
            listing.get("listed_until") and trade_date >= listing["listed_until"]):
        raise ValueError("TDX_IDENTITY_EVIDENCE")
    # Raw access is deliberately after authorization and mapping review.
    rows = [r for r in read_raw_symbol(root, raw_version, symbol) if str(r["trade_date"]) == trade_date.replace("-", "")]
    if len(rows) != 1:
        raise ValueError("TDX_RAW_DATE_AMBIGUOUS")
    r = rows[0]
    if r.get("quality") not in ("VALID", "UNCHECKED_UNITS") or not math.isfinite(r["amount_raw"]):
        raise ValueError("TDX_RAW_QUALITY")
    availability = registry.verified(scope, "PIT", "tdx-availability:" + symbol + ":" + trade_date)
    a = availability["details"] if availability else {}
    if (a.get("raw_row_sha256") != digest(r) or a.get("raw_version") != raw_version or
            a.get("mapping_sha256") != digest(m) or a.get("revision") != 1):
        raise ValueError("TDX_AVAILABILITY_EVIDENCE")
    times = ("published_at", "first_available_at", "received_at", "ingested_at")
    if not all(isinstance(a.get(k), str) for k in times):
        raise ValueError("TDX_AVAILABILITY_UNKNOWN")
    for k in times:
        timestamp(a[k])
    quantum = Decimal(1).scaleb(-m["turnover_precision"])
    amount = Decimal.from_float(float(r["amount_raw"])).quantize(quantum, rounding=ROUND_HALF_EVEN)
    payload = {k: str(Decimal(r[k + "_raw"]) / 100) for k in ("open", "high", "low", "close")}
    price_quantum = Decimal(1).scaleb(-m["price_precision"])
    if any(Decimal(payload[k]) != Decimal(payload[k]).quantize(price_quantum)
           for k in ("open", "high", "low", "close")):
        raise ValueError("TDX_PRICE_PRECISION")
    payload.update(instrument_id=instrument, trade_date=trade_date, volume=str(r["volume_raw"]),
        turnover=str(amount), price_basis="RAW", price_unit="CNY", volume_unit="SHARES",
        turnover_unit="CNY", raw_lineage={"version":raw_version, "symbol":symbol,
        "row_sha256":digest(r), "format_sha256":digest(f), "semantics_sha256":digest(m)})
    key = instrument + ":" + trade_date
    candidate = ReplayRecord(record_id="BAR:" + key, domain="BAR", logical_key=key,
        source_id="TDX_LOCAL", source_version=allowed["TDX_LOCAL"], revision=1,
        **{k:a[k] for k in times}, revised_at=None, effective_from=trade_date,
        effective_until=None, quality="VALID", payload=payload)
    candidate.validate()
    return candidate


def main():
    import argparse
    import json
    import os
    from dataclasses import asdict
    from pathlib import Path
    from .evidence_registry import load_local_evidence

    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("raw-root", "raw-version", "symbol", "date", "instrument", "version",
                 "evidence-bundle", "trust-policy", "evidence-root", "output"):
        parser.add_argument("--" + name, required=True)
    a = parser.parse_args()
    scope = Scope("TDX_LOCAL", "experimental", a.version)
    registry, sources, _ = load_local_evidence(a.evidence_bundle, a.trust_policy, a.evidence_root)
    if "TDX_LOCAL" not in sources.authorized_sources(scope, "persistence"):
        raise SystemExit("TDX_PERSISTENCE_AUTHORIZATION")
    out = Path(a.output).absolute()
    repo = Path(__file__).resolve().parents[4]
    if out.resolve().is_relative_to(repo) or out.is_symlink():
        raise SystemExit("OUTPUT_MUST_BE_PRIVATE")
    parent = out.parent.stat()
    if parent.st_uid != os.getuid() or parent.st_mode & 0o077:
        raise SystemExit("OUTPUT_DIRECTORY_NOT_PRIVATE")
    candidate = prepare_candidate(root=a.raw_root, raw_version=a.raw_version, symbol=a.symbol,
        trade_date=a.date, instrument=a.instrument, scope=scope, registry=registry, sources=sources)
    fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(asdict(candidate), stream, ensure_ascii=False, allow_nan=False)
    print("UNSIGNED_RESEARCH_CANDIDATE_WRITTEN")


if __name__ == "__main__":
    main()
