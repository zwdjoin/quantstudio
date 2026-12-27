#!/usr/bin/env python3
"""Export local storage structure without values, paths or source-file hashes."""
import argparse
import json
import os
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend/src"))
from pfrt.datasets.database_schema import (
    compare, inspect_duckdb, inspect_manifest, inspect_parquet, inspect_parquet_root, inspect_sqlite,
    source_schema, validate_document, render_markdown,
)


def read_document(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 32 * 1024**2:
        raise ValueError("SCHEMA_DOCUMENT_FILE")
    with path.open(encoding="utf-8") as stream:
        return validate_document(json.load(stream))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    export = sub.add_parser("export")
    sources = export.add_mutually_exclusive_group(required=True)
    for name in ("sqlite", "duckdb", "parquet", "parquet-root", "manifest"):
        sources.add_argument("--" + name, type=Path)
    export.add_argument("--output", type=Path, help="New file only; defaults to stdout")
    diff = sub.add_parser("compare")
    diff.add_argument("before", type=Path)
    diff.add_argument("after", type=Path)
    diff.add_argument("--output", type=Path)
    model = sub.add_parser("source")
    model.add_argument("--model", choices=("tdx-raw", "store", "task-queue", "operations"), required=True)
    model.add_argument("--output", type=Path)
    verify = sub.add_parser("compare-source")
    verify.add_argument("--model", choices=("tdx-raw", "store", "task-queue", "operations"), required=True)
    verify.add_argument("--sqlite", type=Path, required=True)
    verify.add_argument("--output", type=Path)
    for command in (export, diff, model, verify):
        command.add_argument("--format", choices=("json", "markdown"), default="json")
    args = parser.parse_args()
    try:
        if args.command == "export":
            if args.sqlite:
                result = inspect_sqlite(args.sqlite)
            elif args.duckdb:
                result = inspect_duckdb(args.duckdb)
            elif args.parquet:
                result = inspect_parquet(args.parquet)
            elif args.parquet_root:
                result = inspect_parquet_root(args.parquet_root)
            else:
                result = inspect_manifest(args.manifest)
        elif args.command == "compare":
            result = compare(read_document(args.before), read_document(args.after))
        elif args.command == "source":
            result = source_schema(args.model)
        else:
            expected, actual = source_schema(args.model), inspect_sqlite(args.sqlite)
            delta = compare(expected, actual)
            result = {"model": args.model, "matches_required": not (delta["removed"] or delta["modified"]),
                      "difference": delta}
        payload = (render_markdown(result) if args.format == "markdown" else
                   json.dumps(result, sort_keys=True, indent=2, ensure_ascii=False) + "\n")
        if args.output:
            fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                stream.write(payload)
        else:
            sys.stdout.write(payload)
    except Exception as exc:
        # Filesystem and database exception messages may contain private paths.
        code = str(exc) if isinstance(exc, ValueError) and str(exc).replace("_", "").isupper() else "SCHEMA_INSPECTION_FAILED"
        parser.exit(1, code + "\n")


if __name__ == "__main__":
    main()
