"""Versioned, bounded research eligibility. No execution or publication authority."""
from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
import json
import os
import re
import stat
import tempfile

from .evidence_registry import timestamp
from .model import day
from .security_history import bounds, evaluate_security_history, BAR_FIELDS, PROOFS
from .trust_registry import canonical, digest, _private_path

RULES = "research-scope-v1"
DOMAINS = {"identity":"IDENTITY","calendar":"CALENDAR","bars":"BAR",
           "actions":"ACTION","suspensions":"SUSPENSION","availability":"AVAILABILITY",
           "factors":"FACTOR"}
CONDITIONS = {"adjusted", "pit", "historical_universe", "trading"}
FIELD_DEPENDENCIES = {"ohlc":{"open","high","low","close"},"volume":{"volume"},"turnover":{"turnover"}}
SYMBOL = re.compile(r"(sh|sz|bj)[0-9]{6}")
GAP_SOURCES = {
    "IDENTITY":"交易所上市、简称变更及退市公告",
    "CALENDAR":"交易所历史交易日历及临时休市公告",
    "BAR":"授权行情版本、字段语义及质量审计",
    "ACTION":"发行人权益分派及配股实施公告",
    "SUSPENSION":"交易所停复牌公告及修订",
    "AVAILABILITY":"历史发布、接收与决策日志",
    "FACTOR":"独立复权因子及输入价格版本",
    "UNIVERSE":"历史成分及退市证券的独立归档",
    "INDEX_CONSTITUENTS":"指数编制机构历史成分归档",
    "AUTHORIZATION":"当前数据用途授权证据",
}


def universe_definition(value):
    """Membership intervals are half open. Historical claims need separate proof."""
    if not isinstance(value,dict) or not {"kind","members"}<=set(value) or set(value)-{"kind","members","index_id"}:
        raise ValueError("UNIVERSE_SCHEMA")
    kind=value["kind"]; members=value["members"]
    if kind not in ("CURRENT","CUSTOM","HISTORICAL","HISTORICAL_WITH_DELISTED","HISTORICAL_INDEX"):
        raise ValueError("UNIVERSE_KIND")
    index_id=value.get("index_id")
    if kind=="HISTORICAL_INDEX":
        if not isinstance(index_id,str) or not SYMBOL.fullmatch(index_id):raise ValueError("UNIVERSE_INDEX")
    elif index_id is not None:raise ValueError("UNIVERSE_INDEX")
    if not isinstance(members,list) or not 1<=len(members)<=500:
        raise ValueError("UNIVERSE_SIZE")
    normalized=[]
    for member in members:
        if not isinstance(member,dict) or set(member)!={"symbol","from","until"}:
            raise ValueError("UNIVERSE_MEMBER")
        symbol=member["symbol"];a=day(member["from"]);b=day(member["until"])
        if not isinstance(symbol,str) or not SYMBOL.fullmatch(symbol) or a>=b:
            raise ValueError("UNIVERSE_MEMBER")
        normalized.append(dict(symbol=symbol,**{"from":a,"until":b}))
    normalized.sort(key=lambda x:(x["symbol"],x["from"],x["until"]))
    for prev,cur in zip(normalized,normalized[1:]):
        if prev["symbol"]==cur["symbol"] and prev["until"]>cur["from"]:
            raise ValueError("UNIVERSE_OVERLAP")
    body=dict(kind=kind,members=normalized)
    if index_id:body["index_id"]=index_id
    return body|{"version":digest(body)}


def dependencies(value, *, basis, pit, universe_kind):
    if not isinstance(value,dict) or not {"required","optional","conditional"}<=set(value) or set(value)-{"required","optional","conditional","mode"}:
        raise ValueError("DEPENDENCY_SCHEMA")
    required=value["required"];optional=value["optional"];conditional=value["conditional"]
    mode=value.get("mode","ANALYSIS")
    if mode not in ("ANALYSIS","BACKTEST"):raise ValueError("DEPENDENCY_MODE")
    if not isinstance(required,list) or not isinstance(optional,list) or not isinstance(conditional,dict):
        raise ValueError("DEPENDENCY_SCHEMA")
    valid=lambda d:isinstance(d,str) and re.fullmatch("[a-z][a-z0-9_]{0,47}",d) is not None
    if (any(not valid(d) for d in required+optional)
            or any(k not in CONDITIONS or not isinstance(v,list) or
                   any(not valid(d) for d in v)
                   for k,v in conditional.items())):
        raise ValueError("DEPENDENCY_NAME")
    if set(required)&set(optional) or len(set(required))!=len(required) or len(set(optional))!=len(optional):
        raise ValueError("DEPENDENCY_DUPLICATE")
    active={"identity","calendar","bars"}|set(required)
    flags=dict(adjusted=basis!="RAW",pit=pit,historical_universe=universe_kind.startswith("HISTORICAL"),
               trading=mode=="BACKTEST")
    for condition,items in conditional.items():
        if flags[condition]:active.update(items)
    if basis!="RAW":active.update(("actions","factors"))
    if pit:active.add("availability")
    if mode=="BACKTEST":active.add("suspensions")
    normalized=dict(mode=mode,required=sorted(required),optional=sorted(optional),
                    conditional={k:sorted(set(v)) for k,v in sorted(conditional.items())})
    return dict(declaration=normalized,version=digest(normalized),required=sorted(active),
                fields=sorted({f for d in active for f in FIELD_DEPENDENCIES.get(d,())}),
                optional=sorted(set(optional)-active),
                inactive_conditions=sorted(k for k in conditional if not flags[k]))


def scope_definition(value):
    keys={"universe","start","end","markets","security_types","frequency","fields","price_basis","pit",
          "data_version","dependencies"}
    if not isinstance(value,dict) or not keys<=set(value) or set(value)-keys-{"decision_time"}:
        raise ValueError("RESEARCH_SCOPE_SCHEMA")
    first,last=bounds(value["start"],value["end"])
    if (value["frequency"]!="DAY" or value["price_basis"] not in ("RAW","FORWARD","BACKWARD")
            or type(value["pit"]) is not bool or not isinstance(value["data_version"],str)
            or not re.fullmatch("[a-f0-9]{64}",value["data_version"])):
        raise ValueError("RESEARCH_SCOPE_CONFIG")
    for key,allowed in (("markets",{"XSHG","XSHE","XBSE"}),
                        ("security_types",{"EQUITY","ETF","FUND","INDEX","OTHER"})):
        v=value[key]
        if not isinstance(v,list) or not v or not all(isinstance(x,str) and x in allowed for x in v):
            raise ValueError("RESEARCH_SCOPE_FILTER")
    fields=value["fields"]
    if not isinstance(fields,list) or not fields or not all(isinstance(f,str) and f in BAR_FIELDS for f in fields):
        raise ValueError("RESEARCH_SCOPE_FIELDS")
    universe=universe_definition(value["universe"])
    decision_time=value.get("decision_time")
    if decision_time is not None:
        try:
            if not isinstance(decision_time,str) or not re.fullmatch(r"\d{2}:\d{2}:\d{2}",decision_time):
                raise ValueError()
            time.fromisoformat(decision_time)
        except (TypeError,ValueError):raise ValueError("RESEARCH_DECISION_TIME") from None
    deps=dependencies(value["dependencies"],basis=value["price_basis"],pit=value["pit"],universe_kind=universe["kind"])
    body={k:value[k] for k in keys-{"universe","dependencies","fields","markets","security_types"}}
    body.update(universe=universe,dependencies=deps["declaration"],decision_time=decision_time,fields=sorted(set(fields)),
                markets=sorted(set(value["markets"])),security_types=sorted(set(value["security_types"])))
    return body|{"version":digest(body)},deps


def _universe_proof(universe, scope, registry, sources, catalog, start, end, pit=False):
    """A historical pool must be signed independently, including its coverage claim."""
    subject="research-universe:"+universe["version"]
    proof=registry.verified(scope,"PIT",subject) if registry else None
    d=proof["details"] if proof else {}
    try:
        day(d.get("coverage_from"));day(d.get("coverage_until"))
        if pit:
            times=d["membership_times"]
            for member in universe["members"]:
                t=times[digest(member)]
                published,received,available=map(timestamp,(t["published_at"],t["received_at"],t["available_at"]))
                local_start=datetime.fromisoformat(member["from"]).replace(tzinfo=ZoneInfo("Asia/Shanghai"))
                if not published<=received<=available<=local_start:return False
                if t.get("revised_at") and not published<=timestamp(t["revised_at"])<=available:return False
    except (ValueError,KeyError,TypeError):return False
    return bool(d.get("universe_sha256")==universe["version"] and
        sources.get(d.get("source_id"))==d.get("source_version") and d.get("source_version") and
        d.get("historical_membership_verified") is True and d.get("complete") is True and
        isinstance(d.get("coverage_from"),str) and isinstance(d.get("coverage_until"),str) and
        d["coverage_from"]<=start and d["coverage_until"]>end and
        (universe["kind"]!="HISTORICAL_INDEX" or d.get("index_id")==universe["index_id"] and
         d.get("index_membership_verified") is True) and
        (not pit or d.get("pit_membership_verified") is True and d.get("includes_delisted") is True) and
        (universe["kind"]!="HISTORICAL_WITH_DELISTED" or d.get("includes_delisted") is True)
        and catalog is not None and any(p.get("research_universe")==universe["version"]
            for p in catalog._records(scope,"PIT")))


def observe_experimental(value, store, catalog, scope):
    """Collect bounded observations and verify fingerprints against stored bar payloads."""
    from datetime import date,timedelta
    definition,_=scope_definition(value)
    events,coverages=catalog.security_history_evidence(scope) if catalog else ([],[])
    symbols={m["symbol"] for m in definition["universe"]["members"]}
    hashes={h for c in coverages if c.get("domain")=="BAR" and c.get("version")==scope.version
            and c.get("instrument") in symbols for h in c.get("event_hashes",[])}
    bars=[e for e in events if e.get("domain")=="BAR" and e.get("version")==scope.version
          and e.get("instrument") in symbols and digest(e) in hashes]
    if len(bars)>2000:raise ValueError("RESEARCH_EVIDENCE_LIMIT")
    fingerprints={}
    for e in bars:
        a=e["start"]; b=(date.fromisoformat(day(e["end"]))-timedelta(days=1)).isoformat()
        bounds(a,b)
        key=e["instrument"]+"|"+a+"|"+b
        if key not in fingerprints:
            fingerprints[key]=store.observe(scope.version,e["instrument"],a,b,True)["sha256"]
    result={}
    for m in definition["universe"]["members"]:
        a=max(definition["start"],m["from"])
        b=min(definition["end"],(date.fromisoformat(m["until"])-timedelta(days=1)).isoformat())
        if a>b:continue
        item=store.observe(scope.version,m["symbol"],a,b)
        item["bar_fingerprints"]={}
        for e in bars:
            if e["instrument"]!=m["symbol"]:continue
            last=(date.fromisoformat(e["end"])-timedelta(days=1)).isoformat()
            key=e["instrument"]+"|"+e["start"]+"|"+last
            item["bar_fingerprints"][e["start"]+"|"+e["end"]]=fingerprints[key]
        result[m["symbol"]+"|"+a+"|"+b]=item
    return result


def _pit_bindings(dimensions, events, coverages, symbol, version, decision_time, start, end):
    """Bind each daily decision to the exact evidence versions visible at that time."""
    if not decision_time or dimensions.get("AVAILABILITY",{}).get("status")!="PASS":return False
    accepted={d:set(r["evidence"]) for d,r in dimensions.items()}
    scoped=[c for c in coverages if c.get("instrument")==symbol and c.get("version")==version
            and c.get("evidence_subject") in accepted.get(c.get("domain"),set())]
    availability={h for c in scoped if c["domain"]=="AVAILABILITY" for h in c["event_hashes"]}
    selected=[e for e in events if e.get("domain")=="AVAILABILITY" and digest(e) in availability]
    checked=False
    for e in selected:
        on=e["start"]
        if not start<=on<=end:continue
        checked=True
        decision=timestamp(e["payload"]["decision_at"]).astimezone(ZoneInfo("Asia/Shanghai"))
        if decision.date().isoformat()!=on or decision.strftime("%H:%M:%S")!=decision_time:return False
        # Daily OHLC cannot be visible before its session closes. Require an
        # independently evidenced close and exclude future bars in bound coverage.
        from datetime import date,timedelta
        tomorrow=(date.fromisoformat(on)+timedelta(days=1)).isoformat()
        calendar_hashes={h for c in scoped if c["domain"]=="CALENDAR" and c["start"]<=on<c["end"]
                         for h in c["event_hashes"]}
        sessions=[x for x in events if x.get("domain")=="CALENDAR" and digest(x) in calendar_hashes
                  and x["start"]<=on<x["end"]]
        if len(sessions)!=1:return False
        try:
            close=timestamp(sessions[0]["payload"]["session_close_at"]).astimezone(ZoneInfo("Asia/Shanghai"))
            if (close.date().isoformat()!=on or close>decision or
                timestamp(e["payload"]["published_at"])<close):return False
        except (KeyError,ValueError,TypeError):return False
        bindings=e["payload"].get("coverage_bindings",{})
        if not isinstance(bindings,dict):return False
        for domain in dimensions:
            if domain=="AVAILABILITY":continue
            covering=[c for c in scoped if c["domain"]==domain and c["start"]<=on<c["end"]]
            # Completeness assertions extending into the future cannot establish
            # what was known at this decision, even if their values match today.
            if any(c["end"]>tomorrow for c in covering):return False
            expected={digest(c) for c in covering}
            supplied=bindings.get(domain)
            if not expected or not isinstance(supplied,list) or not all(isinstance(x,str) for x in supplied) or set(supplied)!=expected:return False
    return checked


def evaluate(value, *, scope, registry=None, sources=None, catalog=None, observed=None):
    """Evaluate evidence, never grant execution. observed is a read-only Raw/manifest diagnostic."""
    definition,deps=scope_definition(value)
    if scope.version!=definition["data_version"]:raise ValueError("RESEARCH_VERSION_SCOPE")
    sources=sources or {}; observed=observed or {}
    universe=definition["universe"]
    required_fields=sorted(set(definition["fields"])|set(deps["fields"]))
    historical=universe["kind"].startswith("HISTORICAL")
    pool_verified=_universe_proof(universe,scope,registry,sources,catalog,definition["start"],
                                  definition["end"],definition["pit"]) if historical else False
    events,coverages=catalog.security_history_evidence(scope) if catalog else ([],[])
    results=[];gaps=[]; evidence_versions={}
    pool_proof=registry.verified(scope,"PIT","research-universe:"+universe["version"]) if historical and registry else None
    universe_evidence=dict(status="VERIFIED" if pool_verified else "NOT VERIFIED",
        subject=pool_proof["subject"] if pool_verified else None,
        source=pool_proof["details"].get("source_id") if pool_verified else None,
        proof_sha256=digest(pool_proof) if pool_verified else None)
    evidence_versions["UNIVERSE"]=digest(universe_evidence)
    symbols={m["symbol"] for m in universe["members"]}
    for domain in PROOFS:
        relevant=[x for x in events+coverages if x.get("domain")==domain and x.get("version")==scope.version
                  and x.get("instrument") in symbols and x.get("start","")<=definition["end"]
                  and x.get("end","")>definition["start"]]
        proofs=[]
        if registry:
            for item in relevant:
                kind=PROOFS[domain]
                proof=registry.verified(scope,kind,item.get("evidence_subject",""))
                if proof:proofs.append(digest(proof))
        evidence_versions[domain]=digest(dict(items=sorted(digest(x) for x in relevant),proofs=sorted(set(proofs))))
    excluded=[]
    for member in universe["members"]:
        symbol=member["symbol"]; exchange={"sh":"XSHG","sz":"XSHE","bj":"XBSE"}[symbol[:2]]
        if exchange not in definition["markets"]:
            excluded.append(dict(symbol=symbol,reason="MARKET_FILTER"));continue
        a=max(definition["start"],member["from"])
        # Convert the half-open membership end into the inclusive request end.
        from datetime import date,timedelta
        b=min(definition["end"],(date.fromisoformat(member["until"])-timedelta(days=1)).isoformat())
        if a>b:
            excluded.append(dict(symbol=symbol,reason="OUTSIDE_DATE_RANGE"));continue
        domains=[DOMAINS[d] for d in deps["required"] if d in DOMAINS]
        review=evaluate_security_history(instrument=symbol,exchange=exchange,version=scope.version,
            start=a,end=b,fields=required_fields,price_basis=definition["price_basis"],
            events=[e for e in events if e.get("instrument")==symbol],
            coverages=[c for c in coverages if c.get("instrument")==symbol],
            scope=scope,registry=registry,sources=sources,require_pit=definition["pit"],domains=domains)
        dimensions=review["dimensions"]
        local=[]
        def gap(dependency,status,reason,needed,evidence=(),interval=None):
            task=dict(symbol=symbol,start=interval["start"] if interval else a,end=interval["end"] if interval else b,dependency=dependency,status=status,reason=reason,
                      needed=needed,evidence=list(evidence),state="OPEN",
                      suggested_source=GAP_SOURCES.get(dependency,"对应依赖的授权证据及独立验证器"))
            task["gap_id"]=digest(task)
            local.append(task)
        for domain,r in dimensions.items():
            if r["status"]!="PASS":
                reason=("CONFLICT" if any(i in r["issues"] for i in ("CONFLICT","SUSPENSION_OVERLAP"))
                        else "INVALID_EVIDENCE" if r["status"]=="FAIL" else "EVIDENCE_INSUFFICIENT")
                needed={"IDENTITY":"Historical identity and effective intervals",
                    "CALENDAR":"Official market calendar coverage","BAR":"Verified field semantics and quality",
                    "ACTION":"Complete corporate action coverage","SUSPENSION":"Suspension and resumption coverage",
                    "AVAILABILITY":"Per-day publication, receipt and decision evidence",
                    "FACTOR":"Independently verified adjustment factors"}[domain]
                for interval in r["uncovered"] or [None]:
                    gap(domain,r["status"],reason,needed,r["evidence"],interval)
        if review["research_assessment"]["status"]!="ELIGIBLE_FOR_REVIEW" and all(
                dimensions[d]["status"]=="PASS" for d in ("IDENTITY","CALENDAR","BAR")):
            gap("RESEARCH_FIELDS","BLOCKED","FIELD_OR_AUTHORIZATION","Verified field claims and research authorization")
        if (historical and not pool_verified) or ((definition["pit"] or "universe" in deps["required"]) and not historical):
            gap("UNIVERSE","NOT VERIFIED","HISTORICAL_MEMBERSHIP","Signed historical membership and delisting coverage")
        if definition["pit"]:
            if not definition["decision_time"]:
                gap("PIT_DECISION_TIME","UNKNOWN","DECISION_TIME_MISSING","Strategy decision time in Asia/Shanghai")
            elif not _pit_bindings(dimensions,events,coverages,symbol,scope.version,definition["decision_time"],a,b):
                gap("PIT_BINDINGS","NOT VERIFIED","PIT_VISIBILITY_UNPROVEN",
                    "Daily decision time and exact visible evidence coverage bindings")
        if "index_constituents" in deps["required"] and not (universe["kind"]=="HISTORICAL_INDEX" and pool_verified):
            gap("INDEX_CONSTITUENTS","NOT VERIFIED","HISTORICAL_MEMBERSHIP","Signed index constituent history")
        for dependency in sorted(set(deps["required"])-set(DOMAINS)-set(FIELD_DEPENDENCIES)-{"universe","index_constituents"}):
            gap(dependency,"NOT VERIFIED","UNSUPPORTED_DEPENDENCY","Verified provider and evaluator for this dependency")
        if "TDX_LOCAL" not in sources:
            gap("AUTHORIZATION","BLOCKED","AUTHORIZATION_UNKNOWN","Current research_backtest authorization")
        observation=observed.get(symbol+"|"+a+"|"+b)
        if observation is None or not observation.get("records_in_range"):
            gap("RAW","BLOCKED","DATA_MISSING","Raw records for the requested interval")
        elif dimensions["BAR"]["status"]=="PASS":
            referenced={h for c in coverages if c.get("domain")=="BAR" and c.get("instrument")==symbol
                        and c.get("version")==scope.version for h in c.get("event_hashes",[])}
            for event in events:
                if (event.get("domain")!="BAR" or event.get("instrument")!=symbol or
                    event.get("version")!=scope.version or digest(event) not in referenced):continue
                key=event["start"]+"|"+event["end"]
                if observation.get("bar_fingerprints",{}).get(key)!=event["payload"].get("data_fingerprint"):
                    gap("BAR_FINGERPRINT","BLOCKED","DATA_FINGERPRINT_MISMATCH",
                        "Matching immutable data snapshot fingerprint",interval=dict(start=a,end=b))
        # Type filters must be supported by signed identity, never by filename.
        if dimensions["IDENTITY"]["status"]=="PASS":
            types={e["payload"].get("security_type") for e in events if e.get("domain")=="IDENTITY"
                   and e.get("instrument")==symbol and e.get("version")==scope.version}
            if not types or not types<=set(definition["security_types"]):
                gap("SECURITY_TYPE","FAIL","TYPE_MISMATCH","Verified matching security type")
        status="FAIL" if any(g["status"]=="FAIL" for g in local) else "BLOCKED" if local else "PASS"
        results.append(dict(symbol=symbol,exchange=exchange,start=a,end=b,status=status,
                            dimensions=dimensions,observation=observation,gap_ids=[g["gap_id"] for g in local]))
        gaps.extend(local)
    if not results:raise ValueError("RESEARCH_EMPTY_SCOPE")
    status="FAIL" if any(r["status"]=="FAIL" for r in results) else (
        "PASS" if all(r["status"]=="PASS" for r in results) else "BLOCKED")
    warnings=[]
    if not historical:warnings.append("CURRENT_OR_CUSTOM_UNIVERSE_SURVIVORSHIP_RISK")
    if historical and not pool_verified:warnings.append("HISTORICAL_UNIVERSE_NOT_VERIFIED")
    if universe["kind"]=="HISTORICAL":warnings.append("DELISTED_COVERAGE_REQUIRES_SEPARATE_EVIDENCE")
    if not definition["pit"]:warnings.append("NON_PIT_RESEARCH")
    report=dict(rule_version=RULES,definition=definition,dependencies=deps,evidence_versions=evidence_versions,
        universe_evidence=universe_evidence,
        authorized_source_versions=dict(sorted(sources.items())),status=status,results=results,gaps=gaps,excluded=excluded,
        warnings=warnings,execution_allowed=False,strict_pit_allowed=False,standard_allowed=False)
    return report|{"report_sha256":digest(report)}


class ResearchSnapshots:
    """Private append-only content-addressed snapshots. Explicitly configured by operator."""
    def __init__(self, directory):
        self.root=_private_path(Path(directory)/"probe").parent
        st=self.root.stat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
            raise PermissionError("RESEARCH_STORE_PRIVATE")

    def put(self, report, *, previous=None, created_at=None):
        if previous:self.get(previous)
        if digest({k:v for k,v in report.items() if k!="report_sha256"})!=report.get("report_sha256"):
            raise ValueError("SNAPSHOT_INTEGRITY")
        d=report["definition"]; v=report["evidence_versions"]
        versions=dict(scope_definition_version=d["version"],instrument_universe_version=d["universe"]["version"],
            universe_evidence_version=v["UNIVERSE"],
            data_version=d["data_version"],identity_evidence_version=v["IDENTITY"],
            corporate_action_version=v["ACTION"],suspension_version=v["SUSPENSION"],
            trading_calendar_version=v["CALENDAR"],pit_validation_version=v["AVAILABILITY"],
            strategy_dependency_version=report["dependencies"]["version"],rule_version=report["rule_version"])
        body=dict(report=report,versions=versions,previous=previous,
                  created_at=created_at or datetime.now(timezone.utc).isoformat())
        timestamp(body["created_at"])
        sid=digest(body);path=self.root/(sid+".json")
        raw=canonical(body)
        if len(raw)>16*1024*1024:raise ValueError("SNAPSHOT_SIZE")
        fd,temp=tempfile.mkstemp(prefix=".snapshot-",dir=self.root)
        try:
            with os.fdopen(fd,"wb") as f:
                f.write(raw);f.flush();os.fsync(f.fileno())
            try:os.link(temp,path)
            except FileExistsError:self.get(sid)
        finally:os.unlink(temp)
        return {"snapshot_id":sid,**body}

    def get(self,sid):
        if not isinstance(sid,str) or not re.fullmatch("[a-f0-9]{64}",sid):raise ValueError("SNAPSHOT_ID")
        path=self.root/(sid+".json")
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
        with os.fdopen(fd,"rb") as f:
            st=os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077 or st.st_size>16*1024*1024:
                raise PermissionError("SNAPSHOT_PRIVATE")
            body=json.load(f)
        if digest(body)!=sid or digest({k:v for k,v in body["report"].items() if k!="report_sha256"})!=body["report"]["report_sha256"]:
            raise ValueError("SNAPSHOT_INTEGRITY")
        return {"snapshot_id":sid,**body}

    def list(self):
        return [self.get(p.stem) for p in sorted(self.root.glob("*.json"))]

    def compare(self,left,right):
        a,b=self.get(left),self.get(right)
        x,y=a["report"],b["report"]
        keys=("definition","dependencies","evidence_versions","authorized_source_versions","status","results","gaps","warnings")
        old={g["gap_id"]:g for g in x["gaps"]};new={g["gap_id"]:g for g in y["gaps"]}
        return dict(previous=left,current=right,
            gaps=dict(added=[new[k] for k in sorted(new.keys()-old.keys())],
                      no_longer_reported=[old[k] for k in sorted(old.keys()-new.keys())]),
            changes={k:dict(previous=x[k],current=y[k]) for k in keys if x[k]!=y[k]})
