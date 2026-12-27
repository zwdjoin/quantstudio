"""Synthetic diagnostic fixtures; no private market data."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys

import pytest
from pfrt.datasets.blocker_diagnostics import diagnose, public_summary
from pfrt.datasets.trust_registry import digest


def fixture_report():
    rows=[]
    for i in range(3):
        row=dict(symbol=f"sh60000{i}",start="2025-01-02",end="2025-01-10",
            scope_version="a"*64,research_report_sha256="b"*64,
            eligibility="BLOCKED",dimensions={"IDENTITY":{"status":"NOT VERIFIED"}},
            field_semantics={"open":"NOT VERIFIED"},
            observation={"records_in_range":2},structural_counts={},
            planned_calendar={"outcomes":{"UNEXPLAINED_MISSING":0}},
            notice_candidates=[{"raw_date_observed":i==1}],
            authorization="NOT VERIFIED",pit_requested=True,decision_time="15:30:00",warnings=[],
            execution_allowed=False,standard_allowed=False,
            gaps=[dict(dependency="AUTHORIZATION",status="BLOCKED",reason="AUTHORIZATION_UNKNOWN",
                       start="2025-01-02",end="2025-01-10",evidence=[])])
        row["audit_sha256"]=digest(row)
        rows.append(row)
    report=dict(classification="LOCAL_PRIVATE_DIAGNOSTIC",results=rows,research_execution_allowed=False)
    return report|{"output_sha256":digest(report)}


def test_diagnosis_preserves_blockers_and_redacts():
    result=diagnose(fixture_report())
    assert result["investigation_candidates"][0]=="S2"
    assert result["shared_blockers"]=={"AUTHORIZATION":3}
    assert all(r["eligibility"]=="BLOCKED" for r in result["cases"])
    assert result["diagnostic_sha256"]==digest({k:v for k,v in result.items() if k!="diagnostic_sha256"})
    public=json.dumps(public_summary(result))
    assert "sh60000" not in public and "2025-01" not in public and "a"*64 not in public
    assert not result["execution_allowed"] and not result["standard_allowed"]


def test_integrity_and_authority_fail_closed():
    report=fixture_report()
    bad=deepcopy(report)
    bad["results"][0]["eligibility"]="PASS"
    with pytest.raises(ValueError,match="DIAGNOSTIC_INTEGRITY"):
        diagnose(bad)
    bad["output_sha256"]=digest({k:v for k,v in bad.items() if k!="output_sha256"})
    with pytest.raises(ValueError,match="DIAGNOSTIC_INTEGRITY"):
        diagnose(bad)
    bad=deepcopy(report)
    bad["results"][0]["execution_allowed"]=True
    r=bad["results"][0];r["audit_sha256"]=digest({k:v for k,v in r.items() if k!="audit_sha256"})
    bad["output_sha256"]=digest({k:v for k,v in bad.items() if k!="output_sha256"})
    with pytest.raises(ValueError,match="DIAGNOSTIC_AUTHORITY"):
        diagnose(bad)


def test_cli_private_output_exclusive(tmp_path):
    private=tmp_path/"private";private.mkdir(mode=0o700)
    src=private/"input.json";src.write_text(json.dumps(fixture_report()))
    output=private/"result.json"
    script=Path(__file__).resolve().parents[3]/"scripts/acceptance/diagnose_m23_blockers.py"
    args=[sys.executable,str(script),"--input",str(src),"--private-output",str(output)]
    run=subprocess.run(args,capture_output=True,text=True,check=True)
    assert len(json.loads(run.stdout)["cases"])==3
    assert output.stat().st_mode&0o777==0o600
    original=output.read_bytes()
    assert subprocess.run(args,capture_output=True).returncode!=0
    assert output.read_bytes()==original
    assert subprocess.run(args[:-1]+[str(Path(__file__).resolve().parent/"private.json")],
                          capture_output=True).returncode!=0
