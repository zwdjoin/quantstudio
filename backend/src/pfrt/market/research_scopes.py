"""Authenticated local research scope review and opt-in snapshot storage."""
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from pfrt.datasets.evidence_registry import Scope
from pfrt.datasets.research_scope import ResearchSnapshots, evaluate, observe_experimental, scope_definition
from pfrt.datasets.research_execution import MODEL, PARAMETERS, ResearchRuns, compare_runs, execute_research
from pfrt.datasets.trust_registry import digest


class ScopeRequest(BaseModel):
    model_config=ConfigDict(extra="forbid")
    definition:dict
    persist:bool=False
    previous:str|None=Field(default=None,pattern=r"^[a-f0-9]{64}$")


class RunRequest(BaseModel):
    model_config=ConfigDict(extra="forbid")
    snapshot_id:str=Field(pattern=r"^[a-f0-9]{64}$")
    run_id:str=Field(min_length=1,max_length=128)
    parameters:dict|None=None
    persist:bool=False


def install(app, *, read, require, registry, sources, catalog, snapshot_dir=None):
    snapshots=ResearchSnapshots(snapshot_dir) if snapshot_dir else None

    def authorized(version,use):
        scope=Scope("TDX_LOCAL","experimental",version)
        rights=sources.authorized_sources(scope,use) if sources else {}
        if "TDX_LOCAL" not in rights:raise PermissionError("RESEARCH_AUTHORIZATION_UNKNOWN")
        return scope,rights

    def store():
        if not snapshots:raise HTTPException(403,"RESEARCH_SNAPSHOT_STORE_DISABLED")
        return snapshots

    def checked_snapshot(sid):
        try:item=store().get(sid)
        except FileNotFoundError:raise HTTPException(404,"SNAPSHOT_NOT_FOUND") from None
        version=item["report"]["definition"]["data_version"]
        require().manifest(version)
        authorized(version,"personal_local")
        return item

    def run_bound(sid, run_id, parameters=None, persist=False):
        item=checked_snapshot(sid)
        version=item["report"]["definition"]["data_version"]
        authorized(version,"research_backtest")
        if persist:
            authorized(version,"persistence")
            store()
        result=execute_research(snapshot=item,run_id=run_id,parameters=parameters,
            store=require(),registry=registry,sources=sources,catalog=catalog)
        if persist and result["status"]=="RESEARCH_ONLY":
            ResearchRuns(store().root).put(result)
        return result

    def checked_run(rid):
        if not (store().root/"runs").exists():
            raise HTTPException(404,"RESEARCH_RUN_NOT_FOUND")
        try:result=ResearchRuns(store().root).get(rid)
        except FileNotFoundError:raise HTTPException(404,"RESEARCH_RUN_NOT_FOUND") from None
        checked_snapshot(result["snapshot_id"])
        authorized(result["versions"]["data"],"research_backtest")
        return result

    @app.post("/api/v1/experimental/research-runs")
    async def create_run(body:RunRequest):
        return await read(lambda:run_bound(body.snapshot_id,body.run_id,body.parameters,body.persist))

    @app.get("/api/v1/experimental/research-run-definitions")
    async def list_definitions(snapshot_id:str):
        def run():
            item=checked_snapshot(snapshot_id)
            report=item["report"];version=report["definition"]["data_version"]
            scope,_=authorized(version,"research_backtest")
            rows=[]
            if catalog and registry and report["status"]=="PASS":
                for payload in catalog._records(scope,"PIT"):
                    spec=payload.get("backtest_run")
                    if not isinstance(spec,dict):continue
                    proof=registry.verified(scope,"PIT",spec.get("run_id",""))
                    if (proof and proof["details"].get("backtest_sha256")==digest(spec)
                            and spec.get("research_report_sha256")==report["report_sha256"]
                            and spec.get("data_version")==version and spec.get("execution_model")==MODEL
                            and PARAMETERS<=set(spec)):
                        rows.append(dict(run_id=spec["run_id"],parameters={k:spec[k] for k in PARAMETERS}))
            return dict(definitions=rows)
        return await read(run)

    @app.get("/api/v1/experimental/research-runs")
    async def list_runs():
        def run():
            if not snapshots or not (snapshots.root/"runs").exists():return dict(runs=[])
            rows=[]
            for item in ResearchRuns(snapshots.root).list():
                try:
                    checked_snapshot(item["snapshot_id"])
                    authorized(item["versions"]["data"],"research_backtest")
                except PermissionError:continue
                rows.append(dict(result_hash=item["result_hash"],snapshot_id=item["snapshot_id"],
                                 run_id=item["run_id"],versions=item["versions"]))
            return dict(runs=rows)
        return await read(run)

    @app.get("/api/v1/experimental/research-runs/{rid}")
    async def get_run(rid:str):
        return await read(lambda:checked_run(rid))

    @app.get("/api/v1/experimental/research-run-ledger-audit/{rid}")
    async def audit_saved_ledger(rid:str):
        from pfrt.datasets.research_ledger_audit import audit_ledger
        def run():
            saved=checked_run(rid)
            scope=Scope("TDX_LOCAL","experimental",saved["versions"]["data"])
            if not catalog:
                raise HTTPException(403,"RESEARCH_CATALOG_DISABLED")
            try:spec=catalog.backtest_run(scope,saved["run_id"])
            except ValueError:raise HTTPException(404,"BACKTEST_RUN_UNKNOWN_OR_AMBIGUOUS") from None
            return audit_ledger(saved,spec)
        return await read(run)

    @app.get("/api/v1/experimental/research-run-reproduction/{rid}")
    async def reproduce_saved_run(rid:str):
        from pfrt.datasets.research_execution import reproduce_run
        def run():
            saved=checked_run(rid)
            return reproduce_run(saved, snapshot=checked_snapshot(saved["snapshot_id"]),
                store=require(), registry=registry, sources=sources, catalog=catalog)
        return await read(run)

    @app.get("/api/v1/experimental/research-run-compare")
    async def compare_run(left:str,right:str):
        return await read(lambda:compare_runs(checked_run(left),checked_run(right)))

    @app.get("/api/v1/experimental/research-run-analysis/{rid}")
    async def run_analysis(rid:str, reference:str|None=None):
        from pfrt.datasets.performance_analysis import analyze
        return await read(lambda: analyze(checked_run(rid), checked_run(reference) if reference else None))

    @app.post("/api/v1/experimental/research-scopes/evaluate")
    async def evaluate_scope(body:ScopeRequest):
        definition,_=scope_definition(body.definition)
        version=definition["data_version"]
        def run():
            scope=Scope("TDX_LOCAL","experimental",version)
            rights=sources.authorized_sources(scope,"research_backtest") if sources else {}
            if body.persist:
                authorized(version,"persistence")
                if body.previous:checked_snapshot(body.previous)
                store()
            elif body.previous:raise ValueError("SNAPSHOT_PREVIOUS_REQUIRES_PERSIST")
            observed=observe_experimental(body.definition,require(),catalog,scope) if "TDX_LOCAL" in rights else {}
            report=evaluate(body.definition,scope=scope,registry=registry,sources=rights,catalog=catalog,observed=observed)
            snapshot=store().put(report,previous=body.previous) if body.persist else None
            return dict(report=report,snapshot=snapshot,snapshot_storage_enabled=snapshots is not None)
        return await read(run,version)

    @app.get("/api/v1/experimental/research-scopes/snapshots")
    async def list_snapshots():
        def run():
            if not snapshots:return dict(enabled=False,snapshots=[])
            rows=[]
            for item in snapshots.list():
                version=item["report"]["definition"]["data_version"]
                try:authorized(version,"personal_local")
                except PermissionError:continue
                rows.append(dict(snapshot_id=item["snapshot_id"],previous=item["previous"],
                    created_at=item["created_at"],status=item["report"]["status"],
                    scope_version=item["report"]["definition"]["version"],data_version=version,
                    universe_version=item["report"]["definition"]["universe"]["version"]))
            return dict(enabled=True,snapshots=sorted(rows,key=lambda r:r["created_at"],reverse=True))
        return await read(run)

    @app.get("/api/v1/experimental/research-scopes/snapshots/{sid}")
    async def get_snapshot(sid:str):
        return await read(lambda:checked_snapshot(sid))

    @app.get("/api/v1/experimental/research-scopes/compare")
    async def compare_snapshots(left:str,right:str):
        def run():
            checked_snapshot(left);checked_snapshot(right)
            return store().compare(left,right)
        return await read(run)
