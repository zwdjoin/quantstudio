import json
import os
from pathlib import Path
import subprocess
import sys

from scripts.acceptance.review_m16_identity_candidates import review


def test_conflicts_unknowns_and_prelisting_are_classified_without_promotion():
    rows = [
        {"source_file_id": "sh000011", "candidate_code": "000011", "status": "CONFLICT",
         "conflict_reason": "FILE_VENUE_HINT_DISAGREES_WITH_SOURCE",
         "candidates": [{"exchange": "SZSE", "evidence_id": "ev-a"}]},
        {"source_file_id": "sz000012", "candidate_code": "000012", "status": "UNKNOWN", "candidates": []},
        {"source_file_id": "sz159001", "candidate_code": "159001",
         "status": "MANUAL_REVIEW_PRE_LISTING_RECORDS",
         "range_check": {"first_date": "2020-01-01", "listed_date": "2020-01-20"},
         "candidates": [{"instrument_type": "ETF", "evidence_id": "ev-b"}]},
    ]
    summary, detail = review(rows, "2026-12-27")
    assert summary["status_counts"] == {
        "CONFLICT": 1, "MANUAL_REVIEW_PRE_LISTING_RECORDS": 1, "UNKNOWN": 1}
    assert summary["conflict_classification"][0]["file_venue_hint"] == "SSE"
    assert summary["conflict_classification"][0]["source_exchanges"] == "SZSE"
    assert summary["unknown"]["candidate_count_distribution"] == {"0": 1}
    assert summary["prelisting_review"]["type_and_gap_distribution"] == [
        {"instrument_type": "ETF", "gap": "8_TO_90_DAYS", "count": 1}]
    assert summary["automatic_identity_promotions"] == 0
    assert len(detail) == 3


def test_prelisting_claims_without_valid_dates_fail():
    row = {"source_file_id": "sh123456", "candidate_code": "123456",
           "status": "MANUAL_REVIEW_PRE_LISTING_RECORDS", "range_check": {
               "first_date": "2024-02-30", "listed_date": "2024-03-01"}, "candidates": []}
    try:
        review([row], "2026-12-27")
    except ValueError:
        pass
    else:
        raise AssertionError("invalid date must not be classified")


def test_private_cli_refuses_repository_output_and_sets_owner_only_modes(tmp_path):
    root = Path(__file__).resolve().parents[3]
    candidate = tmp_path / "candidate.jsonl"
    candidate.write_text(json.dumps({"source_file_id": "sz000001", "candidate_code": "000001",
                                     "status": "UNKNOWN", "candidates": []}) + "\n")
    private = tmp_path / "private"
    script = root / "scripts/acceptance/review_m16_identity_candidates.py"
    result = subprocess.run([sys.executable, str(script), str(candidate), "--as-of", "2026-12-27",
                             "--output-dir", str(private)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert os.stat(private).st_mode & 0o777 == 0o700
    assert os.stat(private / "summary.json").st_mode & 0o777 == 0o600
    assert os.stat(private / "review-items.jsonl").st_mode & 0o777 == 0o600
    assert json.loads((private / "summary.json").read_text())["unknown"]["count"] == 1


def test_private_cli_rejects_repository_and_existing_output(tmp_path):
    root = Path(__file__).resolve().parents[3]
    candidate = tmp_path / "candidate.jsonl"
    candidate.write_text("{}\n")
    script = root / "scripts/acceptance/review_m16_identity_candidates.py"
    repo_output = root / "m16-private-test-output-must-not-exist"
    result = subprocess.run([sys.executable, str(script), str(candidate), "--as-of", "2026-12-27",
                             "--output-dir", str(repo_output)], capture_output=True, text=True)
    assert result.returncode != 0
    existing = tmp_path / "existing"
    existing.mkdir()
    result = subprocess.run([sys.executable, str(script), str(candidate), "--as-of", "2026-12-27",
                             "--output-dir", str(existing)], capture_output=True, text=True)
    assert result.returncode != 0
