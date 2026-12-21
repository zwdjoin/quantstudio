"""Deterministic local TDX update handler for the persistent task worker."""
from pathlib import Path
from pfrt.market.execution import ExecutionResult, TaskCancelled
from .day_store import ingest
from .day_quality import report

class LocalDayUpdateHandler:
    KINDS=frozenset({'LOCAL_FULL','LOCAL_INCREMENTAL','LOCAL_BACKFILL'})
    def __init__(self,source,destination):
        self.source=Path(source);self.destination=Path(destination)
    def execute(self,request,context):
        mode=request.get('mode','incremental')
        if mode not in {'full','incremental','backfill'}: return ExecutionResult('failed',code='UPDATE_MODE')
        if context.cancellation_token.cancelled(): return ExecutionResult('cancelled',code='TASK_CANCELLED')
        context.progress_reporter({'phase':'scan','files_done':0})
        def commit_guard():
            try:
                context.before_commit()
                return True
            except (TaskCancelled, Exception) as exc:
                if context.cancellation_token.cancelled(): return False
                if getattr(exc,'error_code',None)=='TASK_LEASE_LOST': return False
                raise
        def cancelled():
            context.check_lease()
            return context.cancellation_token.cancelled()
        try:
            value=ingest(self.source,self.destination,task_id=context.task_id,
                         cancelled=cancelled,
                         progress=context.progress_reporter,
                         commit_guard=commit_guard)
        except RuntimeError as exc:
            if context.cancellation_token.cancelled(): return ExecutionResult('cancelled',code='TASK_CANCELLED')
            raise
        return ExecutionResult('succeeded',value)

class LocalQualityHandler:
    def __init__(self,destination): self.destination=Path(destination)
    def execute(self,request,context):
        context.cancellation_token.raise_if_cancelled();context.before_commit()
        return ExecutionResult('succeeded',report(self.destination,request.get('version')))
