"""Generated Raw data only; no local authorization or real evidence is fabricated."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

from pfrt.datasets.day_store import ingest
from pfrt.datasets.financial_evidence_audit import audit_scope, float32_ulp, plan_comparison, raw_observations
from pfrt.datasets.tdx import DAY


def test_float32_spacing_is_not_a_unit():
    assert float32_ulp(0.0)==2**-149
    assert float32_ulp(1.0)==2**-23
    assert float32_ulp(2.0)==2**-22
    assert float32_ulp(float("nan")) is None
    assert float32_ulp(float("inf")) is None


def test_structural_observation_does_not_infer_units_or_suspensions():
    rows=[dict(trade_date=20250102,open_raw=100,high_raw=110,low_raw=90,close_raw=105,
               amount_raw=1000.0,volume_raw=100,quality="UNCHECKED_UNITS")]*2
    observed,counts,dates=raw_observations(rows,"2025-01-01","2025-01-06")
    assert observed["records_in_range"]==2
    assert counts["duplicate_date"]==1
    assert counts["quality_UNCHECKED_UNITS"]==2
    plan=plan_comparison("XSHG","2025-01-01","2025-01-06",dates)
    assert plan["outcomes"]["UNEXPLAINED_MISSING"]==2
    assert not plan["suspension_inferred"] and not plan["actual_calendar_verified"]
    unknown=plan_comparison("XSHG","2001-01-01","2001-01-02",set())
    assert unknown["outcomes"]=={"CALENDAR_UNKNOWN":2}


def test_raw_scope_and_missing_symbol_are_blocked(tmp_path):
    source=tmp_path/"source";source.mkdir()
    (source/"sh600000.day").write_bytes(DAY.pack(20250102,100,110,90,105,1000.,100,0))
    root=tmp_path/"raw"
    version=ingest(source,root)["version"]
    report=audit_scope(root,version,"sh600000","2025-01-02","2025-01-03",pit=True,decision_time="15:30:00")
    assert report["eligibility"]=="BLOCKED"
    assert report["observation"]["records_in_range"]==1
    assert set(report["field_semantics"].values())=={"NOT VERIFIED"}
    assert report["authorization"]=="NOT VERIFIED"
    assert report["decision_time"]=="15:30:00"
    assert not report["execution_allowed"] and not report["standard_allowed"]
    missing=audit_scope(root,version,"sz000001","2025-01-02","2025-01-03")
    assert missing["eligibility"]=="BLOCKED"
    assert missing["observation"]["records_in_range"]==0
    with pytest.raises(ValueError,match="AUDIT_SYMBOL"):
        audit_scope(root,version,"600000","2025-01-02","2025-01-03")
    with pytest.raises(ValueError,match="AUDIT_RANGE"):
        audit_scope(root,version,"sh600000","2024-01-01","2025-12-31")
    with pytest.raises(ValueError,match="AUDIT_DECISION_TIME"):
        audit_scope(root,version,"sh600000","2025-01-02","2025-01-03",pit=True)
    with pytest.raises(ValueError,match="AUDIT_DECISION_TIME"):
        audit_scope(root,version,"sh600000","2025-01-02","2025-01-03",decision_time="15:30:00")


def test_notice_candidate_cannot_authorize_history(tmp_path):
    source=tmp_path/"source";source.mkdir()
    (source/"sz300630.day").write_bytes(DAY.pack(20250107,100,110,90,105,1000.,100,0))
    root=tmp_path/"raw";version=ingest(source,root)["version"]
    candidate=dict(exchange="XSHE",code="300630",source_url="https://example.invalid/notice",
        retrieved_at="2026-01-01T00:00:00Z",events=[dict(type="RESUMED",effective_date="2025-01-07",
        announcement_date="2025-01-06")])
    report=audit_scope(root,version,"sz300630","2025-01-06","2025-01-10",candidates=[candidate])
    assert report["notice_candidates"][0]["raw_date_observed"]
    assert report["eligibility"]=="BLOCKED"
    assert report["dimensions"]["SUSPENSION"]["status"]=="NOT VERIFIED"


def test_cli_private_output_is_exclusive(tmp_path):
    source=tmp_path/"source";source.mkdir()
    (source/"sh600000.day").write_bytes(DAY.pack(20250102,100,110,90,105,1000.,100,0))
    root=tmp_path/"raw";version=ingest(source,root)["version"]
    private=tmp_path/"private";private.mkdir(mode=0o700)
    output=private/"audit.json"
    script=Path(__file__).resolve().parents[3]/"scripts/acceptance/review_m22_financial_evidence.py"
    args=[sys.executable,str(script),"--authorized-local","--raw-root",str(root),"--version",version,
          "--private-output",str(output),"--case","sh600000,2025-01-02,2025-01-03"]
    result=subprocess.run(args,capture_output=True,text=True,check=True)
    assert json.loads(result.stdout)["eligibility"]=={"BLOCKED":1}
    assert output.stat().st_mode&0o777==0o600
    body=json.loads(output.read_text())
    from pfrt.datasets.trust_registry import digest
    assert body["output_sha256"]==digest({k:v for k,v in body.items() if k!="output_sha256"})
    before=output.read_bytes()
    assert subprocess.run(args,capture_output=True).returncode!=0
    assert output.read_bytes()==before


def test_unbound_bar_claims_cannot_verify_fields(tmp_path,monkeypatch):
    from pfrt.datasets import financial_evidence_audit as audit
    source=tmp_path/"source";source.mkdir()
    (source/"sh600000.day").write_bytes(DAY.pack(20250102,100,110,90,105,1000.,100,0))
    root=tmp_path/"raw";version=ingest(source,root)["version"]
    monkeypatch.setattr(audit,"evaluate",lambda *a,**k:dict(
        results=[dict(status="PASS",dimensions={"BAR":{"status":"PASS"}})],
        gaps=[{"dependency":"BAR_FINGERPRINT"}],warnings=[],report_sha256="b"*64))
    result=audit.audit_scope(root,version,"sh600000","2025-01-02","2025-01-03")
    assert result["eligibility"]=="BLOCKED" and result["bar_binding"]=="NOT VERIFIED"
    assert set(result["field_semantics"].values())=={"NOT VERIFIED"}
    from pfrt.datasets.trust_registry import digest
    assert result["audit_sha256"]==digest({k:v for k,v in result.items() if k!="audit_sha256"})
    assert result["research_report_sha256"]=="b"*64


def test_cli_rejects_worktree_and_evidence_outputs(tmp_path):
    private=tmp_path/"private";private.mkdir(mode=0o700)
    worktree=private/"worktree";worktree.mkdir(mode=0o700)
    (worktree/".git").write_text("gitdir: example")
    candidates=private/"candidates";candidates.mkdir(mode=0o700)
    script=Path(__file__).resolve().parents[3]/"scripts/acceptance/review_m22_financial_evidence.py"
    common=[sys.executable,str(script),"--authorized-local","--raw-root",str(tmp_path/"raw"),
            "--version","a"*64,"--case","sh600000,2025-01-02,2025-01-03"]
    result=subprocess.run(common+["--private-output",str(worktree/"report.json")],capture_output=True)
    assert result.returncode and not (worktree/"report.json").exists()
    result=subprocess.run(common+["--private-output",str(candidates/"report.json"),
                                 "--candidate-directory",str(candidates)],capture_output=True)
    assert result.returncode and not (candidates/"report.json").exists()
    bundle=private/"bundle";policy=private/"policy";bundle.touch();policy.touch()
    result=subprocess.run(common+["--private-output",str(candidates/"report.json"),
        "--evidence-bundle",str(bundle),"--evidence-policy",str(policy),"--evidence-root",str(candidates)],
        capture_output=True)
    assert result.returncode and not (candidates/"report.json").exists()
    result=subprocess.run(common+["--private-output",str(private/"report.json"),"--pit"],capture_output=True)
    assert result.returncode and not (private/"report.json").exists()
