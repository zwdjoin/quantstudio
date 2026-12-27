"""Scoped historical evidence review. Signed coverage is required for absence claims.

Intervals are half open. Requests use inclusive dates. The registry independently
verifies signatures, source artifacts and scope. Staged notices cannot grant
coverage or research execution rights.
"""
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
import re
from .model import day
from .evidence_registry import timestamp
from .trust_registry import digest

PROOFS = {"IDENTITY":"SOURCE", "CALENDAR":"CALENDAR", "ACTION":"ACTION",
          "SUSPENSION":"CALENDAR", "BAR":"SEMANTICS", "AVAILABILITY":"AVAILABILITY",
          "FACTOR":"PRICE"}
BASE = ("IDENTITY","CALENDAR","ACTION","SUSPENSION","BAR")
BAR_FIELDS = {"open","high","low","close","volume","turnover"}


def bounds(start, end):
    a,b=date.fromisoformat(day(start)),date.fromisoformat(day(end))
    if b==date.max or b<a or (b-a).days>36600:raise ValueError("HISTORY_RANGE")
    return a,b+timedelta(days=1)


def event_hash(event):
    return digest(event)


def _trusted(item, kind, hash_key, *, scope, registry, sources):
    if not registry or sources.get(item.get("source")) != item.get("source_version") or not item.get("source_version"):
        return False
    proof=registry.verified(scope,kind,item.get("evidence_subject",""))
    return bool(proof and proof["details"].get(hash_key)==digest(item))


def _interval(item):
    a=date.fromisoformat(day(item["start"]))
    b=date.fromisoformat(day(item["end"]))
    if b<=a:raise ValueError("HISTORY_INTERVAL")
    return a,b


def _covers(intervals, start, end):
    cursor=start
    for a,b in sorted(intervals):
        if b<=cursor:continue
        if a>cursor:return False
        cursor=max(cursor,b)
        if cursor>=end:return True
    return False


def _uncovered(intervals,start,end):
    cursor=start; missing=[]
    for a,b in sorted(intervals):
        a=max(a,start);b=min(b,end)
        if b<=cursor or a>=end:continue
        if a>cursor:missing.append((cursor,a))
        cursor=max(cursor,b)
    if cursor<end:missing.append((cursor,end))
    return [{"start":a.isoformat(),"end":(b-timedelta(days=1)).isoformat()} for a,b in missing]


def _payload_valid(domain, payload, start, end, fields, basis):
    if not isinstance(payload,dict):return False
    if domain=="IDENTITY":
        return bool(payload.get("instrument_id") and payload.get("symbol") and payload.get("name")
                    and payload.get("security_type") and payload.get("listing_date")
                    and day(payload["listing_date"])<=start.isoformat()
                    and (not payload.get("delisting_date") or day(payload["delisting_date"])>=end.isoformat()))
    if domain=="CALENDAR":
        return payload.get("state") in ("OPEN","CLOSED","HALF_DAY")
    if domain=="SUSPENSION":
        return payload.get("state")=="SUSPENDED" and bool(payload.get("reason"))
    if domain=="ACTION":
        typ=payload.get("type")
        if typ not in ("CASH_DIVIDEND","BONUS","CAPITALIZATION","RIGHTS_ISSUE","SPLIT","REVERSE_SPLIT","COMBINED"):
            return False
        ex=day(payload["ex_date"])
        terms=payload.get("terms")
        required={"CASH_DIVIDEND":("cash_per_share",),"BONUS":("ratio",),
                  "CAPITALIZATION":("ratio",),"RIGHTS_ISSUE":("ratio","subscription_price"),
                  "SPLIT":("ratio",),"REVERSE_SPLIT":("ratio",),"COMBINED":("components",)}[typ]
        if not isinstance(terms,dict) or not all(k in terms for k in required):return False
        if typ=="COMBINED":
            if not isinstance(terms["components"],list) or not terms["components"]:return False
            for component in terms["components"]:
                if not isinstance(component,dict) or component.get("type")=="COMBINED":return False
                if not _payload_valid("ACTION",dict(component,ex_date=ex,record_date=payload["record_date"]),
                                      start,end,fields,basis):return False
        else:
            for k in required:
                try:value=Decimal(str(terms[k]))
                except InvalidOperation:return False
                if not value.is_finite() or value<0 or (k=="ratio" and value==0):return False
        return (start.isoformat()<=ex<end.isoformat() and bool(payload.get("record_date"))
                and day(payload["record_date"])<=ex)
    if domain=="BAR":
        return (set(fields)<=set(payload.get("fields",[])) and payload.get("price_basis")==basis
                and bool(re.fullmatch(r"[0-9a-f]{64}",str(payload.get("data_fingerprint",""))))
                and payload.get("quality_status")=="VERIFIED"
                and isinstance(payload.get("quarantined_dates"),list))
    if domain=="AVAILABILITY":
        # A date or ingestion timestamp alone is insufficient.
        times=[payload.get(k) for k in ("published_at","received_at","available_at","ingested_at","decision_at")]
        if not all(times):return False
        p,r,a,i,decision=map(timestamp,times)
        # A single decision cannot attest an entire historical interval.
        return (end-start==timedelta(days=1) and payload["decision_at"][:10]==start.isoformat()
                and p<=r<=i<=a<=decision
                and (not payload.get("revised_at") or p<=timestamp(payload["revised_at"])<=a))
    if domain=="FACTOR":
        return bool(payload.get("method") and payload.get("basis_date") and payload.get("input_fingerprint")
                    and payload.get("result_fingerprint"))
    return False


def _research_review(scope,instrument,exchange,version,start,end,fields,basis,results,events,sources):
    """Adapt verified interval assertions to the existing research scope evaluator."""
    from .tdx_semantics import (EvidenceStatus as S, IdentityResolution, FieldEvidence,
                                evaluate_research_scope)
    from .standard_model import Instrument
    identity=IdentityResolution(S.UNKNOWN,None)
    claims=[]
    try:
        if results["IDENTITY"]["status"]=="PASS":
            candidates=[e for e in events if e["domain"]=="IDENTITY"]
            payload=candidates[0]["payload"]
            inst=Instrument(instrument_id=payload["instrument_id"],market_id=exchange,
                security_type=payload["security_type"],currency=payload["currency"],
                listing_date=payload["listing_date"],delisting_date=payload.get("delisting_date"),
                name=payload["name"])
            identity=IdentityResolution(S.VERIFIED,inst,tuple(e["evidence_subject"] for e in candidates))
        if results["BAR"]["status"]=="PASS":
            for e in events:
                if e["domain"]!="BAR":continue
                for field,semantics in e["payload"].get("semantics",{}).items():
                    claims.append(FieldEvidence(source_id="TDX_LOCAL",dataset_version=version,
                        instrument_id=instrument,field=field,status=S.VERIFIED,
                        evidence_ids=(e["evidence_subject"],),effective_from=e["start"],effective_to=e["end"],
                        **semantics))
        quarantined=[d for e in events if e["domain"]=="BAR" for d in e["payload"]["quarantined_dates"]]
        return evaluate_research_scope(source_id="TDX_LOCAL",dataset_version=version,instrument_id=instrument,
            start=start,end=end,required_fields=tuple(set(fields)|{"trade_date","price_basis"}),
            evidence=claims,identity=identity,
            calendar_status=S.VERIFIED if results["CALENDAR"]["status"]=="PASS" else S.UNKNOWN,
            source_status=S.VERIFIED if "TDX_LOCAL" in sources else S.UNKNOWN,
            authorization_status=S.VERIFIED if "TDX_LOCAL" in sources else S.UNKNOWN,price_basis=basis,
            quarantined_dates=quarantined)
    except (KeyError,IndexError,TypeError,ValueError,ArithmeticError):
        return {"status":"BLOCKED","blockers":[{"dimension":"research_evidence","status":"UNKNOWN"}]}


def evaluate_security_history(*, instrument, exchange, version, start, end, fields, price_basis,
                              events, coverages, scope, registry, sources, require_pit=False, domains=None):
    """Review signed evidence for exactly one instrument and data version.

    A PASS is a bounded evidence review. Execution and publication remain
    separately gated by existing admission and backtest contracts.
    """
    first,last=bounds(start,end)
    if (exchange not in ("XSHG","XSHE","XBSE") or not instrument or not version
            or scope is None or scope.version!=version):
        raise ValueError("HISTORY_SCOPE")
    fields=tuple(sorted(set(fields)))
    if not fields or not set(fields)<=BAR_FIELDS or price_basis not in ("RAW","FORWARD","BACKWARD"):
        raise ValueError("HISTORY_FIELDS")
    if domains is not None and not set(domains)<=set(PROOFS):
        raise ValueError("HISTORY_DOMAINS")
    required=[d for d in BASE if domains is None or d in set(domains)|{"IDENTITY","CALENDAR","BAR"}]
    if require_pit or domains and "AVAILABILITY" in domains:required.append("AVAILABILITY")
    if price_basis!="RAW" or domains and "FACTOR" in domains:required.append("FACTOR")
    if len(events)>100000 or len(coverages)>10000:raise ValueError("HISTORY_LIMIT")
    indexed={}
    for event in events:
        h=event_hash(event)
        if h in indexed:raise ValueError("HISTORY_DUPLICATE_EVENT")
        indexed[h]=event
    results={}; reviewed_events=[]
    for domain in required:
        intervals=[]; issues=[]; accepted=[]; event_intervals=[]; assertions=[]; source_refs=set()
        candidates=[c for c in coverages if c.get("domain")==domain and
                    (c.get("instrument"),c.get("exchange"),c.get("version"))==(instrument,exchange,version)]
        for c in candidates:
            try:
                a,b=_interval(c)
                if b<=first or a>=last:continue
                if not _trusted(c,PROOFS[domain],"coverage_sha256",scope=scope,registry=registry,sources=sources):
                    issues.append("COVERAGE_UNVERIFIED");continue
                if c.get("complete") is not True or not isinstance(c.get("event_hashes"),list):
                    issues.append("COVERAGE_INCOMPLETE");continue
                hashes=c["event_hashes"]
                if len(hashes)!=len(set(hashes)):issues.append("DUPLICATE_EVENT");continue
                matched=[indexed[h] for h in hashes if h in indexed]
                if len(matched)!=len(hashes):issues.append("EVENT_MISSING_OR_DUPLICATE");continue
                local=[]; valid=True
                for e in matched:
                    if (e.get("domain"),e.get("instrument"),e.get("exchange"),e.get("version"))!=(domain,instrument,exchange,version):
                        issues.append("EVENT_SCOPE");valid=False;continue
                    x,y=_interval(e)
                    if x<a or y>b or not _trusted(e,PROOFS[domain],"event_sha256",scope=scope,registry=registry,sources=sources):
                        issues.append("EVENT_UNVERIFIED");valid=False;continue
                    payload=e.get("payload")
                    if (domain=="BAR" and isinstance(payload,dict) and
                        (not set(fields)<=set(payload.get("fields",[])) or payload.get("price_basis")!=price_basis)):
                        issues.append("FIELD_OR_BASIS_NOT_VERIFIED");valid=False;continue
                    if (not e.get("event_id") or
                        (domain=="IDENTITY" and isinstance(payload,dict) and
                         payload.get("symbol") not in (instrument,instrument.removeprefix("sh").removeprefix("sz").removeprefix("bj"))) or
                        not _payload_valid(domain,payload,x,y,fields,price_basis)):
                        issues.append("EVENT_PAYLOAD");valid=False;continue
                    local.append((x,y,e))
                if domain in ("IDENTITY","CALENDAR","BAR","AVAILABILITY","FACTOR") and not _covers(
                        [(x,y) for x,y,_ in local],max(a,first),min(b,last)):
                    issues.append("EVENT_COVERAGE_GAP");valid=False
                if valid:
                    intervals.append((a,b));event_intervals.extend(local)
                    assertions.append((a,b,{event_hash(e):(x,y) for x,y,e in local}))
                    accepted.append(c["evidence_subject"])
                    source_refs.add((c["source"],c["source_version"]))
            except (ValueError,TypeError,KeyError,ArithmeticError):
                issues.append("EVIDENCE_INVALID")
        # Different signed assertions for the same effective interval are conflicts.
        assertions.sort(key=lambda v:(v[0],v[1]))
        comparisons=0
        for i,(a,b,items) in enumerate(assertions):
            for j in range(i+1,len(assertions)):
                x,y,other=assertions[j]
                if x>=b:break
                comparisons+=1
                if comparisons>100000:raise ValueError("HISTORY_CONFLICT_LIMIT")
                lo,hi=max(a,x),min(b,y)
                if lo>=hi:continue
                left={h for h,(s,t) in items.items() if s<hi and t>lo}
                right={h for h,(s,t) in other.items() if s<hi and t>lo}
                if left!=right:issues.append("CONFLICT")
        unique={event_hash(e):(a,b,e) for a,b,e in event_intervals}
        ordered=sorted(unique.values(),key=lambda v:(v[0],v[1]))
        comparisons=0
        for i,(a,b,e) in enumerate(ordered):
            for j in range(i+1,len(ordered)):
                x,y,f=ordered[j]
                if x>=b:break
                comparisons+=1
                if comparisons>100000:raise ValueError("HISTORY_CONFLICT_LIMIT")
                if max(a,x)>=min(b,y):continue
                if domain=="SUSPENSION" and e!=f:
                    issues.append("SUSPENSION_OVERLAP");continue
                if domain=="ACTION" and e.get("event_id")==f.get("event_id") and e["payload"]!=f["payload"]:
                    issues.append("CONFLICT");continue
                if e["payload"]==f["payload"]:continue
                if domain in ("IDENTITY","CALENDAR","BAR","AVAILABILITY","FACTOR"):
                    issues.append("CONFLICT")
                elif domain=="SUSPENSION":issues.append("SUSPENSION_OVERLAP")
                # Multiple distinct corporate actions may legitimately share a date.
        covered=_covers(intervals,first,last)
        if not covered:issues.append("RANGE_NOT_COVERED")
        status="FAIL" if any(x in issues for x in ("CONFLICT","SUSPENSION_OVERLAP","EVENT_SCOPE","EVENT_PAYLOAD")) else (
            "PASS" if covered and not issues else "NOT VERIFIED" if not accepted else "BLOCKED")
        results[domain]=dict(status=status,coverage=covered,evidence=sorted(set(accepted)),issues=sorted(set(issues)),
            uncovered=_uncovered(intervals,first,last),sources=[dict(source=s,version=v) for s,v in sorted(source_refs)])
        if status=="PASS":reviewed_events.extend(e for _,_,e in unique.values())
    status="FAIL" if any(r["status"]=="FAIL" for r in results.values()) else (
        "PASS" if all(r["status"]=="PASS" for r in results.values()) else "BLOCKED")
    report=dict(instrument=instrument,exchange=exchange,version=version,start=start,end=end,
                fields=list(fields),price_basis=price_basis,require_pit=require_pit,
                dimensions=results,status=status,backtest_execution_allowed=False,
                strict_pit_allowed=False,standard_allowed=False)
    report["research_assessment"]=_research_review(scope,instrument,exchange,version,start,end,fields,
        price_basis,results,reviewed_events,sources)
    return report|{"sha256":digest(report)}
