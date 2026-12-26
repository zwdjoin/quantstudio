"""Application operation checks for local real data commands."""
from .evidence_registry import Scope
from .experimental_real import VERSION


def require_operation(sources, dataset, version, *operations):
    if not isinstance(version, str) or not VERSION.fullmatch(version) or not sources or not operations:
        raise PermissionError("LOCAL_REAL_AUTHORIZATION_UNKNOWN")
    scope = Scope("TDX_LOCAL", dataset, version)
    for operation in operations:
        if "TDX_LOCAL" not in sources.authorized_sources(scope, operation):
            raise PermissionError("LOCAL_REAL_AUTHORIZATION_UNKNOWN")


class AuthorizedImportHandler:
    """Recheck raw rights when a queued operation actually executes."""
    def __init__(self, handler, sources):
        self.handler, self.sources = handler, sources

    def execute(self, request, context):
        from pfrt.market.execution import ExecutionResult
        try:
            versions = ([v for _, v in self.handler.sources.values()] if self.handler.sources
                        else [request.get("raw_version")])
            for version in versions:
                require_operation(self.sources, "raw", version, "personal_local", "persistence", "conversion")
        except (PermissionError, AttributeError):
            return ExecutionResult("failed", code="IMPORT_AUTHORIZATION_UNKNOWN", retryable=False)
        return self.handler.execute(request, context)
