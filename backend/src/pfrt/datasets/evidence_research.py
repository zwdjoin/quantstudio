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

    def view(self, scope, symbol=None, authorized_sources=None):
        calendars, actions, factors = [], [], []
        authorized_sources = authorized_sources or {}
        for item in self._records(scope, "CALENDAR"):
            if item.get("source") not in authorized_sources:
                continue
            registry = calendars_from_data([item])
            for summary in registry.summaries():
                calendars.append(summary | {"status": "VERIFIED",
                    "states": {r["date"]: r["state"] for r in item["entries"]}})
        terms = []
        for item in self._records(scope, "ACTION"):
            if "action" not in item:
                continue
            t = parse_terms(item)
            if authorized_sources.get(t.action.provenance.source_id) != t.source_version:
                continue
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
            price_rights = True
            for _, revision in r["previous_closes"].values():
                proof = self.registry.verified(scope, "PRICE", revision)
                details = proof["details"] if proof else {}
                if (not details.get("source_id") or
                        authorized_sources.get(details["source_id"]) != details.get("source_version")):
                    price_rights = False
            if not price_rights:
                continue
            result = research_factors(selected, r["previous_closes"], scope=scope, registry=self.registry,
                instrument=r["instrument"], basis_date=r["basis_date"], as_of=r["as_of"], mode=r["mode"])
            factors.append({"run_id": r["run_id"], "instrument": r["instrument"], "result": result})
        return {"calendars": calendars, "actions": actions, "factors": factors}

    def admission_history(self, scope, symbol=None):
        history = []
        for payload in self._records(scope, "PIT"):
            decision = payload.get("admission_decision")
            if not isinstance(decision, dict) or decision.get("version") != scope.version:
                continue
            if symbol and decision.get("symbol") != symbol:
                continue
            body = {k:v for k,v in decision.items() if k != "decision_sha256"}
            if digest(body) == decision.get("decision_sha256") and decision.get("publication_allowed") is False:
                history.append(decision)
        return history

    def factor_runs(self, scope):
        return [item["factor_run"] for item in self._records(scope, "PIT") if "factor_run" in item]

    def backtest_run(self, scope, run_id):
        matches = [item["backtest_run"] for item in self._records(scope, "PIT")
                   if isinstance(item.get("backtest_run"), dict)
                   and item["backtest_run"].get("run_id") == run_id]
        if len(matches) != 1:
            raise ValueError("BACKTEST_RUN_UNKNOWN_OR_AMBIGUOUS")
        return matches[0]

    def replay_records(self, scope):
        return [r["payload"]["replay_record"] for r in self.records
                if Scope(**r["scope"]) == scope and r["kind"] == "PIT"
                and "replay_record" in r["payload"]]

    def security_history_evidence(self, scope):
        """Read independently reviewed history bundles from the existing registry."""
        events, coverages = [], []
        for item in self._records(scope, "PIT"):
            history = item.get("security_history")
            if not isinstance(history, dict):
                continue
            events.extend(history.get("events", []))
            coverages.extend(history.get("coverages", []))
        return events, coverages

    def calendar_coverage(self, scope, rows, instrument, listed_from, listed_until=None, authorized_sources=None):
        reports = []
        proof = self.registry.verified(scope, "SOURCE", instrument)
        identity = proof["details"].get("listing", {}) if proof else {}
        statuses = {}
        identity_verified = (identity.get("instrument") == instrument and proof["details"].get("source_id") in (authorized_sources or {})
                and (authorized_sources or {}).get(proof["details"]["source_id"]) == proof["details"].get("source_version"))
        if identity_verified:
            listed_from = identity.get("listed_from") or listed_from
            listed_until = identity.get("listed_until") or listed_until
            statuses = identity.get("status_by_date", {})
        for item in self._records(scope, "CALENDAR"):
            if item.get("source") not in (authorized_sources or {}):
                continue
            if item["market"] != {"sh": "SSE", "sz": "SZSE", "bj": "BSE"}.get(instrument[:2]):
                continue
            cal = calendars_from_data([item]).get(item["calendar_id"], item["version"])
            report = calendar_report(cal, rows, instrument=instrument, listed_from=listed_from,
                                     listed_until=listed_until, status_by_date=statuses)
            if identity_verified and identity.get("listed_from"):
                report["listing_status"] = "VERIFIED"
            reports.append(report)
        return reports
