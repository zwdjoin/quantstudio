from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import struct
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from pfrt.datasets.trust_registry import Principal, TrustPolicy, digest
from pfrt.datasets.evidence_registry import EvidenceRegistry, Scope, evidence_message, USES
from pfrt.datasets.tdx_spec import CANDIDATE, FormatRegistry, FormatSpec, Field, field_dictionary
from pfrt.datasets.evidence_center import build_center, calendar_report
from pfrt.datasets.trading_calendar import calendars_from_data
from pfrt.datasets.adjustment_research import Terms, ex_multiplier, research_factors, price_factor
from pfrt.datasets.standard_model import CorporateAction, DataProvenance

SCOPE = Scope("TDX_LOCAL", "experimental", "v1")
AT = "2025-02-01T00:00:00+00:00"


@pytest.fixture
def signer(tmp_path):
    key = Ed25519PrivateKey.generate()
    pub = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    policy = TrustPolicy("test", {"reviewer": Principal("ARCHIVE_VERIFIER", pub,
                                                       ((SCOPE.provider, SCOPE.dataset),))})
    file = tmp_path / "evidence"
    file.write_bytes(b"independent test evidence")
    def sign(kind, subject, details, **changes):
        statement = dict(evidence_id=kind + ":" + subject, evidence_type=kind, subject=subject,
            source="test", provider=SCOPE.provider, dataset=SCOPE.dataset, version=SCOPE.version,
            observed_at="2025-01-01T00:00:00Z", recorded_at="2025-01-02T00:00:00Z",
            effective_at="2025-01-01T00:00:00Z", expires_at=None, verification_method="test review",
            verification_result="VERIFIED", evidence_reference="evidence", reviewer="reviewer",
            confidence="reviewed", unresolved_items=[], content_sha256=hashlib.sha256(file.read_bytes()).hexdigest(),
            details=details)
        statement.update(changes)
        return {"statement": statement, "signature": key.sign(evidence_message(statement)).hex()}
    def registry(*envelopes):
        return EvidenceRegistry(policy, tmp_path, envelopes, licensee="local-test")
    return sign, registry, file


def test_license_scope_expiry_and_tampering(signer):
    sign, registry, file = signer
    details = dict(holder="test-holder", licensee="local-test", territories=["CN"], allowed_uses=["personal_local"],
                   prohibited_uses=["commercial"], valid_from="2025-01-01T00:00:00Z",
                   valid_until="2025-03-01T00:00:00Z")
    envelope = sign("LICENSE", "lic", details)
    r = registry(envelope)
    at = datetime.fromisoformat(AT)
    assert r.license_use(SCOPE, "lic", "personal_local", "CN", at) == "ALLOWED"
    assert r.license_use(SCOPE, "lic", "commercial", "CN", at) == "DENIED"
    assert r.license_use(SCOPE, "lic", "backup", "CN", at) == "UNKNOWN"
    assert r.license_use(SCOPE, "lic", "personal_local", "HK", at) == "DENIED"
    assert r.license_use(SCOPE, "lic", "personal_local", "CN",
                         datetime(2025, 3, 1, tzinfo=timezone.utc)) == "DENIED"
    assert r.license_expiring(SCOPE, "lic", 30, at)
    assert r.license_use(Scope("TDX_LOCAL", "experimental", "v2"), "lic", "personal_local", "CN", at) == "UNKNOWN"
    file.write_bytes(b"tampered")
    assert r.license_use(SCOPE, "lic", "personal_local", "CN", at) == "UNKNOWN"


def test_unsigned_future_conflict_and_malformed(signer):
    sign, registry, _ = signer
    good = sign("FORMAT", "s", {"complete": True})
    bad = sign("FORMAT", "s", {}, verification_result="CONFLICTED")
    at = datetime.fromisoformat(AT)
    assert registry(good, bad | {"statement": bad["statement"] | {"evidence_id": "conflict"},
                                 "signature": "0" * 128}).verified(SCOPE, "FORMAT", "s", at) is None
    assert registry(sign("FORMAT", "s", {}, effective_at="2026-01-01T00:00:00Z")).verified(SCOPE, "FORMAT", "s", at) is None
    assert EvidenceRegistry(envelopes=[good]).verified(SCOPE, "FORMAT", "s", at) is None
    details = dict(holder="x", licensee="local-test", territories="CN", allowed_uses="personal_local", prohibited_uses=[],
                   valid_from="2025-01-01T00:00:00Z", valid_until=None)
    assert registry(sign("LICENSE", "lic", details)).license_use(SCOPE, "lic", "personal_local", "CN", at) == "UNKNOWN"


def test_format_offsets_endian_and_corruption():
    raw = struct.pack("<5IfII", 20250102, 100, 120, 90, 110, 123.5, 42, 7)
    parser = FormatRegistry()
    result = parser.parse(raw + raw + b"x", CANDIDATE.format_id, CANDIDATE.version)
    assert result["records"][0]["raw"]["turnover"] == 123.5
    assert result["records"][0]["raw"]["reserved"] == 7
    assert {i["reason"] for i in result["issues"]} == {"DUPLICATE_DATE", "TRUNCATED_TAIL"}
    big = FormatSpec("big", "1", "test", ">", 32, CANDIDATE.fields)
    assert FormatRegistry([big]).parse(struct.pack(">5IfII", 20250102, 100, 120, 90, 110, 123.5, 42, 7),
                                       "big", "1")["records"][0]["date"] == "2025-01-02"
    with pytest.raises(ValueError, match="TDX_SPEC_OFFSET"):
        FormatSpec("bad", "1", "test", "<", 32, CANDIDATE.fields + (Field("overlap", 2, "u32"),))
    corrupt = struct.pack("<5IfII", 20250230, 100, 80, 90, 110, float("nan"), 42, 0)
    assert {"INVALID_DATE", "NONFINITE"} <= {i["reason"] for i in parser.parse(corrupt, CANDIDATE.format_id, "1")["issues"]}
    assert field_dictionary()["available_at"]["status"] == "UNKNOWN"


def calendar():
    return dict(calendar_id="cal", market="SSE", asset_type="A_SHARE", version="v1",
        source="test", evidence_sha256="0" * 64, evidence_status="UNKNOWN", entries=[
            {"date":"2025-01-02","state":"TRADING_DAY","sessions":[dict(
                start="2025-01-02T09:30:00+08:00", end="2025-01-02T15:00:00+08:00",
                timezone="Asia/Shanghai", session_id="day")]},
            {"date":"2025-01-03","state":"SPECIAL_CLOSURE"},
            {"date":"2025-01-04","state":"WEEKEND"},
            {"date":"2025-01-05","state":"UNKNOWN"}])


def test_calendar_coverage_is_not_suspension():
    cal = calendars_from_data([calendar()]).get("cal", "v1")
    report = calendar_report(cal, [{"trade_date":"2025-01-03"}, {"trade_date":"2025-01-05"}],
                             instrument="sh600000", listed_from="2025-01-01")
    assert report["nontrading"] == ["2025-01-03"]
    assert report["unknown_dates"] == ["2025-01-05"]
    assert report["missing_candidates"] == []  # outside the observed interval
    report = calendar_report(cal, [{"trade_date":"2025-01-04"}],
                             instrument="sh600000", listed_from="2025-01-01")
    assert report["nontrading"] == ["2025-01-04"]


def action(kind="CASH_DIVIDEND", **kwargs):
    provenance = DataProvenance("src", "row", "batch", "raw", "transform", "2025-01-02T00:00:00Z")
    args = dict(action_id="a", instrument_id="sh600000", action_type=kind,
                announced_at="2025-01-01T00:00:00Z", effective_date="2025-01-10",
                available_at="2025-01-02T00:00:00Z", revision=1, provenance=provenance,
                cash_per_share=Decimal("1"), currency="CNY", record_date="2025-01-09",
                ex_date="2025-01-10", pay_date="2025-01-15")
    args.update(kwargs)
    return CorporateAction(**args)


def test_factors_and_pit_binding(signer):
    sign, registry, _ = signer
    t = Terms(action(), "v1", "action-a")
    assert ex_multiplier(t, "10") == Decimal("0.9")
    bonus = Terms(action("BONUS", cash_per_share=None, ratio=Decimal("0.25")), "v1", "bonus")
    assert ex_multiplier(bonus, "10") == Decimal("0.8")
    rights = Terms(action("RIGHTS_ISSUE", cash_per_share=None, ratio=Decimal("0.25")),
                   "v1", "rights", Decimal("6"))
    assert ex_multiplier(rights, "10") == Decimal("0.92")
    coverage = sign("ACTION", "sh600000:coverage",
                    {"complete":True, "as_of":AT, "action_set_sha256":digest([t.fingerprint()])})
    proof = sign("ACTION", "action-a", {"action_sha256":t.fingerprint()})
    price = sign("PRICE", "close1", {"instrument":"sh600000", "close":"10", "trade_date":"2025-01-09",
                                    "available_at":"2025-01-09T08:00:00Z", "previous_for_ex_date":"2025-01-10"})
    r = registry(coverage, proof, price)
    args = dict(scope=SCOPE, registry=r, instrument="sh600000", basis_date="2025-01-10", as_of=AT, mode="FORWARD")
    result = research_factors([t], {"a":("10", "close1")}, **args)
    assert price_factor(result, "2025-01-09") == Decimal("0.9")
    assert price_factor(result, "2025-01-10") == 1
    assert result["strict_pit_allowed"] is False
    with pytest.raises(ValueError, match="FACTOR_PRICE_REVISION"):
        research_factors([t], {"a":("11", "close1")}, **args)
    future = Terms(action(available_at=None), "v1", "future")
    with pytest.raises(ValueError):
        research_factors([future], {}, **args)


def test_center_defaults_never_publish():
    manifest = {"version":"v1", "scope":"LOCAL_REAL_NON_PIT", "source":"TDX_LOCAL",
                "identities":{"sh600000":{}}, "reports":{"sh600000":{"input":1,"accepted":1}}}
    result = build_center(manifest)
    assert not result["standard_allowed"] and not result["strict_pit_allowed"]
    assert set(result["license_uses"]) == set(USES)
    assert set(result["license_uses"].values()) == {"UNKNOWN"}
    assert result["rows"][0]["levels"]["LEVEL 5"] == "UNKNOWN"
    with pytest.raises(ValueError):
        build_center(manifest, symbol="sz000001")


def test_calendar_revision_and_private_report(tmp_path):
    from pfrt.datasets.trading_calendar import compare_versions
    from pfrt.datasets.adjustment_research import save_research_report, compare_factor_reports
    old = calendars_from_data([calendar()]).get("cal", "v1")
    changed = calendar()
    changed["version"] = "v2"
    changed["entries"][1]["state"] = "HOLIDAY"
    new = calendars_from_data([changed]).get("cal", "v2")
    assert compare_versions(old, new)[0]["date"] == "2025-01-03"
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    path = private / "report.json"
    save_research_report(path, {"test": True})
    assert path.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        save_research_report(path, {"test": False})
    a = {"instrument":"sh600000", "method":"v1", "mode":"FORWARD", "basis_date":"2025-01-10", "events":[]}
    assert compare_factor_reports(a, a, ["2025-01-09"])[0]["match"]
    with pytest.raises(ValueError):
        compare_factor_reports(a, a | {"basis_date":"2025-01-11"}, ["2025-01-09"])


def test_combined_action_independent_arithmetic():
    combined = Terms(action("OTHER", cash_per_share=Decimal("1")), "v1", "combined",
                     Decimal("6"), True, Decimal("0.2"), Decimal("0.1"), Decimal("0.2"))
    # (10 - 1 + 6 * 0.2) / (1 + 0.2 + 0.1 + 0.2) / 10 = 0.68
    assert ex_multiplier(combined, "10") == Decimal("0.68")
    with pytest.raises(ValueError, match="FACTOR_UNSUPPORTED"):
        ex_multiplier(Terms(action("OTHER", cash_per_share=None), "v1", "other"), "10")


def test_suspension_is_not_market_closure():
    c = calendar()
    c["entries"][1] = {"date":"2025-01-03", "state":"TRADING_DAY", "sessions":[
        dict(start="2025-01-03T09:30:00+08:00", end="2025-01-03T15:00:00+08:00",
             timezone="Asia/Shanghai", session_id="day")]}
    c["entries"][2] = {"date":"2025-01-04", "state":"TRADING_DAY", "sessions":[
        dict(start="2025-01-04T09:30:00+08:00", end="2025-01-04T15:00:00+08:00",
             timezone="Asia/Shanghai", session_id="day")]}
    cal = calendars_from_data([c]).get("cal", "v1")
    report = calendar_report(cal, [{"trade_date":"2025-01-02"},{"trade_date":"2025-01-04"}],
                             instrument="sh600000", listed_from="2025-01-02",
                             status_by_date={"2025-01-03":"SUSPENDED"})
    assert report["suspended_dates"] == ["2025-01-03"]
    assert report["missing_candidates"] == []
    assert report["coverage"] == 1


def test_decoder_comparison_is_not_semantic_verification():
    from pfrt.datasets.tdx_spec import compare_candidate
    result = compare_candidate(struct.pack("<5IfII", 20250102, 100, 120, 90, 110, 123.5, 42, 7))
    assert result["status"] == "PASS"
    assert result["official_format"] == result["semantics"] == result["authorization"] == "UNKNOWN"


def test_other_version_does_not_override_evidence(signer):
    sign, registry, _ = signer
    current = sign("FORMAT", "s", {"complete":True})
    other = sign("FORMAT", "s", {}, version="v2", evidence_id="other")
    assert registry(current, other).verified(SCOPE, "FORMAT", "s") is not None


def test_registered_source_requires_separate_use_rights(signer):
    from pfrt.datasets.evidence_registry import SourceRegistry
    sign, registry, _ = signer
    declaration = dict(source_id="src", source_name="test", provider="test",
        source_type="LOCAL_HISTORY", acquisition_method="LOCAL", original_format="test",
        market_scope=["SSE"], security_scope="EQUITY", frequency="DAILY",
        acquisition_time="2025-01-01T00:00:00Z", source_version="v1", content_hash="0"*64,
        license_id="lic", evidence_references=["review"])
    from pfrt.datasets.trust_registry import digest
    lic = dict(holder="test", licensee="local-test", territories=["CN"], allowed_uses=["personal_local"],
               prohibited_uses=["commercial"], valid_from="2025-01-01T00:00:00Z", valid_until=None)
    r = registry(sign("SOURCE","src",{"source_sha256":digest(declaration)}), sign("LICENSE","lic",lic))
    sources = SourceRegistry(r, [(SCOPE, declaration)])
    assert sources.authorized_sources(SCOPE,"research_backtest") == {}
    assert sources.authorized_sources(SCOPE,"conversion") == {}


def test_private_evidence_configuration_rejects_public_files(tmp_path):
    from pfrt.datasets.evidence_registry import load_local_evidence
    policy = tmp_path/"policy.json"
    policy.write_text("{}")
    policy.chmod(0o644)
    with pytest.raises(PermissionError):
        load_local_evidence(tmp_path/"bundle.json", policy, tmp_path)


def test_operation_authorization_and_cli_do_not_write_without_rights(tmp_path):
    from pfrt.datasets.operation_authorization import require_operation, AuthorizedImportHandler
    from types import SimpleNamespace
    import subprocess, sys
    with pytest.raises(PermissionError):
        require_operation(None, "raw", "a"*64, "persistence")
    handler = AuthorizedImportHandler(SimpleNamespace(sources=None), None)
    result = handler.execute({"raw_version":"a"*64}, None)
    assert result.status == "failed" and result.code == "IMPORT_AUTHORIZATION_UNKNOWN"
    target = tmp_path/"experimental"
    cmd = [sys.executable, "-m", "pfrt.datasets.experimental_cli", "--root", str(target),
           "import", "--raw-root", str(tmp_path/"raw"), "--raw-version", "a"*64,
           "--identities", str(tmp_path/"identities.json"), "--symbol", "sh600000"]
    assert subprocess.run(cmd, capture_output=True).returncode != 0
    assert not target.exists()
