import sqlite3

from pfrt.datasets.data_operations import Operations
from pfrt.datasets.day_store import CATALOG_DDL
from pfrt.market.operations_schema import schema_view


def test_allowlisted_schema_views_and_source_comparison(tmp_path):
    root=tmp_path/"raw"/"tdx-raw";root.mkdir(parents=True)
    with sqlite3.connect(root/"catalog.sqlite") as db:
        for statement in CATALOG_DDL:
            db.execute(statement)
    config={"raw_root":root.parent,"queue":tmp_path/"queue.sqlite"}
    Operations(config)
    raw=schema_view(config,"compare-raw")
    queue=schema_view(config,"compare-queue")
    assert raw["status"]=="INSPECTED"
    assert not raw["structure"]["removed"] and not raw["structure"]["modified"]
    assert queue["status"]=="INSPECTED"
    assert not queue["structure"]["removed"] and not queue["structure"]["modified"]


def test_unavailable_schema_does_not_disclose_paths(tmp_path):
    result=schema_view({"raw_root":tmp_path/"missing"},"raw-catalog")
    assert result["status"]=="NOT VERIFIED"
    assert str(tmp_path) not in str(result)
