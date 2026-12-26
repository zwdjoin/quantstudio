from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import re
import stat

import pytest

from pfrt.datasets.audit_batch import create_existing_tdx_batch
from pfrt.datasets.record_fingerprints import create_private_record_fingerprints
from pfrt.datasets.standard_model import Instrument, InstrumentAlias, InstrumentName, validate_instrument_set
from pfrt.datasets.tdx import DAY
from pfrt.datasets.tdx_semantics import (
    EvidenceStatus, FieldEvidence, IdentityClaim, IdentityEvidenceLevel,
    classify_calendar_observation, daily_field_report, evaluate_research_scope,
    identity_coverage, resolve_field, resolve_identity,
)


def instrument(instrument_id, symbol, market="XSHG", start="2020-01-01", end=None, name="Synthetic Co"):
    return Instrument(
        instrument_id=instrument_id, market_id=market, security_type="EQUITY", currency="CNY",
        listing_date=start, delisting_date=end, status="DELISTED" if end else "ACTIVE", name=name,
        aliases=(InstrumentAlias(symbol, market, start, end, "authorized-registry"),),
        names=(InstrumentName(name, start, end),),
    )


def test_identity_requires_evidence_and_exact_historical_interval():
    old = instrument("INS_OLD", "600001", end="2024-01-01", name="Former Name")
    current = instrument("INS_CURRENT", "600001", start="2024-01-01", name="Current Name")
    assert validate_instrument_set((old, current)) == (old, current)
    claims = (
        IdentityClaim("sh600001", EvidenceStatus.VERIFIED, IdentityEvidenceLevel.OFFICIAL_PRIMARY,
                      "exchange-registry", "ev-old", old, "2020-01-01", "2024-01-01"),
        IdentityClaim("sh600001", EvidenceStatus.VERIFIED, IdentityEvidenceLevel.OFFICIAL_PRIMARY,
                      "exchange-registry", "ev-current", current, "2024-01-01"),
    )
    old_resolution = resolve_identity("sh600001", "2023-12-31", claims)
    assert old_resolution.instrument.instrument_id == "INS_OLD"
    assert old_resolution.claims[0].source_id == "exchange-registry"
    assert old_resolution.claims[0].evidence_level is IdentityEvidenceLevel.OFFICIAL_PRIMARY
    assert old_resolution.claims[0].valid_to == "2024-01-01"
    assert resolve_identity("sh600001", "2024-01-01", claims).instrument.instrument_id == "INS_CURRENT"
    assert resolve_identity("sh600001", "2019-12-31", claims).status is EvidenceStatus.UNKNOWN
    assert resolve_identity("600001", "2024-01-02", claims).status is EvidenceStatus.UNKNOWN


def test_filename_only_and_conflicting_identity_claims_fail_closed():
    candidate = IdentityClaim("sh600001", EvidenceStatus.PARTIALLY_VERIFIED,
                              IdentityEvidenceLevel.LOCAL_FILENAME)
    assert resolve_identity("sh600001", "2024-01-02", [candidate]).instrument is None
    a, b = instrument("INS_A", "600001"), instrument("INS_B", "600001")
    claims = [
        IdentityClaim("sh600001", EvidenceStatus.VERIFIED, IdentityEvidenceLevel.OFFICIAL_PRIMARY,
                      "source-a", "ev-a", a, "2020-01-01"),
        IdentityClaim("sh600001", EvidenceStatus.VERIFIED, IdentityEvidenceLevel.OFFICIAL_PRIMARY,
                      "source-b", "ev-b", b, "2020-01-01"),
    ]
    assert resolve_identity("sh600001", "2024-01-02", claims).status is EvidenceStatus.CONFLICTED
    coverage = identity_coverage(["sh600001", "sz600001"], "2024-01-02", claims)
    assert coverage["status_counts"]["VERIFIED"] == 0
    assert coverage["status_counts"]["UNKNOWN"] == 1
    assert coverage["status_counts"]["CONFLICTED"] == 1
    with pytest.raises(ValueError, match="VERIFIED_IDENTITY_EVIDENCE_REQUIRED"):
        IdentityClaim("sh600001", EvidenceStatus.VERIFIED, IdentityEvidenceLevel.LOCAL_FILENAME,
                      "filename", "filename-only", a, "2020-01-01")


def test_field_evidence_is_exact_scope_and_does_not_promote_other_fields_or_symbols():
    evidence = [FieldEvidence("tdx", "raw-v1", "INS_A", "close", EvidenceStatus.PARTIALLY_VERIFIED,
                              ("sample-close",), "2020-01-01", unit="CNY", scale="1/100", precision=2)]
    close = resolve_field("tdx", "raw-v1", "INS_A", "close", "2024-01-02", evidence)
    other_symbol = resolve_field("tdx", "raw-v1", "INS_B", "close", "2024-01-02", evidence)
    other_version = resolve_field("tdx", "raw-v2", "INS_A", "close", "2024-01-02", evidence)
    assert close.status is EvidenceStatus.PARTIALLY_VERIFIED
    assert other_symbol.status is EvidenceStatus.UNKNOWN
    assert other_version.status is EvidenceStatus.UNKNOWN
    report = daily_field_report("tdx", "raw-v1", "INS_A", "2024-01-02", evidence)
    assert report["fields"]["close"]["status"] == "PARTIALLY_VERIFIED"
    assert report["fields"]["volume"]["status"] == "UNKNOWN"
    assert report["all_fields_verified"] is False
    assert report["standard_allowed"] is False and report["strict_pit_allowed"] is False


def test_verified_units_precision_and_price_basis_require_field_specific_evidence():
    with pytest.raises(ValueError, match="VERIFIED_UNIT_REQUIRED"):
        FieldEvidence("tdx", "raw-v1", "INS_A", "volume", EvidenceStatus.VERIFIED,
                      ("official-volume",), "2020-01-01", unit="shares")
    with pytest.raises(ValueError, match="VERIFIED_DATE_ENCODING_REQUIRED"):
        FieldEvidence("tdx", "raw-v1", "INS_A", "trade_date", EvidenceStatus.VERIFIED,
                      ("date-evidence",), "2020-01-01")
    with pytest.raises(ValueError, match="VERIFIED_PRICE_SEMANTICS_REQUIRED"):
        FieldEvidence("tdx", "raw-v1", "INS_A", "close", EvidenceStatus.VERIFIED,
                      ("independent-price",), "2020-01-01", unit="CNY")
    with pytest.raises(ValueError, match="VERIFIED_PRICE_BASIS_REQUIRED"):
        FieldEvidence("tdx", "raw-v1", "INS_A", "price_basis", EvidenceStatus.VERIFIED,
                      ("price-basis",), "2020-01-01")


def test_calendar_missing_record_is_not_suspension_and_unknown_calendar_stays_unknown():
    assert classify_calendar_observation("TRADING_DAY", False) == "MISSING_MARKET_RECORD"
    assert classify_calendar_observation("UNKNOWN", False) == "UNKNOWN"
    assert classify_calendar_observation("HOLIDAY", False) == "NON_TRADING_DAY"
    assert classify_calendar_observation("HOLIDAY", True) == "CONFLICTED"


def test_research_scope_requires_only_declared_fields_and_never_grants_execution_or_pit():
    identity = resolve_identity("sh600001", "2024-01-03", (
        IdentityClaim("sh600001", EvidenceStatus.VERIFIED, IdentityEvidenceLevel.OFFICIAL_PRIMARY,
                      "exchange-master", "master-row", instrument("INS_A", "600001"), "2020-01-01"),
    ))
    evidence = (
        FieldEvidence("tdx", "raw-v1", "INS_A", "trade_date", EvidenceStatus.VERIFIED,
                      ("date-evidence",), "2020-01-01", representation="yyyymmdd-int"),
        FieldEvidence("tdx", "raw-v1", "INS_A", "close", EvidenceStatus.VERIFIED,
                      ("price-evidence",), "2020-01-01", unit="CNY", scale="1/100", precision=2),
    )
    result = evaluate_research_scope(
        source_id="tdx", dataset_version="raw-v1", instrument_id="INS_A",
        start="2024-01-02", end="2024-01-03", required_fields=("trade_date", "close"),
        evidence=evidence, identity=identity, calendar_status=EvidenceStatus.VERIFIED,
        source_status=EvidenceStatus.VERIFIED, authorization_status=EvidenceStatus.VERIFIED,
        price_basis="UNADJUSTED")
    assert result["status"] == "ELIGIBLE_FOR_REVIEW"
    assert result["field_status"] == {"close": "VERIFIED", "trade_date": "VERIFIED"}
    assert result["standard_allowed"] is False
    assert result["strict_pit_allowed"] is False
    assert result["backtest_execution_allowed"] is False


def test_research_scope_blocks_unknown_volume_and_quarantined_dates():
    identity = resolve_identity("sh600001", "2024-01-03", (
        IdentityClaim("sh600001", EvidenceStatus.VERIFIED, IdentityEvidenceLevel.OFFICIAL_PRIMARY,
                      "exchange-master", "master-row", instrument("INS_A", "600001"), "2020-01-01"),
    ))
    evidence = (FieldEvidence("tdx", "raw-v1", "INS_A", "close", EvidenceStatus.VERIFIED,
                              ("price-evidence",), "2020-01-01", unit="CNY", scale="1/100", precision=2),)
    result = evaluate_research_scope(
        source_id="tdx", dataset_version="raw-v1", instrument_id="INS_A",
        start="2024-01-02", end="2024-01-03", required_fields=("close", "volume"),
        evidence=evidence, identity=identity, calendar_status=EvidenceStatus.UNKNOWN,
        source_status=EvidenceStatus.VERIFIED, authorization_status=EvidenceStatus.VERIFIED,
        quarantined_dates=("2024-01-03",))
    assert result["status"] == "BLOCKED"
    assert {item["dimension"] for item in result["blockers"]} == {"field", "calendar", "quarantine"}
    assert result["standard_allowed"] is False
    assert result["strict_pit_allowed"] is False


def test_research_scope_checks_every_date_and_detects_evidence_gap():
    identity = resolve_identity("sh600001", "2024-01-03", (
        IdentityClaim("sh600001", EvidenceStatus.VERIFIED, IdentityEvidenceLevel.OFFICIAL_PRIMARY,
                      "exchange-master", "master-row", instrument("INS_A", "600001"), "2020-01-01"),
    ))
    evidence = (FieldEvidence("tdx", "raw-v1", "INS_A", "close", EvidenceStatus.VERIFIED,
                              ("price-evidence",), "2024-01-02", effective_to="2024-01-03",
                              unit="CNY", scale="1/100", precision=2),)
    result = evaluate_research_scope(
        source_id="tdx", dataset_version="raw-v1", instrument_id="INS_A",
        start="2024-01-02", end="2024-01-03", required_fields=("close",),
        evidence=evidence, identity=identity, calendar_status=EvidenceStatus.VERIFIED,
        source_status=EvidenceStatus.VERIFIED, authorization_status=EvidenceStatus.VERIFIED)
    assert result["status"] == "BLOCKED"
    assert result["field_status"]["close"] == "UNKNOWN"


def test_research_scope_rejects_empty_or_unsupported_field_sets():
    identity = resolve_identity("unknown", "2024-01-03", ())
    for fields in ((), ("mystery_field",)):
        with pytest.raises(ValueError, match="RESEARCH_REQUIRED_FIELDS"):
            evaluate_research_scope(
                source_id="tdx", dataset_version="raw-v1", instrument_id="INS_A",
                start="2024-01-02", end="2024-01-03", required_fields=fields,
                evidence=(), identity=identity, calendar_status=EvidenceStatus.UNKNOWN,
                source_status=EvidenceStatus.UNKNOWN, authorization_status=EvidenceStatus.UNKNOWN)


def _write_json(path: Path, content: dict):
    path.write_text(json.dumps(content), encoding="utf-8")
    path.chmod(0o600)


def test_private_audit_batch_links_without_mutating_inputs_and_is_owner_only(tmp_path):
    repo = tmp_path / "repo"
    private = tmp_path / "private"
    repo.mkdir(); private.mkdir(mode=0o700)
    private.chmod(0o700)
    imported = private / "import.json"
    audited = private / "row-audit.json"
    output = private / "batch.json"
    _write_json(imported, {"created_at_utc": "2026-12-26T15:00:00Z",
                           "source_inventory_created_at_utc": "2026-12-26T14:59:00Z",
                           "import_result": {"version": "v1", "files": 2, "records": 7,
                                             "partitions": 1, "quarantined": 1}})
    _write_json(audited, {"status": "PASS", "version": "v1", "imported_files": 2,
                          "records_compared": 7, "row_differences": 0,
                          "standard_allowed": False, "strict_pit_allowed": False})
    before = (imported.read_bytes(), audited.read_bytes())
    batch = create_existing_tdx_batch(imported, audited, output, repo_root=repo,
                                      audit_commit="a" * 40,
                                      now=datetime(2026, 12, 26, tzinfo=timezone.utc))
    assert batch["audit_batch_id"].startswith("tdx-raw-")
    assert batch["original_reports_unchanged"] is True
    assert (imported.read_bytes(), audited.read_bytes()) == before
    assert stat.S_IMODE(output.stat().st_mode) == 0o600
    assert json.loads(output.read_text())["audit_batch_id"] == batch["audit_batch_id"]


def test_private_audit_batch_rejects_mismatched_or_repo_local_evidence(tmp_path):
    repo = tmp_path / "repo"; private = tmp_path / "private"
    repo.mkdir(); private.mkdir(mode=0o700); private.chmod(0o700)
    imported, audited = private / "i.json", private / "a.json"
    _write_json(imported, {"created_at_utc": "2026-12-26T15:00:00Z",
                           "import_result": {"version": "v1", "files": 2, "records": 7,
                                             "partitions": 1, "quarantined": 1}})
    _write_json(audited, {"status": "PASS", "version": "v2", "imported_files": 2,
                          "records_compared": 7, "row_differences": 0,
                          "standard_allowed": False, "strict_pit_allowed": False})
    with pytest.raises(ValueError, match="AUDIT_REPORTS_DO_NOT_MATCH"):
        create_existing_tdx_batch(imported, audited, private / "batch.json", repo_root=repo,
                                  audit_commit="a" * 40)
    with pytest.raises(ValueError, match="AUDIT_ARTIFACT_MUST_BE_PRIVATE"):
        create_existing_tdx_batch(repo / "not-created.json", audited, private / "batch2.json",
                                  repo_root=repo, audit_commit="a" * 40)


def test_public_audit_summaries_share_batch_id_and_exclude_private_fingerprints():
    root = Path(__file__).resolve().parents[3] / "docs/quality/data-inventory"
    reports = [root / name for name in ("DATA-INVENTORY-SUMMARY.md", "RAW-INGEST-ACCEPTANCE.md",
                                       "DATA-QUALITY-SUMMARY.md")]
    texts = [path.read_text(encoding="utf-8") for path in reports]
    ids = [{part for part in text.split() if part.startswith("`tdx-raw-")} for text in texts]
    assert ids[0] == ids[1] == ids[2] == {"`tdx-raw-4365352c437445d0b235dd33da879812`"}
    for text in texts:
        assert "/Users/" not in text
        assert not re.search(r"\b[a-f0-9]{64}\b", text)


def test_private_record_fingerprints_bind_exact_source_bytes_and_batch(tmp_path):
    repo = tmp_path / "repo"; private = tmp_path / "private"; source = tmp_path / "source"
    repo.mkdir(); private.mkdir(mode=0o700); private.chmod(0o700); source.mkdir()
    symbol = "sh000001"
    raw = DAY.pack(20240102, 100, 110, 90, 105, 12.5, 200, 7) + DAY.pack(20240103, 105, 115, 100, 110, 13.5, 300, 8)
    source_file = source / "sh000001.day"; source_file.write_bytes(raw)
    report = private / "row-audit.json"
    _write_json(report, {"status": "PASS", "row_differences": 0, "imported_files": 1,
                         "records_compared": 2, "file_results": {symbol: {
                             "status": "PASS", "relative_path": "sh000001.day",
                             "source_sha256": hashlib.sha256(raw).hexdigest(), "records": 2}}})
    artifact, manifest = private / "rows.jsonl.gz", private / "fingerprints.json"
    result = create_private_record_fingerprints(source, report, artifact, manifest,
                                                repo_root=repo,
                                                audit_batch_id="tdx-raw-" + "a" * 32)
    with gzip.open(artifact, "rt", encoding="utf-8") as stream:
        rows = [json.loads(line) for line in stream]
    assert rows[0]["audit_batch_id"] == result["audit_batch_id"]
    assert [row["source_row"] for row in rows[1:]] == [0, 1]
    assert [row["record_sha256"] for row in rows[1:]] == [
        hashlib.sha256(raw[:DAY.size]).hexdigest(), hashlib.sha256(raw[DAY.size:]).hexdigest()]
    assert stat.S_IMODE(artifact.stat().st_mode) == stat.S_IMODE(manifest.stat().st_mode) == 0o600
    with pytest.raises(FileExistsError, match="FINGERPRINT_OUTPUT_EXISTS"):
        create_private_record_fingerprints(source, report, artifact, manifest, repo_root=repo,
                                            audit_batch_id=result["audit_batch_id"])


def test_private_record_fingerprints_reject_changed_source_and_remove_partial_output(tmp_path):
    repo = tmp_path / "repo"; private = tmp_path / "private"; source = tmp_path / "source"
    repo.mkdir(); private.mkdir(mode=0o700); private.chmod(0o700); source.mkdir()
    original = DAY.pack(20240102, 100, 110, 90, 105, 12.5, 200, 7)
    source_file = source / "sh000001.day"; source_file.write_bytes(original)
    report = private / "row-audit.json"
    _write_json(report, {"status": "PASS", "row_differences": 0, "imported_files": 1,
                         "records_compared": 1, "file_results": {"sh000001": {
                             "status": "PASS", "relative_path": "sh000001.day",
                             "source_sha256": hashlib.sha256(original).hexdigest(), "records": 1}}})
    source_file.write_bytes(DAY.pack(20240102, 101, 110, 90, 105, 12.5, 200, 7))
    artifact, manifest = private / "rows.jsonl.gz", private / "fingerprints.json"
    with pytest.raises(ValueError, match="FINGERPRINT_SOURCE_MISMATCH"):
        create_private_record_fingerprints(source, report, artifact, manifest, repo_root=repo,
                                            audit_batch_id="tdx-raw-" + "a" * 32)
    assert not artifact.exists() and not manifest.exists()
