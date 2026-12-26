"""Read-only local research catalog. Every displayed record is bound to evidence."""
from decimal import Decimal
from .evidence_registry import Scope
from .trust_registry import digest
from .trading_calendar import calendars_from_data
from .standard_model import CorporateAction, DataProvenance
from .adjustment_research import Terms, research_factors
from .evidence_center import calendar_report


def parse_terms(row):
    data = dict(row["action"])
    data["provenance"] = DataProvenance(**data["provenance"])
    for key in ("cash_per_share", "ratio"):
        if data.get(key) is not None:
            data[key] = Decimal(data[key])
    return Terms(CorporateAction(**data), row["source_version"], row["evidence_subject"],
                 Decimal(row["rights_price"]) if row.get("rights_price") is not None else None,
                 bool(row.get("combined", False)),
                 *(Decimal(row[k]) if row.get(k) is not None else None
                   for k in ("bonus_ratio", "transfer_ratio", "rights_ratio")))


class ResearchCatalog:
    def __init__(self, registry, records=()):
        self.registry = registry
        self.records = tuple(records)

    def _records(self, scope, kind):
        for record in self.records:
            if Scope(**record["scope"]) != scope or record["kind"] != kind:
                continue
            proof = self.registry.verified(scope, kind, record["subject"])
            if proof and proof["details"].get("payload_sha256") == digest(record["payload"]):
                yield record["payload"]

    def view(self, scope, symbol=None):
        calendars, actions, factors = [], [], []
        for item in self._records(scope, "CALENDAR"):
            registry = calendars_from_data([item])
            for summary in registry.summaries():
                calendars.append(summary | {"status": "VERIFIED",
                    "states": {r["date"]: r["state"] for r in item["entries"]}})
        terms = []
        for item in self._records(scope, "ACTION"):
            if "action" not in item:
                continue
            t = parse_terms(item)
            terms.append(t)
            if symbol and t.action.instrument_id not in (symbol, symbol[2:]):
                continue
            a = t.action
            actions.append({"action_id": a.action_id, "instrument": a.instrument_id,
                            "type": a.action_type, "announcement": a.announced_at,
                            "record_date": a.record_date, "ex_date": a.ex_date,
                            "payment_date": a.pay_date, "effective_date": a.effective_date,
                            "source": a.provenance.source_id, "source_version": t.source_version,
                            "status": "VERIFIED"})
        # The run record binds the exact input list, basis, mode and cutoff.
        for run in self._records(scope, "PIT"):
            if "factor_run" not in run:
                continue
            r = run["factor_run"]
            if symbol and r["instrument"] not in (symbol, symbol[2:]):
                continue
            selected = [t for t in terms if t.fingerprint() in r["term_hashes"]]
            if len(selected) != len(r["term_hashes"]):
                continue
            result = research_factors(selected, r["previous_closes"], scope=scope, registry=self.registry,
                instrument=r["instrument"], basis_date=r["basis_date"], as_of=r["as_of"], mode=r["mode"])
            factors.append({"run_id": r["run_id"], "instrument": r["instrument"], "result": result})
        return {"calendars": calendars, "actions": actions, "factors": factors}

    def calendar_coverage(self, scope, rows, instrument, listed_from, listed_until=None):
        reports = []
        proof = self.registry.verified(scope, "SOURCE", instrument)
        identity = proof["details"].get("listing", {}) if proof else {}
        statuses = {}
        if identity.get("instrument") == instrument:
            listed_from = identity.get("listed_from") or listed_from
            listed_until = identity.get("listed_until") or listed_until
            statuses = identity.get("status_by_date", {})
        for item in self._records(scope, "CALENDAR"):
            if item["market"] != {"sh": "SSE", "sz": "SZSE", "bj": "BSE"}.get(instrument[:2]):
                continue
            cal = calendars_from_data([item]).get(item["calendar_id"], item["version"])
            report = calendar_report(cal, rows, instrument=instrument, listed_from=listed_from,
                                     listed_until=listed_until, status_by_date=statuses)
            if identity.get("instrument") == instrument and identity.get("listed_from"):
                report["listing_status"] = "VERIFIED"
            reports.append(report)
        return reports
