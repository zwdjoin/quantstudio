"""Worker handlers for local Raw Dataset updates; no Standard Dataset publication."""
from pathlib import Path

from pfrt.market.execution import ExecutionResult, LeaseLost, TaskCancelled

from .day_store import ingest
from .day_quality import report


class LocalDayUpdateHandler:
    """Run a bounded full snapshot or content-addressed incremental scan."""

    KINDS = frozenset({'LOCAL_FULL', 'LOCAL_INCREMENTAL'})

    def __init__(self, source, destination):
        self.source = Path(source)
        self.destination = Path(destination)

    def execute(self, request, context):
        if not isinstance(request, dict) or set(request) != {'mode'}:
            return ExecutionResult('failed', code='UPDATE_REQUEST_INVALID')
        mode = request['mode']
        if mode not in {'full', 'incremental'}:
            return ExecutionResult('failed', code='UPDATE_MODE')

        def cancellation_requested():
            if context.cancellation_token.cancelled():
                return True
            context.check_lease()
            return context.cancellation_token.cancelled()

        try:
            result = ingest(
                self.source, self.destination,
                task_id=context.task_id,
                execution_id=context.execution_id,
                generation=context.generation,
                worker_id=context.worker_id,
                cancelled=cancellation_requested,
                progress=context.progress_reporter,
                commit_guard=context.before_commit,
            )
        except TaskCancelled:
            return ExecutionResult('cancelled', code='TASK_CANCELLED')
        except LeaseLost:
            return ExecutionResult('failed', code='TASK_LEASE_LOST')
        except RuntimeError as exc:
            if getattr(exc, 'error_code', None) == 'TASK_CANCELLED' or str(exc) == 'TASK_CANCELLED':
                return ExecutionResult('cancelled', code='TASK_CANCELLED')
            raise
        return ExecutionResult('succeeded', result)


class LocalQualityHandler:
    """Run the existing read-only Raw Dataset quality report as a Worker task."""

    def __init__(self, destination):
        self.destination = Path(destination)

    def execute(self, request, context):
        context.cancellation_token.raise_if_cancelled()
        context.check_lease()
        if not isinstance(request, dict) or set(request) - {'version'}:
            return ExecutionResult('failed', code='QUALITY_REQUEST_INVALID')
        return ExecutionResult('succeeded', report(self.destination, request.get('version')))
