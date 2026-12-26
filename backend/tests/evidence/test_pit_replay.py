from dataclasses import asdict, replace
from datetime import datetime
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from pfrt.datasets.evidence_registry import EvidenceRegistry, Scope, evidence_message
from pfrt.datasets.trust_registry import TrustPolicy, Principal
from pfrt.datasets.pit_replay import ReplayRecord, replay, compare_replays, resolve_symbol

SCOPE = Scope("TDX_LOCAL", "experimental", "test-v1")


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
