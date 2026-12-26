"""Reproducible research factors. Results are never Standard or PIT publication."""
from dataclasses import dataclass
from decimal import Decimal, localcontext
from .standard_model import CorporateAction, pit_select_actions
from .evidence_registry import timestamp
from .trust_registry import digest

METHOD = "theoretical-ex-price-v1"


@dataclass(frozen=True)
class Terms:
    action: CorporateAction
    source_version: str
    evidence_subject: str
    rights_price: Decimal | None = None
    combined: bool = False
    bonus_ratio: Decimal | None = None
    transfer_ratio: Decimal | None = None
    rights_ratio: Decimal | None = None

    def fingerprint(self):
        a = self.action
        return digest({"id": a.action_id, "instrument": a.instrument_id, "type": a.action_type,
                       "announced": a.announced_at, "record": a.record_date, "ex": a.ex_date,
                       "pay": a.pay_date, "effective": a.effective_date, "available": a.available_at,
                       "revision": a.revision, "source": a.provenance.source_id,
                       "source_version": self.source_version, "cash": str(a.cash_per_share),
                       "ratio": str(a.ratio), "currency": a.currency, "rights_price": str(self.rights_price),
                       "combined": self.combined, "bonus_ratio": str(self.bonus_ratio),
                       "transfer_ratio": str(self.transfer_ratio), "rights_ratio": str(self.rights_ratio)})


def ex_multiplier(terms, previous_close):
    """Ratio of theoretical ex price to previous close, per share."""
    a = terms.action
    p = Decimal(previous_close)
    if not p.is_finite() or p <= 0 or not a.ex_date:
        raise ValueError("FACTOR_INPUT")
    if a.action_type == "OTHER" and terms.combined:
        values = (a.cash_per_share, terms.bonus_ratio, terms.transfer_ratio, terms.rights_ratio)
        if any(v is not None and (not v.is_finite() or v < 0) for v in values):
            raise ValueError("FACTOR_COMBINED_TERMS")
        if not any(v is not None and v > 0 for v in values):
            raise ValueError("FACTOR_COMBINED_TERMS")
        rights = terms.rights_ratio or Decimal(0)
        if rights and (terms.rights_price is None or not terms.rights_price.is_finite() or terms.rights_price < 0):
            raise ValueError("FACTOR_RIGHTS_PRICE")
        numerator = p - (a.cash_per_share or 0) + rights * (terms.rights_price or 0)
        denominator = 1 + (terms.bonus_ratio or 0) + (terms.transfer_ratio or 0) + rights
    elif a.action_type == "CASH_DIVIDEND":
        numerator, denominator = p - a.cash_per_share, Decimal(1)
    elif a.action_type in ("BONUS", "CAPITALIZATION", "SPLIT", "REVERSE_SPLIT"):
        # Ratio is new shares per old share for splits, incremental shares for bonus.
        denominator = a.ratio if a.action_type in ("SPLIT", "REVERSE_SPLIT") else 1 + a.ratio
        numerator = p
    elif a.action_type == "RIGHTS_ISSUE":
        r = terms.rights_price
        if r is None or not r.is_finite() or r < 0:
            raise ValueError("FACTOR_RIGHTS_PRICE")
        numerator, denominator = p + r * a.ratio, 1 + a.ratio
    else:
        raise ValueError("FACTOR_UNSUPPORTED")
    if numerator <= 0 or denominator <= 0:
        raise ValueError("FACTOR_NONPOSITIVE")
    with localcontext() as ctx:
        ctx.prec = 34
        return numerator / denominator / p


def research_factors(terms, previous_closes, *, scope, registry, instrument, basis_date, as_of, mode):
    """Bind event revisions to evidence. previous_closes maps action ID to (price, revision ID)."""
    from .model import day
    day(basis_date)
    cutoff = timestamp(as_of)
    if mode not in ("RAW", "FORWARD", "BACKWARD", "BASIS"):
        raise ValueError("FACTOR_MODE")
    if mode == "RAW":
        return {"instrument": instrument, "scope_version": scope.version, "as_of": as_of, "method": METHOD, "mode": mode, "basis_date": basis_date, "events": [],
                "strict_pit_allowed": False}
    coverage = registry.verified(scope, "ACTION", instrument + ":coverage")
    if not coverage or coverage["details"].get("action_set_sha256") != digest(sorted(t.fingerprint() for t in terms)):
        raise ValueError("FACTOR_COVERAGE_EVIDENCE")
    if coverage["details"].get("as_of") != as_of or not coverage["details"].get("complete"):
        raise ValueError("FACTOR_COVERAGE_EVIDENCE")
    selected = pit_select_actions([t.action for t in terms], as_of=as_of)
    lookup = {(t.action.action_id, t.action.revision, t.action.provenance.source_id): t for t in terms}
    events, dates = [], set()
    for a in selected:
        if a.instrument_id != instrument:
            raise ValueError("FACTOR_INSTRUMENT")
        t = lookup[(a.action_id, a.revision, a.provenance.source_id)]
        proof = registry.verified(scope, "ACTION", t.evidence_subject)
        if not proof or proof["details"].get("action_sha256") != t.fingerprint():
            raise ValueError("FACTOR_ACTION_EVIDENCE")
        if not a.ex_date or a.ex_date in dates:
            raise ValueError("FACTOR_AMBIGUOUS_DATE")
        dates.add(a.ex_date)
        if a.action_id not in previous_closes:
            raise ValueError("FACTOR_PREVIOUS_CLOSE")
        price, revision = previous_closes[a.action_id]
        price_proof = registry.verified(scope, "PRICE", revision) if revision else None
        if not price_proof:
            raise ValueError("FACTOR_PRICE_REVISION")
        pd = price_proof["details"]
        if (pd.get("instrument") != instrument or pd.get("close") != str(price)
                or not pd.get("trade_date") or pd["trade_date"] >= a.ex_date
                or pd.get("previous_for_ex_date") != a.ex_date
                or not pd.get("available_at") or timestamp(pd["available_at"]) > cutoff):
            raise ValueError("FACTOR_PRICE_REVISION")
        events.append({"ex_date": a.ex_date, "effective_date": a.effective_date,
                       "action_id": a.action_id, "revision": a.revision,
                       "price_revision": revision, "evidence_id": proof["evidence_id"],
                       "price_multiplier": str(ex_multiplier(t, price)),
                       "volume_multiplier": None, "action_sha256": t.fingerprint()})
    events.sort(key=lambda e: e["ex_date"])
    return {"instrument": instrument, "scope_version": scope.version,
            "method": METHOD, "mode": mode, "basis_date": basis_date, "as_of": as_of,
            "events": events, "strict_pit_allowed": False}


def price_factor(report, trade_date):
    """Normalize the theoretical price chain to the selected basis date."""
    from .model import day
    day(trade_date)
    basis = report["basis_date"]
    if (report["mode"] == "FORWARD" and trade_date > basis or
            report["mode"] == "BACKWARD" and trade_date < basis):
        raise ValueError("FACTOR_BASIS_RANGE")
    with localcontext() as ctx:
        ctx.prec = 34
        result = Decimal(1)
        for event in report["events"]:
            d, multiplier = event["ex_date"], Decimal(event["price_multiplier"])
            if trade_date < d <= basis:
                result *= multiplier
            elif basis < d <= trade_date:
                result /= multiplier
        return result


def save_research_report(path, report):
    """Create a separate private, immutable research artifact outside the repository."""
    import os
    from .catalog import external_root
    from .trust_registry import canonical
    target = external_root(path)
    parent = target.parent.stat()
    if parent.st_uid != os.getuid() or parent.st_mode & 0o077:
        raise PermissionError("FACTOR_REPORT_DIRECTORY")
    payload = canonical({"report": report, "sha256": digest(report)})
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as output:
        output.write(payload)
    return digest(report)


def compare_factor_reports(left, right, trade_dates, tolerance=Decimal("0")):
    """Compare independently sourced reports only on the same calculation basis."""
    if not tolerance.is_finite() or tolerance < 0:
        raise ValueError("FACTOR_TOLERANCE")
    if not left.get("instrument") or any(left.get(k) != right.get(k) for k in ("instrument", "method", "basis_date", "mode")):
        raise ValueError("FACTOR_COMPARISON_SCOPE")
    result = []
    for date in trade_dates:
        a, b = price_factor(left, date), price_factor(right, date)
        result.append({"date": date, "left": str(a), "right": str(b),
                       "difference": str(abs(a - b)), "match": abs(a - b) <= tolerance})
    return result
