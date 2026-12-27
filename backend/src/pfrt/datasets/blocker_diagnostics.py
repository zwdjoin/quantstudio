"""Summarize bounded M2.2 audit results without granting research authority."""
from collections import Counter
from .trust_registry import digest

REMEDIATION = {
    "IDENTITY": ("EXTERNAL_EVIDENCE", "Obtain effective-dated exchange identity records."),
    "CALENDAR": ("EXTERNAL_EVIDENCE", "Verify actual exchange sessions and exceptional closures."),
    "BAR": ("EXTERNAL_EVIDENCE", "Bind independently verified field semantics to immutable bars."),
    "ACTION": ("EXTERNAL_EVIDENCE", "Verify complete applicable corporate action coverage."),
    "SUSPENSION": ("EXTERNAL_EVIDENCE", "Verify suspension and resumption coverage."),
    "AVAILABILITY": ("HISTORICAL_FACT", "Recover original publication and receipt logs."),
    "PIT_BINDINGS": ("HISTORICAL_FACT", "Recover decision-time evidence bindings and revisions."),
    "UNIVERSE": ("EXTERNAL_EVIDENCE", "Verify historical membership including delistings."),
    "AUTHORIZATION": ("USER_OR_PROVIDER", "Obtain independent evidence of permitted research use."),
    "RAW": ("LOCAL_CHECK", "Check the requested Raw version and date coverage."),
    "BAR_FINGERPRINT": ("LOCAL_CHECK", "Compare immutable normalized bar fingerprints."),
}


def checked_audit(report):
    """Reject corrupted or incompatible saved diagnostics before summarizing."""
    if not isinstance(report, dict) or report.get("classification") != "LOCAL_PRIVATE_DIAGNOSTIC":
        raise ValueError("DIAGNOSTIC_SCHEMA")
    if digest({k:v for k,v in report.items() if k != "output_sha256"}) != report.get("output_sha256"):
        raise ValueError("DIAGNOSTIC_INTEGRITY")
    results = report.get("results")
    if not isinstance(results,list) or not 1 <= len(results) <= 100:
        raise ValueError("DIAGNOSTIC_CASES")
    for r in results:
        if digest({k:v for k,v in r.items() if k != "audit_sha256"}) != r.get("audit_sha256"):
            raise ValueError("DIAGNOSTIC_INTEGRITY")
        if r.get("execution_allowed") or r.get("standard_allowed"):
            raise ValueError("DIAGNOSTIC_AUTHORITY")
    return results


def diagnose(report):
    """Rank investigation effort only; all source eligibility decisions are preserved."""
    cases = []
    shared = Counter()
    for n,r in enumerate(checked_audit(report),1):
        gaps = []
        for g in r["gaps"]:
            dep = g["dependency"]
            category, action = REMEDIATION.get(dep, ("EXTERNAL_EVIDENCE", "Review dependency evidence."))
            gaps.append(dict(dependency=dep,status=g["status"],reason=g["reason"],
                             start=g["start"],end=g["end"],evidence=g["evidence"],
                             remediation=category,action=action))
        shared.update(set(g["dependency"] for g in gaps))
        # Evidence candidates reduce investigation effort only. They never satisfy a gate.
        observed_notices = sum(bool(x.get("raw_date_observed")) for x in r["notice_candidates"])
        missing = r["planned_calendar"].get("outcomes",{}).get("UNEXPLAINED_MISSING",0)
        rank = (sum(g["remediation"]=="USER_OR_PROVIDER" for g in gaps),
                sum(g["remediation"]=="HISTORICAL_FACT" for g in gaps),
                len(gaps), -observed_notices, missing, n)
        cases.append(dict(case_id=f"S{n}",symbol=r["symbol"],start=r["start"],end=r["end"],
            data_version=r["scope_version"],audit_sha256=r["audit_sha256"],
            research_report_sha256=r["research_report_sha256"],
            eligibility=r["eligibility"],dimensions=r["dimensions"],fields=r["field_semantics"],
            records=r["observation"]["records_in_range"],structural_counts=r["structural_counts"],
            pit_requested=r["pit_requested"],decision_time=r["decision_time"],
            notice_candidates=r["notice_candidates"],warnings=r["warnings"],
            strategy_dependencies=["identity","calendar","bars","actions","suspensions"]
                + (["availability","historical_universe"] if r["pit_requested"] else []),
            notice_observations=observed_notices,planned_calendar=r["planned_calendar"],
            authorization=r["authorization"],gaps=gaps,rank=list(rank)))
    ranked = sorted(cases,key=lambda c:c["rank"])
    body=dict(rule_version="m23-diagnostics-v1",source_audit_sha256=report["output_sha256"],
              cases=cases,shared_blockers=dict(sorted(shared.items())),
              investigation_candidates=[c["case_id"] for c in ranked[:3]],
              ranking_basis="lexicographic authorization gaps, historical fact gaps, total gaps, "
                            "observed notice candidates, planned missing days, input order",
              execution_allowed=False,standard_allowed=False)
    return body|{"diagnostic_sha256":digest(body)}


def public_summary(result):
    """Strip symbols, dates, evidence IDs, hashes and source-specific values."""
    states = {"PASS", "FAIL", "BLOCKED", "UNKNOWN", "NOT VERIFIED", "VERIFIED"}
    domains = {"IDENTITY", "CALENDAR", "BAR", "ACTION", "SUSPENSION", "AVAILABILITY", "FACTOR"}
    fields = {"trade_date", "open", "high", "low", "close", "volume", "turnover", "price_basis"}
    state = lambda value: value if value in states else "UNKNOWN"
    cases=[]
    for c in result["cases"]:
        cases.append(dict(case_id=c["case_id"],eligibility=state(c["eligibility"]),
            dimension_status={k:state(v["status"]) for k,v in c["dimensions"].items() if k in domains},
            field_status={k:state(v) for k,v in c["fields"].items() if k in fields},
            authorization=state(c["authorization"]),
            blocker_counts=dict(Counter(g["remediation"] for g in c["gaps"])),
            blocker_types=sorted(set(g["dependency"] if g["dependency"] in REMEDIATION else "OTHER"
                                     for g in c["gaps"])),
            has_observed_notice_candidate=bool(c["notice_observations"])))
    return dict(rule_version=result["rule_version"],cases=cases,
                shared_blockers=dict(Counter(g["dependency"] if g["dependency"] in REMEDIATION else "OTHER"
                    for c in result["cases"] for g in {x["dependency"]:x for x in c["gaps"]}.values())),
                investigation_candidates=result["investigation_candidates"],
                execution_allowed=False,standard_allowed=False)
