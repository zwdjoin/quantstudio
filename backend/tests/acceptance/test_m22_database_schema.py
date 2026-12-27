import json
from pathlib import Path
import sqlite3
import subprocess
import sys

import duckdb
import pytest

from pfrt.datasets.database_schema import (
    compare, inspect_manifest, inspect_parquet, inspect_parquet_root, inspect_sqlite,
    source_schema, validate_document,
)

ROOT = Path(__file__).resolve().parents[3]
CLI = ROOT / "scripts/export_database_schema.py"


def test_sqlite_structure_and_redaction(tmp_path):
    path = tmp_path / "private.sqlite"
    with sqlite3.connect(path) as db:
        db.executescript("""
            CREATE TABLE parent(id INTEGER PRIMARY KEY, label TEXT DEFAULT 'secret-default');
            CREATE TABLE child(id INTEGER PRIMARY KEY, parent_id INTEGER REFERENCES parent(id));
            CREATE INDEX child_parent ON child(parent_id DESC);
            CREATE VIEW child_view AS SELECT id FROM child WHERE id > 2;
            INSERT INTO parent VALUES(1, 'secret-row');
        """)
    before = path.read_bytes()
    doc = inspect_sqlite(path)
    assert path.read_bytes() == before
    assert "secret" not in json.dumps(doc)
    assert str(tmp_path) not in json.dumps(doc)
    child = doc["objects"]["table:child"]
    assert child["foreign_keys"][0]["target"] == "parent"
    assert child["indexes"][0]["columns"][0]["descending"]
    assert "view:child_view" in doc["objects"]
    validate_document(doc)
    with sqlite3.connect(path) as db:
        db.execute("ALTER TABLE child ADD COLUMN note TEXT")
    delta = compare(doc, inspect_sqlite(path))
    assert "table:child" in delta["modified"]


def test_reject_live_wal_and_symlink(tmp_path):
    path = tmp_path / "live.sqlite"
    db = sqlite3.connect(path)
    try:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE sample(id INTEGER)")
        db.commit()
        with pytest.raises(ValueError, match="SQLITE_ACTIVE_JOURNAL"):
            inspect_sqlite(path)
    finally:
        db.close()
    link = tmp_path / "link"
    link.symlink_to(path)
    with pytest.raises(ValueError, match="SCHEMA_FILE_REQUIRED"):
        inspect_sqlite(link)


def test_manifest_structure_does_not_expose_dynamic_keys_or_values(tmp_path):
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps({"summary":{"records":123}, "hashes":{"sh600000":"secret-hash"},
                                "/private/path":{"token":"secret-token"}}))
    doc = inspect_manifest(path)
    encoded = json.dumps(doc)
    assert all(v not in encoded for v in ("sh600000", "secret", "/private", "123"))
    assert doc["objects"]["shape"]["object"]["summary"]["object"]["records"] == "number"


def test_parquet_footer_and_partition_keys(tmp_path):
    root = tmp_path / "exchange=secret-exchange"
    root.mkdir()
    path = root / "data.parquet"
    with duckdb.connect(":memory:") as db:
        db.execute("COPY (SELECT 'secret-value' AS symbol, 42::BIGINT AS price) TO ? (FORMAT PARQUET)",
                   [str(path)])
    doc = inspect_parquet(path)
    assert doc["objects"]["schema"]["columns"][1]["type"] == "BIGINT"
    collection = inspect_parquet_root(tmp_path)
    assert collection["objects"]["partition_keys"] == [["exchange"]]
    assert "secret" not in json.dumps(collection)
    assert compare(collection, json.loads(json.dumps(collection)))["modified"] == []
    with pytest.raises(ValueError, match="PARQUET_FILE_LIMIT"):
        inspect_parquet_root(tmp_path, max_files=0)


def test_source_comparison_and_cli_no_overwrite(tmp_path):
    expected = source_schema("tdx-raw")
    path = tmp_path / "catalog.sqlite"
    from pfrt.datasets.day_store import CATALOG_DDL
    with sqlite3.connect(path) as db:
        for ddl in CATALOG_DDL:
            db.execute(ddl)
    assert compare(expected, inspect_sqlite(path))["modified"] == []
    run = subprocess.run([sys.executable, str(CLI), "compare-source", "--model", "tdx-raw",
                          "--sqlite", str(path)], capture_output=True, text=True, check=True)
    assert json.loads(run.stdout)["matches_required"]
    output = tmp_path / "export.json"
    cmd = [sys.executable, str(CLI), "export", "--sqlite", str(path), "--output", str(output)]
    subprocess.run(cmd, check=True)
    previous = output.read_bytes()
    assert subprocess.run(cmd, capture_output=True).returncode != 0
    assert output.read_bytes() == previous
    doc = json.loads(previous)
    doc["objects"].clear()
    with pytest.raises(ValueError, match="SCHEMA_FINGERPRINT"):
        validate_document(doc)


def test_duckdb_schema_readonly(tmp_path):
    from pfrt.datasets.database_schema import inspect_duckdb
    path = tmp_path / "offline.duckdb"
    with duckdb.connect(str(path)) as db:
        db.execute("CREATE TABLE sample(id INTEGER PRIMARY KEY, label VARCHAR DEFAULT 'secret-default')")
        db.execute("INSERT INTO sample VALUES (1, 'secret-row')")
        db.execute("CREATE VIEW sample_view AS SELECT id FROM sample")
        db.execute("CREATE INDEX sample_label ON sample(label)")
        db.execute("CHECKPOINT")
    original = path.read_bytes()
    result = inspect_duckdb(path)
    assert "table:main.sample" in result["objects"]
    assert "view:main.sample_view" in result["objects"]
    assert result["objects"]["table:main.sample"]["constraints"][0]["kind"] == "PRIMARY KEY"
    assert "secret" not in json.dumps(result)
    assert path.read_bytes() == original
    wal = Path(str(path) + ".wal")
    wal.write_bytes(b"test")
    with pytest.raises(ValueError, match="DUCKDB_ACTIVE_WAL"):
        inspect_duckdb(path)


def test_dynamic_source_models_and_markdown(tmp_path):
    from pfrt.market.task_queue import TaskQueue
    from pfrt.datasets.data_operations import Scheduler
    from pfrt.datasets.database_schema import render_markdown
    path = tmp_path / "ops.sqlite"
    queue = TaskQueue(path)
    Scheduler(queue)
    # Copy via SQLite backup to an offline test file; the live WAL is not read.
    offline = tmp_path / "offline.sqlite"
    with sqlite3.connect(path) as src, sqlite3.connect(offline) as dst:
        src.backup(dst)
    actual = inspect_sqlite(offline)
    delta = compare(source_schema("operations"), actual)
    assert not delta["removed"] and not delta["modified"]
    assert "table:ops_schedules" in actual["objects"]
    assert "## table:ops_schedules" in render_markdown(actual)
    assert "Schema comparison" in render_markdown(delta)
    output = subprocess.run([sys.executable, str(CLI), "source", "--model", "store",
                             "--format", "markdown"], capture_output=True, text=True, check=True)
    assert "table:snapshots" in output.stdout
