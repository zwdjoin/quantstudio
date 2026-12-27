"""Allowlisted, read-only schema views for configured local operations storage."""
from pathlib import Path


def schema_view(config, kind):
    from pfrt.datasets.database_schema import compare, inspect_parquet_root, inspect_sqlite, source_schema
    raw = Path(config["raw_root"]) / "tdx-raw"
    try:
        if raw.is_symlink():
            raise ValueError("SCHEMA_DIRECTORY_UNSAFE")
        if kind == "raw-catalog":
            result = inspect_sqlite(raw / "catalog.sqlite")
        elif kind == "raw-parquet":
            result = inspect_parquet_root(raw / "versions")
        elif kind == "queue":
            result = inspect_sqlite(config["queue"])
        elif kind == "compare-raw":
            result = compare(source_schema("tdx-raw"), inspect_sqlite(raw / "catalog.sqlite"))
        elif kind == "compare-queue":
            result = compare(source_schema("operations"), inspect_sqlite(config["queue"]))
        elif kind == "source":
            result = source_schema("tdx-raw")
        else:
            raise ValueError("SCHEMA_VIEW_UNKNOWN")
    except Exception as exc:
        # Never return paths or database error text to the browser.
        code = str(exc)
        if not code.replace("_", "").isupper() or not code.replace("_", "").isalnum():
            code = "SCHEMA_INSPECTION_UNAVAILABLE"
        return dict(status="NOT VERIFIED", reason=code)
    return dict(status="INSPECTED", structure=result)
