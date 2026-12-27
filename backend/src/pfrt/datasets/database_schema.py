"""Read-only, value-free structure descriptions for local storage.

SQLite databases with an active journal/WAL are rejected: immutable reads must
never silently omit uncheckpointed schema changes or create SQLite sidecars.
"""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3

FORMAT_VERSION = 1
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}\Z")
MANIFEST_KEYS = frozenset({
    "summary", "hashes", "parts", "ingested_at", "implementation_version",
    "source_fingerprint", "standard_dataset_published", "version", "files",
    "partitions", "records", "quarantined", "unit_unverified", "quality",
    "rejected", "id", "counts", "size", "sha256", "schema", "schema_version",
    "source", "dataset", "source_version", "created_at", "published_at",
    "available_at", "revision", "facts", "actions", "type", "format",
    "row_count", "rows", "path", "file", "files_hash", "metadata", "kind",
})
PARTITION_KEYS = frozenset({"symbol", "exchange", "market", "year", "month", "day",
                            "frequency", "dataset", "version", "asset_type"})


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def identifier(value):
    if not isinstance(value, str) or not IDENT.fullmatch(value):
        raise ValueError("SCHEMA_IDENTIFIER_UNSAFE")
    return value


def quoted(value):
    return '"' + value.replace('"', '""') + '"'


def regular(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("SCHEMA_FILE_REQUIRED")
    return path.resolve()


def state(path):
    st = path.stat()
    if any(Path(str(path) + suffix).exists() and Path(str(path) + suffix).stat().st_size
           for suffix in ("-wal", "-journal")):
        raise ValueError("SQLITE_ACTIVE_JOURNAL")
    return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns)


def ddl_shape(sql):
    if not sql:
        return None
    # SQL is never returned. Literal values are also removed before hashing.
    sql = re.sub(r"'(?:''|[^'])*'", "'<literal>'", sql)
    sql = re.sub(r'"(?:""|[^"])*"', '"<quoted>"', sql)
    sql = re.sub(r'--[^\n]*|/\*.*?\*/', ' ', sql, flags=re.S)
    return digest(" ".join(sql.split()))


def default_kind(value):
    if value is None:
        return None
    if value.upper() in ("NULL", "CURRENT_TIMESTAMP", "CURRENT_DATE", "CURRENT_TIME"):
        return value.upper()
    return "REDACTED_EXPRESSION"


def _sqlite_schema(db):
    objects = {"database": {"user_version": db.execute("PRAGMA user_version").fetchone()[0]}}
    rows = db.execute("SELECT type,name,tbl_name,sql FROM sqlite_schema "
                      "WHERE type IN ('table','view','index','trigger') "
                      "AND name NOT LIKE 'sqlite_%' ORDER BY type,name").fetchall()
    for kind, name, table, sql in rows:
        identifier(name)
        identifier(table)
        entry = {"kind": kind, "table": table, "definition": ddl_shape(sql)}
        if kind in ("table", "view"):
            # Avoid invoking virtual-table modules while inspecting a database.
            virtual = bool(sql and re.match(r"\s*CREATE\s+VIRTUAL\s+TABLE", sql, re.I))
            entry["virtual"] = virtual
            if not virtual:
                columns = []
                for cid, col, typ, nn, default, pk, hidden in db.execute(
                        "PRAGMA table_xinfo(" + quoted(name) + ")"):
                    identifier(col)
                    typ = typ or ""
                    if not re.fullmatch(r"[A-Za-z0-9_ (),]{0,80}", typ):
                        raise ValueError("SCHEMA_TYPE_UNSAFE")
                    columns.append(dict(position=cid, name=col, type=typ.upper(),
                                        not_null=bool(nn), default=default_kind(default),
                                        primary_key_position=pk, hidden=hidden))
                entry["columns"] = columns
                if kind == "table":
                    foreign = []
                    for row in db.execute("PRAGMA foreign_key_list(" + quoted(name) + ")"):
                        ident, seq, target, src, dst, on_update, on_delete, match = row
                        for v in (target, src, dst):
                            if v is not None:
                                identifier(v)
                        foreign.append(dict(id=ident, sequence=seq, target=target, source=src,
                                            destination=dst, on_update=on_update,
                                            on_delete=on_delete, match=match))
                    entry["foreign_keys"] = sorted(foreign, key=lambda x: (x["id"], x["sequence"]))
                    indexes = []
                    for _, ix, unique, origin, partial in db.execute("PRAGMA index_list(" + quoted(name) + ")"):
                        identifier(ix)
                        cols = []
                        for seq, cid, col, desc, coll, key in db.execute("PRAGMA index_xinfo(" + quoted(ix) + ")"):
                            if col is not None:
                                identifier(col)
                            if coll is not None:
                                identifier(coll)
                            cols.append(dict(position=seq, column_id=cid, name=col, descending=bool(desc),
                                             collation=coll, key=bool(key)))
                        indexes.append(dict(name=ix, unique=bool(unique), origin=origin,
                                            partial=bool(partial), columns=cols))
                    entry["indexes"] = sorted(indexes, key=lambda x: x["name"])
        objects[kind + ":" + name] = entry
    return document("sqlite", objects)


def document(kind, objects):
    body = {"format_version": FORMAT_VERSION, "kind": kind, "objects": objects}
    return body | {"fingerprint": digest(body)}


def inspect_sqlite(path):
    path = regular(path)
    before = state(path)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        result = _sqlite_schema(db)
    if state(path) != before:
        raise ValueError("SQLITE_CHANGED_DURING_INSPECTION")
    return result


def _creation_statements(function):
    """Read literal CREATE statements from a known repository initializer.

    Dynamic migrations are intentionally not executed. This describes fresh
    stores; legacy migrations must be checked against the application itself.
    """
    import ast
    import inspect
    import textwrap
    tree = ast.parse(textwrap.dedent(inspect.getsource(function)))
    statements = []
    calls = sorted((n for n in ast.walk(tree) if isinstance(n, ast.Call)),
                   key=lambda n: (n.lineno, n.col_offset))
    for call in calls:
        if (not isinstance(call.func, ast.Attribute) or call.func.attr not in ("execute", "executescript")
                or not call.args or not isinstance(call.args[0], ast.Constant)
                or not isinstance(call.args[0].value, str)):
            continue
        sql = call.args[0].value
        if not sql.lstrip().upper().startswith("CREATE "):
            continue
        parts = [part.strip() for part in sql.split(";") if part.strip()]
        if any(not re.match(r"CREATE\s+(?:UNIQUE\s+)?(?:TABLE|INDEX|VIEW)\s", part, re.I) for part in parts):
            raise ValueError("SCHEMA_SOURCE_DDL")
        statements.extend(parts)
    return statements


def source_schema(model):
    """Build fresh-store schemas from allowlisted repository DDL in memory."""
    if model == "tdx-raw":
        from .day_store import CATALOG_DDL
        statements = CATALOG_DDL
    elif model == "store":
        from .store import CATALOG_DDL
        statements = CATALOG_DDL
    elif model in ("task-queue", "operations"):
        from pfrt.market.task_queue import TaskQueue
        statements = _creation_statements(TaskQueue.__init__)
        if model == "operations":
            from .data_operations import Scheduler
            statements += _creation_statements(Scheduler.__init__)
    else:
        raise ValueError("SCHEMA_MODEL_UNKNOWN")
    with closing(sqlite3.connect(":memory:")) as db:
        for statement in statements:
            db.execute(statement)
        return _sqlite_schema(db)


def inspect_parquet(path):
    import duckdb
    path = regular(path)
    if any(ch in str(path) for ch in "*?[]{}"):
        raise ValueError("PARQUET_GLOB_UNSAFE")
    before = path.stat()
    with duckdb.connect(":memory:") as db:
        rows = db.execute("DESCRIBE SELECT * FROM read_parquet(?, hive_partitioning=false)",
                          [str(path)]).fetchall()
        footer = db.execute("SELECT name,type,type_length,repetition_type,num_children,converted_type,"
                            "scale,precision,field_id,logical_type FROM parquet_schema(?)", [str(path)]).fetchall()
    after = path.stat()
    if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
        raise ValueError("PARQUET_CHANGED_DURING_INSPECTION")
    columns = []
    for name, typ, nullable, *_ in rows:
        identifier(name)
        if not re.fullmatch(r"[A-Za-z0-9_ (),\[\]]{1,160}", typ):
            raise ValueError("SCHEMA_TYPE_UNSAFE")
        columns.append(dict(name=name, type=typ, nullable=nullable == "YES"))
    fields = []
    for name, physical, length, repetition, children, converted, scale, precision, field_id, logical in footer:
        identifier(name)
        for token in (physical, repetition, converted):
            if token is not None:
                identifier(token)
        fields.append(dict(name=name, physical_type=physical, length=length, repetition=repetition,
                           children=children, converted_type=converted, scale=scale,
                           precision=precision, field_id=field_id, logical_type=ddl_shape(logical)))
    return document("parquet", {"schema": {"columns": columns, "footer_fields": fields}})


def inspect_parquet_root(root, max_files=10000):
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("SCHEMA_DIRECTORY_REQUIRED")
    groups = {}
    partitions = set()
    count = 0
    for folder, dirs, names in os.walk(root, followlinks=False):
        if any((Path(folder) / d).is_symlink() for d in dirs):
            raise ValueError("SCHEMA_SYMLINK")
        for name in sorted(names):
            if not name.lower().endswith(".parquet"):
                continue
            count += 1
            if count > max_files:
                raise ValueError("PARQUET_FILE_LIMIT")
            path = Path(folder) / name
            schema = inspect_parquet(path)
            fp = schema["fingerprint"]
            groups[fp] = schema["objects"]["schema"]
            keys = [p.split("=", 1)[0] for p in path.relative_to(root).parts[:-1] if "=" in p]
            partitions.add(tuple(k if k in PARTITION_KEYS else "other" for k in keys))
    return document("parquet-collection", {"schemas": groups, "partition_keys": [list(p) for p in sorted(partitions)]})


def _shape(value, depth=0):
    typ = ("null" if value is None else "boolean" if isinstance(value, bool) else
           "number" if isinstance(value, (int, float)) else "string" if isinstance(value, str)
           else "object" if isinstance(value, dict) else "array")
    if depth >= 8 or typ not in ("object", "array"):
        return typ
    if typ == "array":
        shapes = {_json_shape(_shape(item, depth + 1)) for item in value[:32]}
        return {"array": [json.loads(v) for v in sorted(shapes)], "sampled": len(value) > 32}
    # Manifest references are described, but embedded record payloads are opaque.
    opaque = {"rows", "facts", "actions"}
    known = {k: ("opaque" if k in opaque else _shape(v, depth + 1))
             for k, v in value.items() if k in MANIFEST_KEYS}
    # Dynamic keys may be hashes, symbols, filenames or private IDs. Never emit them.
    dynamic = [v for k, v in value.items() if k not in MANIFEST_KEYS]
    if dynamic:
        shapes = {_json_shape(_shape(v, depth + 1)) for v in dynamic[:32]}
        known["*"] = {"types": [json.loads(v) for v in sorted(shapes)], "sampled": len(dynamic) > 32}
    return {"object": known}


def _json_shape(value):
    return canonical(value).decode()


def inspect_manifest(path):
    path = regular(path)
    if path.stat().st_size > 32 * 1024**2:
        raise ValueError("MANIFEST_SIZE_LIMIT")
    with path.open(encoding="utf-8") as stream:
        value = json.load(stream)
    return document("manifest", {"shape": _shape(value)})


def validate_document(value):
    if not isinstance(value, dict) or set(value) != {"format_version", "kind", "objects", "fingerprint"}:
        raise ValueError("SCHEMA_DOCUMENT")
    body = {k: v for k, v in value.items() if k != "fingerprint"}
    if body["format_version"] != FORMAT_VERSION or digest(body) != value["fingerprint"]:
        raise ValueError("SCHEMA_FINGERPRINT")
    if not isinstance(body["objects"], dict):
        raise ValueError("SCHEMA_DOCUMENT")
    return value


def compare(before, after):
    validate_document(before)
    validate_document(after)
    if before["kind"] != after["kind"]:
        raise ValueError("SCHEMA_KIND_MISMATCH")
    a, b = before["objects"], after["objects"]
    return {"kind": before["kind"], "before": before["fingerprint"], "after": after["fingerprint"],
            "added": sorted(b.keys() - a.keys()), "removed": sorted(a.keys() - b.keys()),
            "modified": sorted(k for k in a.keys() & b.keys() if a[k] != b[k])}


def inspect_duckdb(path):
    """Inspect an offline DuckDB file with external access disabled."""
    import duckdb
    path = regular(path)
    if Path(str(path) + ".wal").exists():
        raise ValueError("DUCKDB_ACTIVE_WAL")
    before = path.stat()
    objects = {}
    with duckdb.connect(str(path), read_only=True, config={"enable_external_access": "false"}) as db:
        for kind, relation, namecol, extra in (
            ("table", "duckdb_tables()", "table_name", "AND NOT internal AND NOT temporary"),
            ("view", "duckdb_views()", "view_name", "AND NOT internal AND NOT temporary"),
        ):
            rows = db.execute(f"SELECT schema_name,{namecol},sql FROM {relation} "
                              f"WHERE database_name=current_database() {extra} ORDER BY schema_name,{namecol}").fetchall()
            for schema, name, sql in rows:
                identifier(schema)
                identifier(name)
                columns = []
                for col, pos, typ, nullable, default in db.execute(
                    "SELECT column_name,column_index,data_type,is_nullable,column_default FROM duckdb_columns() "
                    "WHERE database_name=current_database() AND schema_name=? AND table_name=? ORDER BY column_index",
                    [schema, name]).fetchall():
                    identifier(col)
                    if not re.fullmatch(r"[A-Za-z0-9_ (),\[\]]{1,160}", typ):
                        raise ValueError("SCHEMA_TYPE_UNSAFE")
                    columns.append(dict(name=col, position=pos, type=typ, nullable=nullable,
                                        default=default_kind(default)))
                constraints = []
                for typ, cols, ref, refcols, text in db.execute(
                    "SELECT constraint_type,constraint_column_names,referenced_table,referenced_column_names,"
                    "constraint_text FROM duckdb_constraints() WHERE database_name=current_database() "
                    "AND schema_name=? AND table_name=? ORDER BY constraint_index", [schema, name]).fetchall():
                    for col in (cols or []) + (refcols or []):
                        identifier(col)
                    if ref:
                        identifier(ref)
                    constraints.append(dict(kind=typ, columns=cols, referenced_table=ref,
                                            referenced_columns=refcols, definition=ddl_shape(text)))
                indexes = []
                for index, unique, primary, definition in db.execute(
                    "SELECT index_name,is_unique,is_primary,sql FROM duckdb_indexes() "
                    "WHERE database_name=current_database() AND schema_name=? AND table_name=? ORDER BY index_name",
                    [schema, name]).fetchall():
                    identifier(index)
                    indexes.append(dict(name=index, unique=unique, primary=primary, definition=ddl_shape(definition)))
                objects[f"{kind}:{schema}.{name}"] = dict(columns=columns, constraints=constraints,
                    indexes=indexes, definition=ddl_shape(sql))
    after = path.stat()
    if Path(str(path) + ".wal").exists() or (before.st_size, before.st_mtime_ns, before.st_ino) != (
            after.st_size, after.st_mtime_ns, after.st_ino):
        raise ValueError("DUCKDB_CHANGED_DURING_INSPECTION")
    return document("duckdb", objects)


def render_markdown(value):
    """Render an exported schema or comparison as a portable Markdown report."""
    def cell(item):
        if item is None:
            return ""
        if isinstance(item, (dict, list)):
            item = json.dumps(item, sort_keys=True, ensure_ascii=True)
        return str(item).replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ").replace("`", "'")

    if "format_version" not in value:
        lines = ["# Schema comparison", ""]
        for key in ("model", "matches_required", "kind", "before", "after"):
            if key in value:
                lines.append(f"- {key}: {cell(value[key])}")
        if "difference" in value:
            value = value["difference"]
        for key in ("added", "removed", "modified"):
            lines.extend(["", f"## {key}", ""])
            lines.extend("- " + cell(name) for name in value.get(key, []))
        return "\n".join(lines) + "\n"
    validate_document(value)
    lines = ["# Storage schema", "", f"- Kind: {cell(value['kind'])}",
             f"- Format: {value['format_version']}", f"- Schema fingerprint: {value['fingerprint']}"]
    for name, obj in sorted(value["objects"].items()):
        lines.extend(["", "## " + cell(name), ""])
        if isinstance(obj, dict) and isinstance(obj.get("columns"), list):
            lines.extend(["| Column | Type | Metadata |", "|---|---|---|"])
            for col in obj["columns"]:
                other = {k: v for k, v in col.items() if k not in ("name", "type")}
                lines.append(f"| {cell(col.get('name'))} | {cell(col.get('type'))} | {cell(other)} |")
            for key, item in sorted(obj.items()):
                if key != "columns":
                    lines.append(f"- {cell(key)}: {cell(item)}")
        else:
            lines.append("```json")
            lines.append(json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=True))
            lines.append("```")
    return "\n".join(lines) + "\n"
