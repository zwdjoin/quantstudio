from dataclasses import asdict, replace
from datetime import datetime
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from pfrt.datasets.evidence_registry import EvidenceRegistry, Scope, evidence_message
from pfrt.datasets.trust_registry import TrustPolicy, Principal
from pfrt.datasets.pit_replay import ReplayRecord, replay, compare_replays, resolve_symbol

SCOPE = Scope("TDX_LOCAL", "experimental", "a" * 64)


def record(kind, key, payload, **kw):
    values = dict(record_id=kind+":"+key, domain=kind, logical_key=key, source_id="source",
        source_version="v1", revision=1, published_at="2025-01-01T00:00:00Z",
        first_available_at="2025-01-01T00:01:00Z", received_at="2025-01-01T00:02:00Z",
        ingested_at="2025-01-01T00:03:00Z", revised_at=None, effective_from="2025-01-01",
        effective_until=None, quality="VALID", payload=payload)
    return ReplayRecord(**(values | kw))


def fixtures():
    identity = record("IDENTITY", "i", dict(instrument_id="i", market_id="SSE",
        security_type="EQUITY", currency="CNY", listing_date="2020-01-01", status="ACTIVE",
        aliases=[dict(symbol="600000", market_id="SSE", valid_from="2020-01-01")]))
    pool = record("POOL", "pool", dict(pool_id="pool", members=["i"]))
    bar = record("BAR", "i:2025-01-02", dict(instrument_id="i", trade_date="2025-01-02",
        open="10", high="12", low="9", close="11", volume="100", turnover="1100",
        price_basis="RAW", price_unit="CNY", volume_unit="SHARES", turnover_unit="CNY"),
        effective_from="2025-01-02", published_at="2025-01-02T08:00:00Z",
        first_available_at="2025-01-02T08:01:00Z", received_at="2025-01-02T08:02:00Z",
        ingested_at="2025-01-02T08:03:00Z")
    return [identity, pool, bar]


@pytest.fixture
def signed(tmp_path):
    key = Ed25519PrivateKey.generate()
    policy = TrustPolicy("test", {"reviewer":Principal("ARCHIVE_VERIFIER",
        key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw), ((SCOPE.provider,SCOPE.dataset),))})
    (tmp_path/"evidence").write_bytes(b"test archive")
    import hashlib
    sha = hashlib.sha256(b"test archive").hexdigest()
    def registry(records, extra=()):
        envelopes = []
        for r in records:
            statement = dict(evidence_id="proof:"+r.record_id, evidence_type="PIT", subject=r.record_id,
                source="test", provider=SCOPE.provider, dataset=SCOPE.dataset, version=SCOPE.version,
                observed_at="2025-01-01T00:00:00Z", recorded_at="2025-01-01T00:00:00Z",
                effective_at="2025-01-01T00:00:00Z", expires_at=None, verification_method="test",
                verification_result="VERIFIED", evidence_reference="evidence", reviewer="reviewer",
                confidence="test", unresolved_items=[], content_sha256=sha,
                details={"record_sha256":r.fingerprint()})
            envelopes.append(dict(statement=statement, signature=key.sign(evidence_message(statement)).hex()))
        for kind, subject, details in extra:
            statement = dict(evidence_id="proof:"+kind+":"+subject, evidence_type=kind, subject=subject,
                source="test", provider=SCOPE.provider, dataset=SCOPE.dataset, version=SCOPE.version,
                observed_at="2025-01-01T00:00:00Z", recorded_at="2025-01-01T00:00:00Z",
                effective_at="2025-01-01T00:00:00Z", expires_at=None, verification_method="test",
                verification_result="VERIFIED", evidence_reference="evidence", reviewer="reviewer",
                confidence="test", unresolved_items=[], content_sha256=sha, details=details)
            envelopes.append(dict(statement=statement, signature=key.sign(evidence_message(statement)).hex()))
        return EvidenceRegistry(policy, tmp_path, envelopes)
    return registry


def run(records, registry, **kw):
    args = dict(scope=SCOPE, registry=registry, authorized_sources={"source":"v1", "other":"v1"},
                as_of="2025-01-02T15:00:00Z", business_date="2025-01-02",
                pool_id="pool", formula_version="ma-close-v1")
    return replay(records, **(args | kw))


def test_replay_identity_metrics_and_fingerprint(signed):
    records = fixtures()
    report = run(records, signed(records))
    assert report["status"] == "RESEARCH_ONLY"
    assert report["members"] == ["i"]
    assert report["metrics"][0]["averages"]["ma5"] is None
    assert report["strict_pit_allowed"] is False
    assert run(list(reversed(records)), signed(records))["sha256"] == report["sha256"]
    assert resolve_symbol(report, market="SSE", symbol="600000", on="2025-01-02") == "i"
    with pytest.raises(ValueError):
        resolve_symbol(report, market="SSE", symbol="600000", on="2019-01-01")


def test_future_revision_cannot_change_past(signed):
    records = fixtures()
    future = replace(records[2], record_id="bar:revision2", revision=2,
        revised_at="2025-01-04T00:00:00Z", first_available_at="2025-01-04T00:01:00Z",
        received_at="2025-01-04T00:02:00Z", ingested_at="2025-01-04T00:03:00Z",
        payload=records[2].payload | {"close":"12"})
    registry = signed(records+[future])
    assert run(records, registry)["sha256"] == run(records+[future], registry)["sha256"]
    later = run(records+[future], registry, as_of="2025-01-05T00:00:00Z", business_date="2025-01-05")
    assert later["metrics"][0]["last_date"] == "2025-01-02"
    assert any(r["records"] == ["bar:revision2"] for r in later["selected"])


def test_conflict_quarantine_and_tampering(signed):
    records = fixtures()
    other = replace(records[2], record_id="other:bar", source_id="other",
                    payload=records[2].payload | {"close":"12"})
    report = run(records+[other], signed(records+[other]))
    assert report["status"] == "BLOCKED" and report["conflicts"]
    assert not report["selected"] and not report["metrics"]
    registry = signed(records)
    changed = replace(records[2], payload=records[2].payload | {"close":"12"})
    assert run(records[:2]+[changed], registry)["status"] == "BLOCKED"
    quarantined = replace(records[2], quality="QUARANTINED")
    assert run(records[:2]+[quarantined], signed(records[:2]+[quarantined]))["status"] == "BLOCKED"


def test_missing_rights_identity_pool_and_bad_timing(signed):
    records = fixtures()
    assert run(records, signed(records), authorized_sources={})["status"] == "BLOCKED"
    assert run(records[1:], signed(records))["status"] == "BLOCKED"
    assert run([records[0], records[2]], signed(records))["status"] == "BLOCKED"
    bad = replace(records[2], received_at="2024-12-31T00:00:00Z")
    assert run(records[:2]+[bad], signed(records[:2]+[bad]))["status"] == "BLOCKED"
    with pytest.raises(ValueError, match="DECISION_DATE_MISMATCH"):
        run(records, signed(records), business_date="2025-01-04")


def test_compare_and_lifecycle(signed):
    records = fixtures()
    old = run(records, signed(records))
    changed = replace(records[2], payload=records[2].payload | {"close":"12"})
    new = run(records[:2]+[changed], signed(records[:2]+[changed]))
    diff = compare_replays(old, new)
    assert len(diff["changes"]) == 1 and diff["changes"][0]["domain"] == "BAR"
    with pytest.raises(ValueError, match="REPLAY_COMPARE_SCOPE"):
        compare_replays(old, new | {"pool_id":"different"})
    identity = replace(records[0], payload=records[0].payload | {"delisting_date":"2025-01-02"})
    assert run([identity]+records[1:], signed([identity]+records[1:]))["status"] == "BLOCKED"


def test_standard_preview_requires_independent_proofs(signed):
    from pfrt.datasets.standard_preview import preview_bar
    bar = fixtures()[2]
    fp = bar.fingerprint()
    proofs = [
        ("FORMAT", bar.record_id, {"record_sha256":fp,"verified":True}),
        ("SEMANTICS", bar.record_id, {"record_sha256":fp,"units_verified":True,
                                      "price_precision":2,"turnover_precision":2}),
        ("CALENDAR", bar.record_id, {"record_sha256":fp,"trade_date":"2025-01-02",
                                     "is_trading_day":True,"market":"SSE"}),
        ("SOURCE", "i", {"source_id":"source","source_version":"v1",
                             "listing":{"instrument":"i","market":"SSE","listed_from":"2020-01-01"}})]
    args = dict(scope=SCOPE, authorized_sources={"source":"v1"})
    with pytest.raises(ValueError, match="PREVIEW_EVIDENCE"):
        preview_bar(bar, registry=signed([bar]), **args)
    result = preview_bar(bar, registry=signed([bar], proofs), **args)
    assert result["bar"]["close"] == "11"
    assert result["standard_allowed"] is False
    with pytest.raises(PermissionError):
        preview_bar(bar, registry=signed([bar], proofs), scope=SCOPE, authorized_sources={})


def test_admission_dimensions_are_independent():
    from pfrt.datasets.admission_decisions import evaluate_decisions, LABELS
    dims = {k:"VERIFIED" for k in LABELS}
    dims["pit"] = "UNKNOWN"
    decisions = evaluate_decisions(dims, version="v1", symbol="test")
    assert decisions["STANDARD"]["review_status"] == "ELIGIBLE_FOR_REVIEW"
    assert decisions["STRICT_PIT"]["blockers"][0]["dimension"] == "pit"
    assert not any(d["publication_allowed"] for d in decisions.values())
    dims["authorization"] = "CONFLICTED"
    assert evaluate_decisions(dims, version="v1", symbol="test")["STANDARD"]["review_status"] == "BLOCKED"


def test_financial_publication_and_missing_units(signed):
    records = fixtures()
    fact = record("FINANCIAL", "i:revenue:2024", dict(instrument_id="i", period_end="2024-12-31",
        statement="income", field="revenue", unit="CNY", currency="CNY", value="100"))
    assert run(records+[fact], signed(records+[fact]))["status"] == "RESEARCH_ONLY"
    future = replace(fact, published_at="2025-01-03T00:00:00Z",
        first_available_at="2025-01-03T00:01:00Z", received_at="2025-01-03T00:02:00Z",
        ingested_at="2025-01-03T00:03:00Z")
    report = run(records+[future], signed(records+[future]))
    assert not any(r["domain"] == "FINANCIAL" for r in report["selected"])
    unknown = replace(fact, payload=fact.payload | {"unit":"UNKNOWN"})
    assert run(records+[unknown], signed(records+[unknown]))["status"] == "BLOCKED"


def test_historical_backtest_evidence_and_causality(signed):
    from pfrt.datasets.historical_backtest import historical_backtest
    from pfrt.datasets.trust_registry import digest
    records = fixtures()
    dates = ["2025-01-02", "2025-01-03", "2025-01-06", "2025-01-07"]
    for d, close in zip(dates[1:], ["12", "11", "10"]):
        base = records[2]
        records.append(replace(base, record_id="BAR:i:"+d, logical_key="i:"+d,
            effective_from=d, published_at=d+"T08:00:00Z", first_available_at=d+"T08:01:00Z",
            received_at=d+"T08:02:00Z", ingested_at=d+"T08:03:00Z",
            payload=base.payload | {"trade_date":d,"close":close}))
    sessions = [dict(date=d, decision_at=d+"T15:00:00Z", status="TRADING",
        tick_size="0.01", limit_up=None, limit_down=None, limit_mode="NO_LIMIT", lot_size=100,
        open_buy_allowed=True, open_sell_allowed=True) for d in dates]
    spec = dict(run_id="run", instrument="i", pool_id="pool", start=dates[0], end=dates[-1],
        as_of=dates[-1]+"T15:00:00Z", sessions=sessions, actions=[],
        calendar_subject="cal", action_subject="actions", formula="MA(C,2)",
        initial_cash="10000", quantity=100, commission_per_fill="1", slippage_bps="10",
        buy_fee_bps="2", sell_fee_bps="5")
    coverage = dict(source_id="source", source_version="v1", instrument="i",
                    start=dates[0], end=dates[-1], complete=True)
    proofs = [("PIT","run",{"backtest_sha256":digest(spec)}),
        ("CALENDAR","cal",coverage | {"coverage_sha256":digest(sessions)}),
        ("ACTION","actions",coverage | {"coverage_sha256":digest([])}),
        ("SOURCE","i",{"source_id":"source","source_version":"v1",
                       "listing":{"instrument":"i","market":"SSE","listed_from":"2020-01-01"}})]
    for bar in records[2:]:
        common = {"record_sha256":bar.fingerprint()}
        proofs.extend([
            ("FORMAT",bar.record_id,common | {"verified":True}),
            ("SEMANTICS",bar.record_id,common | {"units_verified":True,"price_precision":2,"turnover_precision":2}),
            ("CALENDAR",bar.record_id,common | {"trade_date":bar.payload["trade_date"],
                                               "is_trading_day":True,"market":"SSE"})])
    args = dict(spec=spec, records=records, scope=SCOPE, registry=signed(records, proofs),
                authorized_sources={"source":"v1"})
    result = historical_backtest(**args)
    assert result["status"] == "RESEARCH_ONLY", result
    assert result["result"]["fills"] and result["result"]["metrics"]["total_fees"]
    assert result["strict_pit_allowed"] is False
    assert historical_backtest(**args)["sha256"] == result["sha256"]
    assert historical_backtest(**(args | {"records":records[:-1]}))["status"] == "BLOCKED"
    assert historical_backtest(**(args | {"spec":spec | {"quantity":200}}))["status"] == "BLOCKED"
    assert historical_backtest(**(args | {"authorized_sources":{}}))["status"] == "BLOCKED"
    assert historical_backtest(**(args | {"registry":signed(records, proofs[:1])}))["status"] == "BLOCKED"


def test_tdx_candidate_requires_raw_mapping_and_availability(signed, monkeypatch):
    from pfrt.datasets.tdx_research_bridge import prepare_candidate
    from pfrt.datasets.tdx_real import FORMAT
    from pfrt.datasets.trust_registry import digest
    import pfrt.datasets.tdx_research_bridge as bridge
    # Synthetic raw row, never a real-market acceptance result.
    raw = dict(source_row=0, trade_date=20250102, open_raw=1000, high_raw=1200,
               low_raw=900, close_raw=1100, amount_raw=1100.0, volume_raw=100,
               tail_raw=0, quality="UNCHECKED_UNITS")
    calls = []
    monkeypatch.setattr(bridge, "read_raw_symbol", lambda *a: calls.append(a) or [raw])
    class Sources:
        def authorized_sources(self, scope, use):
            return {"TDX_LOCAL":"v1"}
    f = dict(format=FORMAT, verified=True, raw_version="b"*64, symbol="sh600000")
    m = dict(format_sha256=digest(f), units_verified=True, price_divisor="100",
             volume_multiplier="1", amount_multiplier="1", turnover_rounding="HALF_EVEN",
             turnover_precision=2, price_precision=2, price_basis="RAW", price_unit="CNY",
             volume_unit="SHARES", turnover_unit="CNY")
    a = dict(raw_row_sha256=digest(raw), raw_version="b"*64, mapping_sha256=digest(m), revision=1,
             published_at="2025-01-02T08:00:00Z", first_available_at="2025-01-02T08:01:00Z",
             received_at="2025-01-02T08:02:00Z", ingested_at="2025-01-02T08:03:00Z")
    proofs = [("FORMAT","tdx-map:sh600000",f), ("SEMANTICS","tdx-map:sh600000",m),
              ("SOURCE","i",dict(source_id="TDX_LOCAL",source_version="v1",
                                  listing=dict(instrument="i",symbol="sh600000",listed_from="2020-01-01"))),
              ("PIT","tdx-availability:sh600000:2025-01-02",a)]
    args = dict(root="unused", raw_version="b"*64, symbol="sh600000", trade_date="2025-01-02",
                instrument="i", scope=SCOPE, registry=signed([],proofs), sources=Sources())
    candidate = prepare_candidate(**args)
    assert candidate.payload["close"] == "11" and candidate.payload["turnover"] == "1100.00"
    assert candidate.payload["raw_lineage"]["row_sha256"] == digest(raw)
    calls.clear()
    with pytest.raises(ValueError, match="TDX_MAPPING_EVIDENCE"):
        prepare_candidate(**(args | {"registry":signed([])}))
    assert not calls
    raw["close_raw"] = 1050
    with pytest.raises(ValueError, match="TDX_AVAILABILITY_EVIDENCE"):
        prepare_candidate(**args)


def test_calendar_and_suspension_replay_requires_scoped_evidence(signed):
    records=fixtures()
    bad=record("CALENDAR","calendar",{"evidence_status":"UNKNOWN"})
    assert run(records+[bad],signed(records+[bad]))["status"]=="BLOCKED"
    suspension=record("SUSPENSION","s",dict(instrument_id="i",state="SUSPENDED",
        source_notice_id="test-notice",effective_date="2025-01-01"))
    registry=signed(records+[suspension])
    assert run(records+[suspension],registry)["status"]=="RESEARCH_ONLY"
    future=replace(suspension,record_id="s:future",revision=2,revised_at="2025-01-04T00:00:00Z",
        published_at="2025-01-04T00:00:00Z",first_available_at="2025-01-04T00:01:00Z",
        received_at="2025-01-04T00:02:00Z",ingested_at="2025-01-04T00:03:00Z",
        payload=suspension.payload|{"state":"RESUMED"})
    reg=signed(records+[suspension,future])
    assert run(records+[suspension],reg)["sha256"]==run(records+[suspension,future],reg)["sha256"]


def test_guarded_research_open_capacity_dividend_and_reproducibility(signed):
    """Synthetic signed execution evidence; never a real-data acceptance claim."""
    from pfrt.datasets.historical_backtest import historical_backtest
    from pfrt.datasets.trust_registry import digest
    records = fixtures()
    records[0] = replace(records[0], payload=records[0].payload | {"instrument_id":"sh600000"})
    records[1] = replace(records[1], payload=records[1].payload | {"members":["sh600000"]})
    records[2] = replace(records[2], payload=records[2].payload | {"instrument_id":"sh600000"})
    dates = ["2025-01-02", "2025-01-03", "2025-01-06", "2025-01-07"]
    for d, close in zip(dates[1:], ["12", "11", "10"]):
        base = records[2]
        records.append(replace(base, record_id="BAR:i:"+d, logical_key="i:"+d,
            effective_from=d, published_at=d+"T08:00:00Z", first_available_at=d+"T08:01:00Z",
            received_at=d+"T08:02:00Z", ingested_at=d+"T08:03:00Z",
            payload=base.payload | {"trade_date":d,"close":close}))
    sessions = [dict(date=d, decision_at=d+"T15:00:00Z", status="TRADING",
        tick_size="0.01", limit_up=None, limit_down=None, limit_mode="NO_LIMIT", lot_size=100,
        open_buy_allowed=True, open_sell_allowed=True, open_at=d+"T01:30:00Z",
        open_price_available_at=d+"T01:30:00Z", rules_available_at=d+"T01:00:00Z",
        open_price="10", open_available_quantity=100) for d in dates]
    actions = [dict(id="cash-1",type="CASH_DIVIDEND",record_date=dates[2],
        ex_date=dates[3],pay_date=dates[3],net_cash_per_share="0.25",
        available_at=dates[1]+"T08:00:00Z")]
    spec = dict(run_id="run",instrument="sh600000",pool_id="pool",start=dates[0],end=dates[-1],
        as_of=dates[-1]+"T15:00:00Z",sessions=sessions,actions=actions,calendar_subject="cal",
        action_subject="actions",formula="MA(C,2)",initial_cash="10000",quantity=100,
        commission_per_fill="1",slippage_bps="10",buy_fee_bps="2",sell_fee_bps="5")
    coverage = dict(source_id="source",source_version="v1",instrument="sh600000",
                    start=dates[0],end=dates[-1],complete=True)
    proofs = [("PIT","run",dict(backtest_sha256=digest(spec))),
        ("CALENDAR","cal",coverage | dict(coverage_sha256=digest(sessions))),
        ("ACTION","actions",coverage | dict(coverage_sha256=digest(actions))),
        ("SOURCE","sh600000",dict(source_id="source",source_version="v1",
             listing=dict(instrument="sh600000",market="SSE",listed_from="2020-01-01")))]
    for bar in records[2:]:
        common = dict(record_sha256=bar.fingerprint())
        proofs.extend([("FORMAT",bar.record_id,common | dict(verified=True)),
            ("SEMANTICS",bar.record_id,common | dict(units_verified=True,price_precision=2,turnover_precision=2)),
            ("CALENDAR",bar.record_id,common | dict(trade_date=bar.payload["trade_date"],
                                                    is_trading_day=True,market="SSE"))])
    args=dict(spec=spec,records=records,scope=SCOPE,registry=signed(records,proofs),
              authorized_sources={"source":"v1"},execution_guard=True)
    result=historical_backtest(**args)
    assert result["status"]=="RESEARCH_ONLY",result
    assert result==historical_backtest(**args)
    # Independent accounting check over the generated guarded ledger.
    from pfrt.datasets.research_ledger_audit import audit_ledger
    run = dict(status="RESEARCH_ONLY", replay=result, parameters=spec, versions=dict(signed_spec=digest(spec)))
    run["result_hash"] = digest(run)
    assert audit_ledger(run, spec)["status"] == "PASS"
    assert result["result"]["distributions"]==[dict(action_id="cash-1",paid_on=dates[3],amount="25.00")]
    assert result["result"]["fills"][0]["fill_date"]==dates[2]
    assert historical_backtest(**args,parameters={"quantity":200})["result"]["orders"][0]["reason"]=="OPEN_CAPACITY"
    assert historical_backtest(**args,parameters={"sessions":[]})["reason"]=="BACKTEST_PARAMETERS"
    assert historical_backtest(**(args | {"spec":spec | {"actions":[]}}))["reason"]=="BACKTEST_SPEC_EVIDENCE"
