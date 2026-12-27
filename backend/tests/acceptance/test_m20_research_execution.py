"""Synthetic orchestration tests. Signed replay and financial mechanics are tested separately."""
from copy import deepcopy

import pytest

from pfrt.datasets import research_execution as execution
from pfrt.datasets.trust_registry import digest


def setup_case(monkeypatch):
    definition=dict(version="scope-v",data_version="a"*64,start="2025-01-02",end="2025-01-03",
        decision_time="16:00:00",pit=True,price_basis="RAW",fields=["close"],
        markets=["XSHG"],security_types=["EQUITY"],frequency="DAY",
        universe=dict(kind="HISTORICAL_WITH_DELISTED",version="pool-v",
            members=[{"symbol":"sh600000","from":"2025-01-02","until":"2025-01-04"}]),
        dependencies=dict(mode="BACKTEST",required=["actions"],optional=[],conditional={}))
    report=dict(definition=definition,status="PASS",dependencies=dict(
        required=["actions","suspensions","availability"]),evidence_versions={"BAR":"bar-v"},
        authorized_source_versions={"TDX_LOCAL":"v"})
    report["report_sha256"]=digest(report)
    snapshot=dict(snapshot_id="b"*64,report=report)
    records=[{"record_id":"synthetic"}]
    spec=dict(run_id="run",instrument="sh600000",start=definition["start"],end=definition["end"],
        data_version=definition["data_version"],research_report_sha256=report["report_sha256"],
        execution_model=execution.MODEL,replay_sha256=digest(records),
        sessions=[dict(decision_at="2025-01-02T16:00:00+08:00")],
        formula="MA(C,2)",initial_cash="10000",quantity=100,commission_per_fill="1",
        slippage_bps="10",buy_fee_bps="2",sell_fee_bps="5")
    class Catalog:
        def backtest_run(self,scope,run_id):
            if run_id!="run":raise ValueError()
            return spec
        def replay_records(self,scope):return records
    class Sources:
        def authorized_sources(self,scope,use):return {"TDX_LOCAL":"v"}
    monkeypatch.setattr(execution,"observe_experimental",lambda *a,**k:{"observed":True})
    monkeypatch.setattr(execution,"evaluate",lambda *a,**k:deepcopy(report))
    monkeypatch.setattr(execution,"historical_backtest",lambda **kw:dict(status="RESEARCH_ONLY",
        result=dict(formula_engine="test",metrics=dict(return_fraction="0"))))
    args=dict(snapshot=snapshot,run_id="run",parameters=None,store=object(),registry=object(),
              sources=Sources(),catalog=Catalog())
    return args,spec,report


def test_scope_revalidation_binding_and_determinism(monkeypatch):
    args,spec,report=setup_case(monkeypatch)
    first=execution.execute_research(**args)
    assert first["status"]=="RESEARCH_ONLY"
    assert first==execution.execute_research(**args)
    assert first["strict_pit_allowed"] is False
    changed=execution.execute_research(**(args|{"parameters":{"quantity":200}}))
    assert changed["result_hash"]!=first["result_hash"]
    assert execution.execute_research(**(args|{"parameters":{"sessions":[]}}))["reason"]=="BACKTEST_PARAMETERS"
    spec["replay_sha256"]="c"*64
    assert execution.execute_research(**args)["reason"]=="BACKTEST_REPLAY_BINDING"


def test_stale_or_forged_evidence_cannot_execute(monkeypatch):
    args,spec,report=setup_case(monkeypatch)
    monkeypatch.setattr(execution,"evaluate",lambda *a,**k:report|{"status":"BLOCKED"})
    assert execution.execute_research(**args)["reason"]=="RESEARCH_EVIDENCE_CHANGED"
    args["snapshot"]["report"]["status"]="BLOCKED"
    assert execution.execute_research(**args)["reason"]=="SNAPSHOT_INTEGRITY"


def test_unauthorized_and_scope_mismatch(monkeypatch):
    args,spec,report=setup_case(monkeypatch)
    assert execution.execute_research(**(args|{"sources":None}))["reason"]=="RESEARCH_AUTHORIZATION_UNKNOWN"
    spec["instrument"]="sz000001"
    assert execution.execute_research(**args)["reason"]=="BACKTEST_SCOPE_BINDING"


def test_private_append_only_results(monkeypatch,tmp_path):
    args,_,_=setup_case(monkeypatch)
    result=execution.execute_research(**args)
    root=tmp_path/"private";root.mkdir(mode=0o700)
    store=execution.ResearchRuns(root)
    rid=store.put(result)
    assert store.put(result)==rid and store.get(rid)==result
    assert execution.compare_runs(result,result)["changes"]=={}
    path=store.root/(rid+".json")
    assert path.stat().st_mode & 0o077 == 0
    path.write_text('{"result_hash":"wrong"}')
    with pytest.raises(ValueError,match="INTEGRITY"):store.get(rid)


def test_saved_run_reproduction_is_bound_and_rechecks_evidence(monkeypatch):
    args, _, _ = setup_case(monkeypatch)
    saved = execution.execute_research(**args)
    kwargs = {k: args[k] for k in ("snapshot", "store", "registry", "sources", "catalog")}
    report = execution.reproduce_run(saved, **kwargs)
    assert report["status"] == "MATCH"
    assert report["independent_implementation"] is False
    altered = deepcopy(saved)
    altered["parameters"]["quantity"] = 200
    with pytest.raises(ValueError, match="INTEGRITY"):
        execution.reproduce_run(altered, **kwargs)
    monkeypatch.setattr(execution, "evaluate", lambda *a, **k: {"status": "BLOCKED"})
    assert execution.reproduce_run(saved, **kwargs)["status"] == "BLOCKED"
