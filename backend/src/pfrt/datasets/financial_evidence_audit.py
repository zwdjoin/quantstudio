"""Read-only, bounded Raw observations and existing signed research assessments.

Raw structure and annual plans are diagnostics, never historical proof.
"""
from collections import Counter
from datetime import date
import math
import re
import struct

from .evidence_registry import Scope
from .official_calendar import get_notice, compare_observations
from .research_scope import evaluate
from .tdx_real import read_raw_symbol

MARKETS = {"sh":"XSHG", "sz":"XSHE", "bj":"XBSE"}


def float32_ulp(value):
    """Spacing to the next finite binary32 value, for diagnostic precision only."""
    if not math.isfinite(value):
        return None
    try:
        bits=struct.unpack("<I",struct.pack("<f",abs(value)))[0]
    except OverflowError:
        return None
    if bits>=0x7f800000:
        return None
    here=struct.unpack("<f",struct.pack("<I",bits))[0]
    neighbor=bits-1 if bits==0x7f7fffff else bits+1
    adjacent=struct.unpack("<f",struct.pack("<I",neighbor))[0]
    return abs(adjacent-here)


def raw_observations(rows, start, end):
    """Count structural issues in the requested interval without inferring units."""
    first = start.replace("-", "")
    last = end.replace("-", "")
    selected = [r for r in rows if first <= str(r["trade_date"]) <= last]
    dates, counts = set(), Counter()
    previous = None
    max_ulp = None
    for row in selected:
        encoded = str(row["trade_date"])
        try:
            if len(encoded) != 8:
                raise ValueError()
            d = date(int(encoded[:4]), int(encoded[4:6]), int(encoded[6:])).isoformat()
        except ValueError:
            counts["invalid_date"] += 1
            continue
        if d in dates:
            counts["duplicate_date"] += 1
        if previous is not None and d < previous:
            counts["out_of_order"] += 1
        previous = d
        dates.add(d)
        o,h,l,c = (row[k] for k in ("open_raw","high_raw","low_raw","close_raw"))
        if l <= 0 or not l <= min(o,c) <= max(o,c) <= h:
            counts["ohlc_range"] += 1
        amount = row["amount_raw"]
        if not math.isfinite(amount) or amount < 0:
            counts["amount_invalid"] += 1
        elif amount == 0 or row["volume_raw"] == 0:
            counts["zero_activity"] += 1
        if math.isfinite(amount):
            ulp=float32_ulp(amount)
            if ulp is not None:
                max_ulp=ulp if max_ulp is None else max(max_ulp,ulp)
            # Confirm representability as float32 only. This does not establish a unit.
            try:
                if struct.unpack("<f",struct.pack("<f",amount))[0] != amount:
                    counts["not_float32"] += 1
            except OverflowError:
                counts["not_float32"] += 1
        counts["quality_"+row["quality"]] += 1
    return dict(records_in_range=len(selected),first=min(dates) if dates else None,
                last=max(dates) if dates else None,max_amount_float32_ulp=max_ulp,
                completeness="NOT VERIFIED"), dict(counts), dates


def plan_comparison(exchange, start, end, dates):
    """Compare actual observations to published annual plans, never to inferred opens."""
    a,b = date.fromisoformat(start), date.fromisoformat(end)
    if a>b:
        raise ValueError("AUDIT_RANGE")
    counts = Counter()
    for year in range(a.year,b.year+1):
        left,right=max(a,date(year,1,1)),min(b,date(year,12,31))
        notice=get_notice(exchange,year)
        if notice is None:
            counts["CALENDAR_UNKNOWN"] += (right-left).days+1
            continue
        relevant={d for d in dates if left.isoformat()<=d<=right.isoformat()}
        for entry in compare_observations(notice,left.isoformat(),right.isoformat(),relevant):
            counts[entry["outcome"]] += 1
    return dict(status="CANDIDATE_PLAN_ONLY",outcomes=dict(counts),
                suspension_inferred=False,actual_calendar_verified=False)


def audit_scope(raw_root, version, symbol, start, end, *, registry=None, sources=None, catalog=None,
                pit=False, candidates=()):
    if not isinstance(symbol,str) or not re.fullmatch(r"(sh|sz|bj)[0-9]{6}",symbol):
        raise ValueError("AUDIT_SYMBOL")
    from .security_history import bounds
    first, after=bounds(start,end)
    if (after-first).days > 366:
        raise ValueError("AUDIT_RANGE")
    scope=Scope("TDX_LOCAL","raw",version)
    exchange=MARKETS[symbol[:2]]
    try:
        rows=read_raw_symbol(raw_root,version,symbol)
    except ValueError as exc:
        if str(exc)!="TDX_SYMBOL_NOT_IN_VERSION":
            raise
        rows=[]
    observed,counts,dates=raw_observations(rows,start,end)
    definition=dict(universe=dict(kind="CUSTOM",members=[dict(symbol=symbol,
        **{"from":start,"until":after.isoformat()})]),start=start,end=end,markets=[exchange],
        security_types=["EQUITY","ETF","FUND","INDEX","OTHER"],frequency="DAY",
        fields=["open","high","low","close","volume","turnover"],price_basis="RAW",
        pit=pit,decision_time="16:00:00" if pit else None,data_version=version,
        dependencies=dict(mode="BACKTEST",required=["actions","suspensions"],optional=[],conditional={}))
    # Raw observations do not contain normalized bar fingerprints. Therefore
    # signed BAR assertions cannot be accepted as bound to these observations.
    report=evaluate(definition,scope=scope,registry=registry,sources=sources,catalog=catalog,
                    observed={symbol+"|"+start+"|"+end:observed})
    result=report["results"][0]
    from .official_event_sources import candidate_view
    notices=candidate_view(candidates,exchange,symbol[2:],start,end)
    # An event-date bar is an observation, not evidence that an event occurred
    # or that the file belongs to this historical instrument.
    candidate_observations=[dict(event,raw_date_observed=event.get("effective_date") in dates)
                            for event in notices]
    fields={field:"NOT VERIFIED" for field in
            ("trade_date","open","high","low","close","volume","turnover","price_basis")}
    if result["dimensions"]["BAR"]["status"]=="PASS" and catalog is not None:
        from .security_history import evaluate_security_history
        events,coverages=catalog.security_history_evidence(scope)
        review=evaluate_security_history(instrument=symbol,exchange=exchange,version=version,
            start=start,end=end,fields=("open","high","low","close","volume","turnover"),
            price_basis="RAW",events=[e for e in events if e.get("instrument")==symbol],
            coverages=[c for c in coverages if c.get("instrument")==symbol],scope=scope,
            registry=registry,sources=sources or {},domains=["BAR"])
        fields.update(review["research_assessment"].get("field_status", {}))
    return dict(symbol=symbol,start=start,end=end,scope_version=version,
        observation=observed,structural_counts=counts,
        planned_calendar=plan_comparison(exchange,start,end,dates),
        notice_candidates=candidate_observations,
        eligibility=result["status"],dimensions=result["dimensions"],
        gaps=report["gaps"],warnings=report["warnings"],report_sha256=report["report_sha256"],
        field_semantics=fields,
        authorization="VERIFIED" if sources and "TDX_LOCAL" in sources else "NOT VERIFIED",
        pit_requested=pit,execution_allowed=False,standard_allowed=False)
