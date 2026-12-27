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
import uuid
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


def _jsonp(path: Path) -> dict:
    raw = path.read_text(encoding="utf-8-sig")
    start, end = raw.find("("), raw.rfind(")")
    if start < 0 or end <= start:
        raise ValueError("PUBLIC_JSONP_SHAPE")
    value = json.loads(raw[start + 1:end])
    if not isinstance(value, dict) or not isinstance(value.get("result"), list):
        raise ValueError("PUBLIC_JSONP_SHAPE")
    return value


def read_sse_fund_taxonomy(source_dir: Path) -> tuple[dict[str, str], dict[str, str], int]:
    top = _jsonp(source_dir / "sse-fund-categories-F000.jsonp")["result"]
    top_names = {item["CATEGORY_CODE"]: item["CATEGORY_NAME"] for item in top
                 if item.get("CATEGORY_CODE") and item.get("CATEGORY_NAME")}
    type_by_parent = {}
    for code, name in top_names.items():
        if name == "ETF":
            type_by_parent[code] = "ETF"
        elif "LOF" in name or "货币市场基金" in name:
            type_by_parent[code] = "FUND"
        elif "REIT" in name or "不动产" in name:
            type_by_parent[code] = "REIT"
    parent_by_code = {}
    descendants_count = 0
    for path in source_dir.glob("sse-fund-categories-*.jsonp"):
        parent = path.stem.removeprefix("sse-fund-categories-")
        if parent == "F000":
            continue
        rows = _jsonp(path)["result"]
        descendants_count += len(rows)
        for item in rows:
            if item.get("CATEGORY_CODE") and item.get("CATEGORY_PARENT_CODE"):
                parent_by_code[item["CATEGORY_CODE"]] = item["CATEGORY_PARENT_CODE"]
    category_types = dict(type_by_parent)
    for category in parent_by_code:
        current, seen = category, set()
        while current not in type_by_parent and current in parent_by_code and current not in seen:
            seen.add(current)
            current = parent_by_code[current]
        category_types[category] = type_by_parent.get(current, "UNKNOWN")
    return top_names, category_types, descendants_count


def read_sse_funds(path: Path, category_types: dict[str, str]) -> list[SecurityMasterRow]:
    payload, version = _jsonp(path), _sha(path)
    rows = []
    for item in payload["result"]:
        code = (item.get("FUND_CODE") or "").strip()
        category = (item.get("CATEGORY") or "").strip()
        if not re.fullmatch(r"\d{6}", code):
            continue
        instrument_type = category_types.get(category, "UNKNOWN")
        listed = item.get("LISTING_DATE")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", listed or ""):
            listed = None
        rows.append(SecurityMasterRow("SSE_LISTED_FUND_API", version,
            f"sse:fund:{code}:{category}:{listed or 'unknown'}", code, "SSE", instrument_type,
            (item.get("FUND_ABBR") or item.get("FUND_EXPANSION_ABBR") or "UNKNOWN").strip(), listed))
    return rows


def read_sse_indexes(path: Path) -> list[SecurityMasterRow]:
    payload, version = _jsonp(path), _sha(path)
    rows = []
    for item in payload["result"]:
        code = (item.get("indexCode") or "").strip()
        if not re.fullmatch(r"\d{6}", code):
            continue
        rows.append(SecurityMasterRow("SSE_INDEX_CATALOGUE_API", version,
            f"sse:index:{code}:{item.get('launchDay') or 'unknown'}", code, "SSE", "INDEX",
            (item.get("indexName") or item.get("indexFullName") or "UNKNOWN").strip(), None))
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


def _xlsx_rows(path: Path) -> list[dict[str, str]]:
    def column_index(cell_ref: str) -> int:
        letters = re.match(r"[A-Za-z]+", cell_ref)
        if not letters:
            raise ValueError("XLSX_CELL_REFERENCE")
        result = 0
        for char in letters.group(0).upper():
            result = result * 26 + ord(char) - ord("A") + 1
        return result - 1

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
                cells = {}
                for cell in row.findall("{*}c"):
                    value = cell.find("{*}v")
                    text = value.text if value is not None else ""
                    if cell.attrib.get("t") == "s" and text:
                        text = shared[int(text)]
                    elif cell.attrib.get("t") == "inlineStr":
                        text = "".join(node.text or "" for node in cell.findall(".//{*}t"))
                    cells[column_index(cell.attrib.get("r", ""))] = text.strip()
                values = [cells.get(index, "") for index in range(max(cells, default=-1) + 1)]
                table.append(values)
            if not table:
                continue
            headers = table[0]
            for values in table[1:]:
                rows.append({header.strip(): value.strip() for header, value in zip(headers, values)})
        return rows


def read_szse_funds(path: Path) -> list[SecurityMasterRow]:
    version = _sha(path)
    types = {"ETF": "ETF", "LOF": "FUND", "不动产基金": "REIT"}
    rows = []
    for item in _xlsx_rows(path):
        code = (item.get("基金代码") or "").strip()
        name = (item.get("基金简称") or "UNKNOWN").strip()
        category = (item.get("基金类别") or "").strip()
        listed = (item.get("上市日期") or "").strip()
        if not re.fullmatch(r"\d{6}", code):
            continue
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", listed):
            listed = None
        rows.append(SecurityMasterRow("SZSE_ALL_FUND_PUBLIC_XLSX", version,
            f"szse:fund:{code}:{category}:{listed or 'unknown'}", code, "SZSE",
            types.get(category, "UNKNOWN"), name, listed))
    return rows


def read_szse_fund_category(path: Path, code_header: str, name_header: str,
                            category: str, source_id: str) -> list[SecurityMasterRow]:
    version = _sha(path)
    rows = []
    for item in _xlsx_rows(path):
        code = (item.get(code_header) or "").strip()
        name = (item.get(name_header) or "UNKNOWN").strip()
        if re.fullmatch(r"\d{6}", code):
            rows.append(SecurityMasterRow(source_id, version, f"szse:{category.lower()}:{code}",
                code, "SZSE", category, name, None))
    return rows


def read_szse_history_evidence(source_dir: Path) -> dict:
    """Summarize history exports without treating issuer names as aliases."""
    changes = _xlsx_rows(source_dir / "szse-name-change-history.xlsx")
    suspensions = _xlsx_rows(source_dir / "szse-suspension-delisting.xlsx")
    valid = [row for row in changes
             if re.fullmatch(r"\d{6}", (row.get("证券代码") or "").strip())
             and re.fullmatch(r"\d{4}-\d{2}-\d{2}", (row.get("变更日期") or "").strip())]
    dates = sorted(row["变更日期"] for row in valid)
    return {
        "szse_name_change_export": {
            "rows": len(changes), "valid_code_date_rows": len(valid),
            "unique_codes": len({row["证券代码"].strip() for row in valid}),
            "date_range": [dates[0], dates[-1]] if dates else None,
            "fields": sorted(changes[0]) if changes else [],
            "identity_limit": "issuer full-name events; does not establish security short-name aliases or complete effective intervals",
        },
        "szse_suspension_delisting_export": {
            "rows": len(suspensions), "fields": sorted(suspensions[0]) if suspensions else [],
            "interpretation": "current export has no rows; this does not prove no historical suspensions or delistings",
        },
    }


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
    sse_top_categories, sse_category_types, taxonomy_count = read_sse_fund_taxonomy(source_dir)
    sse_funds = read_sse_funds(source_dir / "sse-listed-funds.jsonp", sse_category_types)
    source_rows.extend(sse_funds)
    source_rows.extend(read_sse_indexes(source_dir / "sse-index-catalogue.jsonp"))
    szse_funds = read_szse_funds(source_dir / "szse-all-fund-list.xlsx")
    source_rows.extend(szse_funds)
    category_checks = {}
    for category, filename, source_id in (
        ("ETF", "szse-etf-list.xlsx", "SZSE_ETF_PUBLIC_XLSX"),
        ("FUND", "szse-lof-list.xlsx", "SZSE_LOF_PUBLIC_XLSX"),
        ("REIT", "szse-reit-list.xlsx", "SZSE_REIT_PUBLIC_XLSX"),
    ):
        specific = read_szse_fund_category(source_dir / filename, "证券代码", "证券简称",
                                           category, source_id)
        primary = {row.code: row for row in szse_funds if row.instrument_type == category}
        secondary = {row.code: row for row in specific}
        shared = primary.keys() & secondary.keys()
        category_checks[category] = {
            "primary_rows": len(primary), "specific_list_rows": len(secondary),
            "code_intersection": len(shared), "primary_only_codes": len(primary.keys() - secondary.keys()),
            "specific_only_codes": len(secondary.keys() - primary.keys()),
            "name_disagreements": sum(primary[code].name != secondary[code].name for code in shared),
        }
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
        selected = item.get("selected_candidate")
        if selected is None:
            current = [row for row in item["candidates"] if not row.historical_alias]
            selected = current[0] if current else None
        listed = selected.listed_date if selected else None
        first, last, count = ranges[item["source_file_id"]]
        if listed and first[:10] < listed:
            item["status"] = "MANUAL_REVIEW_PRE_LISTING_RECORDS"
            item["range_check"] = {"first_date": first[:10], "last_date": last[:10],
                                   "listed_date": listed, "row_count": count}
            prelisting += 1
    provenance = {}
    taxonomy_names = tuple(path.name for path in sorted(source_dir.glob("sse-fund-categories-*.jsonp")))
    source_names = ("sse-stock-type-1.json", "sse-stock-type-2.json", "sse-stock-type-8.json",
                    "szse-a-share-list.xlsx", "bse-code-mapping.html", "sse-listed-funds.jsonp",
                    "sse-index-catalogue.jsonp",
                    "szse-all-fund-list.xlsx", "szse-etf-list.xlsx",
                    "szse-lof-list.xlsx", "szse-reit-list.xlsx",
                    "szse-name-change-history.xlsx", "szse-suspension-delisting.xlsx") + taxonomy_names
    for name in source_names:
        meta = source_dir / (name + ".meta.json")
        if meta.is_file():
            record = json.loads(meta.read_text(encoding="utf-8"))
            provenance[name] = {key: record.get(key) for key in
                                ("source", "url", "saved_at_utc", "acquired_at_utc", "bytes",
                                 "row_count", "parsed_rows", "content_type")}
    conflict_reasons = {}
    for item in matches:
        if item["status"] == "CONFLICT":
            reason = item.get("conflict_reason") or "SOURCE_ROWS_DISAGREE"
            conflict_reasons[reason] = conflict_reasons.get(reason, 0) + 1
    summary = summarize_matches(matches) | {
        "audit_batch_id": str(uuid.uuid4()),
        "raw_version": manifest["summary"]["version"],
        "source_rows": len(source_rows),
        "source_row_counts": {source_id: sum(row.source_id == source_id for row in source_rows)
                              for source_id in sorted({row.source_id for row in source_rows})},
        "szse_fund_category_cross_checks": category_checks,
        "sse_fund_taxonomy": {"top_level_categories": sse_top_categories,
                               "parsed_subcategories": taxonomy_count,
                               "unclassified_fund_rows": sum(row.instrument_type == "UNKNOWN" for row in sse_funds)},
        "historical_source_evidence": read_szse_history_evidence(source_dir),
        "source_versions": {name: _sha(source_dir / name) for name in source_names},
        "source_provenance": provenance,
        "conflict_reason_counts": dict(sorted(conflict_reasons.items())),
        "history_status": "NOT_VERIFIED beyond source-provided listing dates and explicit code mapping rows",
        "records_before_source_listed_date": prelisting,
        "file_prefix_role": "WEAK_VENUE_HINT_ONLY; source code, venue and type rows are required; disagreement is isolated",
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
