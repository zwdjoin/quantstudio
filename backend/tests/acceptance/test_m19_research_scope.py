"""Synthetic signed evidence and private temporary snapshots only."""
from copy import deepcopy
import hashlib
import json
from itertools import count

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from pfrt.datasets.evidence_registry import Scope, EvidenceRegistry, evidence_message
from pfrt.datasets.evidence_research import ResearchCatalog
from pfrt.datasets.trust_registry import Principal, TrustPolicy, digest
from pfrt.datasets.trust_registry import canonical
from pfrt.datasets.experimental_real import ExperimentalStore
from pfrt.datasets.security_history import PROOFS
from pfrt.datasets.research_scope import (ResearchSnapshots, dependencies, evaluate,
    scope_definition, universe_definition)

VERSION="a"*64
START,END,UNTIL="2025-01-01","2025-01-03","2025-01-04"


def definition(symbols=("sh600000",),**changes):
    value=dict(universe=dict(kind="CUSTOM",members=[dict(symbol=s,**{"from":START,"until":UNTIL}) for s in symbols]),
        start=START,end=END,markets=["XSHG","XSHE","XBSE"],security_types=["EQUITY"],
        frequency="DAY",fields=["open","close"],price_basis="RAW",pit=False,data_version=VERSION,
        dependencies=dict(mode="ANALYSIS",required=[],optional=[],conditional={}))
    return value|changes


@pytest.fixture
def signed(tmp_path):
    key=Ed25519PrivateKey.generate()
    public=key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw)
    scope=Scope("TDX_LOCAL","experimental",VERSION)
    policy=TrustPolicy("test",{"reviewer":Principal("ARCHIVE_VERIFIER",public,((scope.provider,scope.dataset),))})
    artifact=b"synthetic test evidence"
    (tmp_path/"artifact").write_bytes(artifact)
    proofs=[];events=[];coverages=[];records=[];sequence=count()
    def sign(kind,subject,details):
        statement=dict(evidence_id="proof-"+str(next(sequence)),evidence_type=kind,subject=subject,source="test",
            provider=scope.provider,dataset=scope.dataset,version=scope.version,
            observed_at="2025-01-01T00:00:00Z",recorded_at="2025-01-01T00:00:00Z",
            effective_at="2025-01-01T00:00:00Z",expires_at=None,verification_method="synthetic",
            verification_result="VERIFIED",evidence_reference="artifact",reviewer="reviewer",confidence="test",
            unresolved_items=[],content_sha256=hashlib.sha256(artifact).hexdigest(),details=details)
        proofs.append(dict(statement=statement,signature=key.sign(evidence_message(statement)).hex()))
    def add(domain,payload=None,symbol="sh600000",start=START,end=UNTIL,suffix="1"):
        common=dict(domain=domain,instrument=symbol,exchange={"sh":"XSHG","sz":"XSHE","bj":"XBSE"}[symbol[:2]],
                    version=VERSION,start=start,end=end,source="test",source_version="test-v1")
        hashes=[]
        if payload is not None:
            event=common|dict(event_id=domain+symbol+suffix,evidence_subject="event-"+domain+symbol+suffix,payload=payload)
            events.append(event);hashes=[digest(event)]
            sign(PROOFS[domain],event["evidence_subject"],dict(event_sha256=digest(event)))
        coverage=common|dict(evidence_subject="coverage-"+domain+symbol+suffix,complete=True,event_hashes=hashes)
        coverages.append(coverage)
        sign(PROOFS[domain],coverage["evidence_subject"],dict(coverage_sha256=digest(coverage)))
    def base(symbol):
        add("IDENTITY",dict(instrument_id=symbol,symbol=symbol[2:],name="synthetic",security_type="EQUITY",
                            currency="CNY",listing_date="2020-01-01"),symbol)
        add("CALENDAR",dict(state="OPEN"),symbol)
        add("BAR",dict(fields=["open","close"],price_basis="RAW",data_fingerprint="f"*64,
            quality_status="VERIFIED",quarantined_dates=[],semantics={
                "open":dict(unit="CNY",scale="100",precision=2),"close":dict(unit="CNY",scale="100",precision=2),
                "trade_date":dict(representation="YYYYMMDD"),"price_basis":dict(price_basis="RAW")}),symbol)
    def run(d=None,observed=None,sources=None):
        # Catalog records are themselves signed, separately from each event assertion.
        payload=dict(security_history=dict(events=events,coverages=coverages))
        subject="catalog-history"
        proofs[:]=[p for p in proofs if p["statement"]["subject"]!=subject]
        sign("PIT",subject,dict(payload_sha256=digest(payload)))
        registry=EvidenceRegistry(policy,tmp_path,proofs)
        catalog=ResearchCatalog(registry,[dict(scope=scope.__dict__,kind="PIT",subject=subject,payload=payload),*records])
        d=d or definition()
        if observed is None:
            observed={s+"|"+START+"|"+END:dict(records_in_range=3,bar_fingerprints={START+"|"+UNTIL:"f"*64})
                      for s in ("sh600000","sz000001")}
        return evaluate(d,scope=scope,registry=registry,sources=sources if sources is not None else
                        {"TDX_LOCAL":"test-v1","test":"test-v1"},catalog=catalog,observed=observed)
    base("sh600000")
    return add,base,run,sign,records,events,coverages


def test_scope_dependency_and_universe_versions():
    d=definition()
    first,_=scope_definition(d)
    second,_=scope_definition(d|{"universe":dict(kind="CURRENT",members=d["universe"]["members"])})
    assert first["universe"]["version"]!=second["universe"]["version"]
    deps=dependencies(dict(mode="ANALYSIS",required=[],optional=["actions"],
        conditional={"adjusted":["factors"],"trading":["suspensions"]}),basis="RAW",pit=False,universe_kind="CUSTOM")
    assert "actions" in deps["optional"] and "factors" not in deps["required"]
    active=dependencies(dict(mode="BACKTEST",required=[],optional=[],conditional={"trading":["financials"]}),
                        basis="FORWARD",pit=True,universe_kind="HISTORICAL")
    assert {"actions","factors","suspensions","availability","financials"}<=set(active["required"])
    with pytest.raises(ValueError):
        universe_definition(dict(kind="CUSTOM",members=d["universe"]["members"]*2))


def test_scoped_pass_and_unrelated_optional_dependencies(signed):
    _,_,run,*_=signed
    d=definition(dependencies=dict(required=[],optional=["actions"],conditional={}))
    result=run(d)
    assert result["status"]=="PASS"
    assert "ACTION" not in result["results"][0]["dimensions"]
    assert not result["execution_allowed"] and not result["strict_pit_allowed"]
    assert run(d)["report_sha256"]==result["report_sha256"]
    assert run(d|{"pit":True})["status"]=="BLOCKED"
    d["dependencies"]["required"]=["actions"]
    d["dependencies"]["optional"]=[]
    assert "ACTION" in {g["dependency"] for g in run(d)["gaps"]}


def test_mixed_scope_and_missing_fingerprint(signed):
    _,_,run,*_=signed
    result=run(definition(("sh600000","sz000001")))
    assert {r["status"] for r in result["results"]}=={"PASS","BLOCKED"}
    assert result["status"]=="BLOCKED"
    result=run(observed={"sh600000|"+START+"|"+END:dict(records_in_range=3)})
    assert "DATA_FINGERPRINT_MISMATCH" in {g["reason"] for g in result["gaps"]}
    assert run(sources={})["status"]=="BLOCKED"
    volume=run(definition(dependencies=dict(required=["volume"],optional=[],conditional={})))
    assert volume["status"]=="BLOCKED"
    assert any(g["dependency"]=="BAR" for g in volume["gaps"])
    assert volume["dependencies"]["fields"]==["volume"]


def test_conflict_gap_and_date_boundary(signed):
    add,_,run,*_=signed
    add("IDENTITY",dict(instrument_id="other",symbol="600000",name="other",security_type="EQUITY",
        currency="CNY",listing_date="2020-01-01"),start="2025-01-02",end=UNTIL,suffix="2")
    result=run()
    assert result["status"]=="FAIL"
    assert any(g["reason"]=="CONFLICT" for g in result["gaps"])
    with pytest.raises(ValueError):scope_definition(definition(start=END,end=START))


def test_historical_pool_requires_signed_complete_membership(signed):
    _,_,run,sign,records,*_=signed
    d=definition()
    d["universe"]["kind"]="HISTORICAL_WITH_DELISTED"
    assert any(g["dependency"]=="UNIVERSE" for g in run(d)["gaps"])
    version=universe_definition(d["universe"])["version"]
    payload=dict(research_universe=version)
    subject="research-universe:"+version
    sign("PIT",subject,dict(universe_sha256=version,source_id="test",source_version="test-v1",
        historical_membership_verified=True,complete=True,coverage_from=START,coverage_until=UNTIL,
        includes_delisted=True,pit_membership_verified=False,payload_sha256=digest(payload)))
    records.append(dict(scope=Scope("TDX_LOCAL","experimental",VERSION).__dict__,kind="PIT",subject=subject,payload=payload))
    assert run(d)["status"]=="PASS"
    assert any(g["dependency"]=="UNIVERSE" for g in run(d|{"pit":True})["gaps"])


def test_index_membership_requires_exact_index_proof(signed):
    _,_,run,sign,records,*_=signed
    d=definition(dependencies=dict(required=["index_constituents"],optional=[],conditional={}))
    d["universe"].update(kind="HISTORICAL_INDEX",index_id="sh000001")
    assert any(g["dependency"]=="INDEX_CONSTITUENTS" for g in run(d)["gaps"])
    version=universe_definition(d["universe"])["version"]
    subject="research-universe:"+version
    payload=dict(research_universe=version)
    sign("PIT",subject,dict(universe_sha256=version,source_id="test",source_version="test-v1",
        historical_membership_verified=True,complete=True,coverage_from=START,coverage_until=UNTIL,
        index_id="sh000001",index_membership_verified=True,payload_sha256=digest(payload)))
    records.append(dict(scope=Scope("TDX_LOCAL","experimental",VERSION).__dict__,kind="PIT",subject=subject,payload=payload))
    assert run(d)["status"]=="PASS"
    d["universe"]["index_id"]="sh000002"
    assert run(d)["status"]=="BLOCKED"


def test_pit_requires_exact_decision_and_bound_visible_versions(signed):
    add,_,run,sign,records,events,coverages=signed
    d=definition(pit=True,decision_time="16:00:00")
    d["universe"]["kind"]="HISTORICAL_WITH_DELISTED"
    universe=universe_definition(d["universe"])
    member=universe["members"][0]
    subject="research-universe:"+universe["version"]
    payload=dict(research_universe=universe["version"])
    sign("PIT",subject,dict(universe_sha256=universe["version"],source_id="test",source_version="test-v1",
        historical_membership_verified=True,complete=True,coverage_from=START,coverage_until=UNTIL,
        includes_delisted=True,pit_membership_verified=True,payload_sha256=digest(payload),
        membership_times={digest(member):dict(published_at="2024-12-31T08:00:00+08:00",
            received_at="2024-12-31T08:01:00+08:00",available_at="2024-12-31T08:02:00+08:00")}))
    records.append(dict(scope=Scope("TDX_LOCAL","experimental",VERSION).__dict__,kind="PIT",subject=subject,payload=payload))
    bar=next(e["payload"] for e in events if e["domain"]=="BAR")
    identity=next(e["payload"] for e in events if e["domain"]=="IDENTITY")
    events[:]=[e for e in events if e["domain"] not in ("BAR","CALENDAR","IDENTITY")]
    coverages[:]=[c for c in coverages if c["domain"] not in ("BAR","CALENDAR","IDENTITY")]
    observed={"sh600000|"+START+"|"+END:dict(records_in_range=3,bar_fingerprints={})}
    for n in range(1,4):
        date=f"2025-01-0{n}"
        until=f"2025-01-0{n+1}"
        add("IDENTITY",identity,start=date,end=until,suffix="daily"+str(n))
        add("BAR",bar,start=date,end=until,suffix="daily"+str(n))
        add("CALENDAR",dict(state="OPEN",session_close_at=date+"T15:00:00+08:00"),
            start=date,end=until,suffix="daily"+str(n))
        observed["sh600000|"+START+"|"+END]["bar_fingerprints"][date+"|"+until]="f"*64
        bindings={}
        for c in coverages:
            if c["start"]<=date<c["end"]:bindings.setdefault(c["domain"],[]).append(digest(c))
        add("AVAILABILITY",dict(published_at=date+"T15:01:00+08:00",received_at=date+"T15:02:00+08:00",
            ingested_at=date+"T15:03:00+08:00",available_at=date+"T15:04:00+08:00",
            decision_at=date+"T16:00:00+08:00",coverage_bindings=bindings),
            start=date,end=f"2025-01-0{n+1}",suffix=str(n))
    report=run(d,observed=observed)
    assert report["status"]=="PASS",report["gaps"]
    assert any(g["reason"]=="PIT_VISIBILITY_UNPROVEN" for g in run(d|{"decision_time":"09:00:00"},observed=observed)["gaps"])


def test_snapshot_immutable_compare_and_tamper(signed,tmp_path):
    _,_,run,*_=signed
    root=tmp_path/"snapshots";root.mkdir(mode=0o700)
    store=ResearchSnapshots(root)
    assert store.get(store.put(run())["snapshot_id"])["report"]["status"]=="PASS"
    a=store.put(run(),created_at="2025-01-04T00:00:00Z")
    b=store.put(run(definition(pit=True)),previous=a["snapshot_id"],created_at="2025-01-05T00:00:00Z")
    assert store.get(a["snapshot_id"])==a
    assert b["previous"]==a["snapshot_id"] and b["versions"]["data_version"]==VERSION
    diff=store.compare(a["snapshot_id"],b["snapshot_id"])
    assert diff["gaps"]["added"] and "status" in diff["changes"]
    path=root/(a["snapshot_id"]+".json")
    body=json.loads(path.read_text());body["report"]["status"]="FAIL";path.write_text(json.dumps(body))
    with pytest.raises(ValueError,match="SNAPSHOT_INTEGRITY"):store.get(a["snapshot_id"])


def test_observed_fingerprint_binds_version_symbol_and_range(tmp_path):
    store=ExperimentalStore(tmp_path/"experimental",create=True)
    row=dict(trade_date=START,open="10")
    with store.db(write=True) as db:
        db.execute("INSERT INTO versions VALUES (?,?)",(VERSION,json.dumps({"version":VERSION})))
        db.execute("INSERT INTO bars VALUES (?,?,?,?)",(VERSION,"sh600000",START,json.dumps(row)))
    h=hashlib.sha256(canonical(["experimental-bars-v1",VERSION,"sh600000",START,END])+b"\n")
    h.update(canonical(row)+b"\n")
    assert store.observe(VERSION,"sh600000",START,END,True)["sha256"]==h.hexdigest()
    assert store.observe(VERSION,"sz000001",START,END,True)["records_in_range"]==0
    assert store.observe(VERSION,"sh600000",START,START,True)["sha256"]!=h.hexdigest()
