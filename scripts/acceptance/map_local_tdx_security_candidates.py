#!/usr/bin/env python3
"""Build a private exact-code TDX security identity candidate/review queue."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from zipfile import ZipFile
from xml.etree import ElementTree as ET
import duckdb

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "src"))
from pfrt.datasets.day_store import manifest_at, verified_path
from pfrt.datasets.security_master_candidates import SecurityMasterRow, match_security_candidates, summarize_matches


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _write_private(path: Path, content: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(fd, "wb") as output:
        output.write(content)


def read_sse(path: Path, stock_type: str) -> list[SecurityMasterRow]:
    raw = path.read_text(encoding="utf-8-sig")
    payload = json.loads(raw[raw.find("(") + 1:raw.rfind(")")])
    if not isinstance(payload.get("result"), list):
        raise ValueError("SSE_SOURCE_SHAPE")
    key = "B_STOCK_CODE" if stock_type == "2" else "A_STOCK_CODE"
    version = _sha(path)
    rows = []
    for item in payload["result"]:
        code = (item.get(key) or "").strip()
        if not re.fullmatch(r"\d{6}", code):
            continue
        listed = item.get("LIST_DATE")
        listed = listed if re.fullmatch(r"\d{8}", listed or "") else None
        if listed:
            listed = f"{listed[:4]}-{listed[4:6]}-{listed[6:8]}"
        delisted = item.get("DELIST_DATE")
        delisted = delisted if re.fullmatch(r"\d{8}", delisted or "") else None
        if delisted:
            delisted = f"{delisted[:4]}-{delisted[4:6]}-{delisted[6:8]}"
        rows.append(SecurityMasterRow("SSE_PUBLIC_API", version,
            f"sse:{stock_type}:{code}:{listed or 'unknown'}", code, "SSE", "EQUITY",
            item.get("SEC_NAME_CN") or item.get("COMPANY_ABBR") or "UNKNOWN", listed, delisted))
    return rows


def read_szse_xlsx(path: Path) -> list[SecurityMasterRow]:
    version = _sha(path)
    with ZipFile(path) as archive:
        shared = []
        if "xl/sharedStrings.xml" in archive.namelist():
            root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
            shared = ["".join(text.text or "" for text in item.findall(".//{*}t"))
                      for item in root.findall("{*}si")]
        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        targets = {item.attrib["Id"]: item.attrib["Target"] for item in rels}
        rows = []
        for sheet in workbook.findall(".//{*}sheet"):
            target = targets[sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]].lstrip("/")
            target = target if target.startswith("xl/") else "xl/" + target
            root = ET.fromstring(archive.read(target))
            table = []
            for row in root.findall(".//{*}sheetData/{*}row"):
                values = []
                for cell in row.findall("{*}c"):
                    value = cell.find("{*}v")
                    text = value.text if value is not None else ""
                    if cell.attrib.get("t") == "s" and text:
                        text = shared[int(text)]
                    elif cell.attrib.get("t") == "inlineStr":
                        text = "".join(node.text or "" for node in cell.findall(".//{*}t"))
                    values.append(text)
                table.append(values)
            if not table:
                continue
            headers = table[0]
            for values in table[1:]:
                item = dict(zip(headers, values))
                code = (item.get("A股代码") or "").split(".")[0].strip().zfill(6)
                if not re.fullmatch(r"\d{6}", code):
                    continue
                listed = item.get("A股上市日期") or None
                rows.append(SecurityMasterRow("SZSE_PUBLIC_XLSX", version,
                    f"szse:{code}:{listed or 'unknown'}", code, "SZSE", "EQUITY",
                    (item.get("A股简称") or "UNKNOWN").strip(), listed))
        return rows


def read_bse_mapping(path: Path) -> list[SecurityMasterRow]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    version = _sha(path)
    rows = []
    for record in re.findall(r"<tr[^>]*>(.*?)</tr>", raw, re.I | re.S):
        cells = [re.sub(r"<[^>]+>", "", value).strip()
                 for value in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", record, re.I | re.S)]
        if len(cells) < 5 or not cells[0].isdigit():
            continue
        _, name, listed, old_code, new_code = cells[:5]
        match = re.fullmatch(r"(\d{4})/(\d{1,2})/(\d{1,2})", listed)
        date = f"{match.group(1)}-{int(match.group(2)):02d}-{int(match.group(3)):02d}" if match else None
        if re.fullmatch(r"\d{6}", new_code):
            rows.append(SecurityMasterRow("BSE_CODE_MAPPING", version,
                f"bse:new:{new_code}:{date or 'unknown'}", new_code, "BSE", "EQUITY", name, date))
        if re.fullmatch(r"\d{6}", old_code):
            rows.append(SecurityMasterRow("BSE_CODE_MAPPING", version,
                f"bse:old:{old_code}:{new_code}", old_code, "BSE", "EQUITY", name, date,
                historical_alias=True))
    return rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw-root", required=True)
    parser.add_argument("--source-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    root, manifest = manifest_at(args.raw_root)
    source_dir, output_dir = Path(args.source_dir), Path(args.output_dir)
    if source_dir.is_symlink() or output_dir.is_symlink() or not source_dir.is_dir() or not output_dir.is_dir():
        raise ValueError("PRIVATE_DIRECTORY_REQUIRED")
    for path in (Path(args.raw_root), source_dir, output_dir):
        resolved = path.resolve()
        if resolved == ROOT or ROOT in resolved.parents:
            raise ValueError("PRIVATE_PATH_MUST_BE_OUTSIDE_REPOSITORY")
    for path in (source_dir, output_dir):
        info = path.stat()
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise PermissionError("PRIVATE_DIRECTORY_PERMISSIONS")
    source_rows = []
    for stock_type in ("1", "2", "8"):
        source_rows.extend(read_sse(source_dir / f"sse-stock-type-{stock_type}.json", stock_type))
    source_rows.extend(read_szse_xlsx(source_dir / "szse-a-share-list.xlsx"))
    source_rows.extend(read_bse_mapping(source_dir / "bse-code-mapping.html"))
    matches = match_security_candidates(manifest["hashes"].keys(), source_rows)
    paths = [str(verified_path(root, part)) for part in manifest["parts"].values()]
    with duckdb.connect() as db:
        db.execute("SET threads=4")
        db.execute("SET memory_limit='2GB'")
        ranges = {symbol: (first.isoformat() if hasattr(first, "isoformat") else str(first),
                           last.isoformat() if hasattr(last, "isoformat") else str(last), count)
                  for symbol, first, last, count in db.execute(
                      "SELECT symbol,min(trade_date),max(trade_date),count(*) "
                      "FROM read_parquet(?) GROUP BY symbol", [paths]).fetchall()}
    prelisting = 0
    for item in matches:
        if item["status"] != "AUTO_CONFIRMED_CURRENT_IDENTITY":
            continue
        current = [row for row in item["candidates"] if not row.historical_alias]
        listed = current[0].listed_date if current else None
        first, last, count = ranges[item["source_file_id"]]
        if listed and first[:10] < listed:
            item["status"] = "MANUAL_REVIEW_PRE_LISTING_RECORDS"
            item["range_check"] = {"first_date": first[:10], "last_date": last[:10],
                                   "listed_date": listed, "row_count": count}
            prelisting += 1
    provenance = {}
    for name in ("sse-stock-type-1.json", "sse-stock-type-2.json", "sse-stock-type-8.json",
                 "szse-a-share-list.xlsx", "bse-code-mapping.html"):
        meta = source_dir / (name + ".meta.json")
        if meta.is_file():
            record = json.loads(meta.read_text(encoding="utf-8"))
            provenance[name] = {key: record.get(key) for key in
                                ("source", "url", "saved_at_utc", "bytes", "row_count", "parsed_rows")}
    summary = summarize_matches(matches) | {
        "raw_version": manifest["summary"]["version"],
        "source_rows": len(source_rows),
        "source_versions": {name: _sha(source_dir / name) for name in (
            "sse-stock-type-1.json", "sse-stock-type-2.json", "sse-stock-type-8.json",
            "szse-a-share-list.xlsx", "bse-code-mapping.html")},
        "source_provenance": provenance,
        "history_status": "NOT_VERIFIED beyond source-provided listing dates and explicit code mapping rows",
        "records_before_source_listed_date": prelisting,
        "filename_prefix_used_for_identity": False,
    }
    candidate_path = output_dir / "m15-identity-candidates.jsonl"
    _write_private(candidate_path, b"".join((json.dumps(item, ensure_ascii=False, default=lambda x: x.__dict__, separators=(",", ":")) + "\n").encode() for item in matches))
    summary["candidate_file_sha256"] = _sha(candidate_path)
    report_path = output_dir / "m15-identity-summary.json"
    _write_private(report_path, json.dumps(summary, ensure_ascii=False, indent=2).encode())
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
