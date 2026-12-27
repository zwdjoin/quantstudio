"""Authenticated local research scope review and opt-in snapshot storage."""
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from pfrt.datasets.evidence_registry import Scope
from pfrt.datasets.research_scope import ResearchSnapshots, evaluate, observe_experimental, scope_definition


class ScopeRequest(BaseModel):
    model_config=ConfigDict(extra="forbid")
    definition:dict
    persist:bool=False
    previous:str|None=Field(default=None,pattern=r"^[a-f0-9]{64}$")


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
