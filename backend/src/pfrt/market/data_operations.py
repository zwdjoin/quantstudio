"""Authenticated local operations API. No filesystem paths are accepted from HTTP."""
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from pfrt.datasets.data_operations import Operations, authorize, private_config


class StrictBody(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TaskBody(StrictBody):
    kind: str
    payload: dict = Field(default_factory=dict)
    key: str = Field(min_length=1, max_length=96, pattern=r"^[A-Za-z0-9_-]+$")


class PlanExecuteBody(StrictBody):
    allow_historical: bool = Field(default=False, strict=True)


class ScheduleBody(StrictBody):
    time: str
    zone: str
    enabled: bool
    scan_only: bool = Field(default=False, strict=True)


class SourceBody(StrictBody):
    name: str = Field(min_length=1, max_length=60)
    accept_new_tasks: bool


def install(app, work, config_path=None):
    ops = Operations(private_config(config_path)) if config_path else None

    async def call(fn):
        if not ops:
            raise HTTPException(403, "DATA_OPERATIONS_DISABLED")
        try:
            return await work(fn)
        except PermissionError:
            raise HTTPException(403, "DATA_OPERATIONS_AUTHORIZATION_UNKNOWN") from None
        except OverflowError:
            raise HTTPException(409, "QUEUE_FULL") from None
        except (KeyError, OSError, RuntimeError):
            raise HTTPException(503, "DATA_OPERATIONS_UNAVAILABLE") from None

    @app.get("/api/v1/data-operations")
    async def status():
        if not ops:
            return {"enabled": False}
        return await call(ops.status)

    @app.post("/api/v1/data-operations/tasks")
    async def create(body:TaskBody):
        def run():
            task, created = ops.enqueue(body.kind, body.payload, body.key)
            return {"task_id": task["task_id"], "state": task["state"], "created": created}
        return await call(run)

    @app.get("/api/v1/data-operations/plans/{plan_id}")
    async def plan_detail(plan_id:str, offset:int=0, limit:int=100):
        def read():
            from pfrt.datasets.scan_plans import ScanPlans
            authorize(ops.config)
            try:
                return ScanPlans(ops.queue).get(plan_id, offset=offset, limit=limit)
            except KeyError:
                raise HTTPException(404, "PLAN_NOT_FOUND") from None
            except ValueError:
                raise HTTPException(422, "PLAN_QUERY_INVALID") from None
        return await call(read)

    @app.post("/api/v1/data-operations/plans/{plan_id}/execute")
    async def plan_execute(plan_id:str, body:PlanExecuteBody):
        def run():
            try:
                task, created = ops.enqueue("OPS_PLAN_EXECUTE",
                    {"plan_id":plan_id, "allow_historical":body.allow_historical}, "plan-"+plan_id)
            except KeyError:
                raise HTTPException(404, "PLAN_NOT_FOUND") from None
            except ValueError:
                raise HTTPException(422, "PLAN_INVALID") from None
            return {"task_id":task["task_id"], "state":task["state"], "created":created}
        return await call(run)

    @app.post("/api/v1/data-operations/plans/{plan_id}/cancel")
    async def plan_cancel(plan_id:str):
        def run():
            from pfrt.datasets.scan_plans import ScanPlans
            try:
                return {"cancelled":ScanPlans(ops.queue).cancel(plan_id, raw_root=ops.config["raw_root"])}
            except KeyError:
                raise HTTPException(404, "PLAN_NOT_FOUND") from None
            except ValueError:
                raise HTTPException(422, "PLAN_INVALID") from None
        return await call(run)

    @app.post("/api/v1/data-operations/tasks/{task_id}/{action}")
    async def control(task_id:str, action:str):
        def run():
            result = ops.control(task_id, action)
            if isinstance(result, tuple):
                task, created = result
                return {"task_id":task["task_id"], "created":created}
            return {"changed":result}
        return await call(run)

    @app.post("/api/v1/data-operations/schedule")
    async def schedule(body:ScheduleBody):
        def run():
            if body.enabled:
                authorize(ops.config)
            return ops.scheduler.set_daily(body.time, body.zone, body.enabled, scan_only=body.scan_only)
        return await call(run)

    @app.post("/api/v1/data-operations/source")
    async def source(body:SourceBody):
        def run():
            if body.accept_new_tasks:
                authorize(ops.config)
            return ops.queue.update_source_settings(body.name, body.accept_new_tasks)
        return await call(run)

    @app.post("/api/v1/data-operations/evidence-gaps/refresh")
    async def refresh_gaps():
        return await call(lambda: ops.recheck_gaps())

    @app.post("/api/v1/data-operations/notifications/{event_id}/ack")
    async def acknowledge(event_id:int):
        return await call(lambda: {"acknowledged": ops.acknowledge(event_id)})

    @app.get("/api/v1/data-operations/quality/rules")
    async def quality_rules():
        from pfrt.datasets.quality_engine import rules
        return await call(rules)

    @app.get("/api/v1/data-operations/quality/runs")
    async def quality_runs(version:str, limit:int=50):
        def read():
            import re
            from pfrt.datasets.quality_engine import list_runs
            if not re.fullmatch("[a-f0-9]{64}", version) or not 1 <= limit <= 100:
                raise HTTPException(422, "QUALITY_QUERY_INVALID")
            authorize(ops.config)
            return list_runs(ops.config["queue"], version, limit)
        return await call(read)

    @app.get("/api/v1/data-operations/quality/runs/{run_id}")
    async def quality_run(run_id:str):
        def read():
            from pfrt.datasets.quality_engine import get_report
            authorize(ops.config)
            try:
                return get_report(ops.config["queue"], run_id)
            except KeyError:
                raise HTTPException(404, "QUALITY_RUN_NOT_FOUND") from None
            except ValueError:
                raise HTTPException(422, "QUALITY_QUERY_INVALID") from None
        return await call(read)

    @app.get("/api/v1/data-operations/quality/runs/{run_id}/issues")
    async def quality_issues(run_id:str, offset:int=0, limit:int=100, rule:str=None):
        def read():
            from pfrt.datasets.quality_engine import list_issues
            authorize(ops.config)
            try:
                return list_issues(ops.config["queue"], run_id, offset=offset, limit=limit, rule=rule)
            except KeyError:
                raise HTTPException(404, "QUALITY_RUN_NOT_FOUND") from None
            except ValueError:
                raise HTTPException(422, "QUALITY_QUERY_INVALID") from None
        return await call(read)

    @app.get("/api/v1/data-operations/versions/compare")
    async def compare(before:str, after:str):
        def run():
            import re
            from pfrt.datasets.center_catalog import compare
            if not all(re.fullmatch("[a-f0-9]{64}", v) for v in (before, after)):
                raise ValueError("CATALOG_QUERY_INVALID")
            return compare(ops.config["raw_root"], before, after)
        return await call(run)

    @app.get("/api/v1/data-operations/versions/{version}/lineage")
    async def version_lineage(version:str):
        import re
        if not re.fullmatch("[a-f0-9]{64}", version):
            raise HTTPException(422, "CATALOG_QUERY_INVALID")
        def run():
            from pfrt.datasets.center_catalog import lineage
            try:
                return lineage(ops.config["raw_root"], version)
            except ValueError as exc:
                if str(exc) == "NO_VERSION":
                    raise HTTPException(404, "CATALOG_VERSION_NOT_FOUND") from None
                raise HTTPException(503, "CATALOG_UNAVAILABLE") from None
            except Exception:
                raise HTTPException(503, "CATALOG_UNAVAILABLE") from None
        return await call(run)

    @app.get("/api/v1/data-operations/schema/{kind}")
    async def schema(kind:str):
        from .operations_schema import schema_view
        if kind not in ("raw-catalog", "raw-parquet", "queue", "compare-raw", "compare-queue", "source"):
            raise HTTPException(422, "SCHEMA_VIEW_UNKNOWN")
        return await call(lambda: schema_view(ops.config, kind))

    @app.get("/api/v1/data-operations/tasks/{task_id}/events")
    async def events(task_id:str):
        def run():
            from pfrt.datasets.data_operations import KINDS
            task = ops.queue.get(task_id)
            if not task or task["kind"] not in KINDS:
                raise ValueError("OPS_TASK_UNKNOWN")
            return {"events":ops.queue.events(task_id)}
        return await call(run)
