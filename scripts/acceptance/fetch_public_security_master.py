#!/usr/bin/env python3
"""Fetch public exchange identity tables into a private, non-repository directory."""
from __future__ import annotations

import argparse
import http.client
import hashlib
import json
import os
from pathlib import Path
import urllib.parse
import urllib.request
import time
from datetime import datetime, timezone


def _fetch(url: str, referer: str) -> tuple[bytes, dict, str]:
    last_error = None
    for attempt in range(3):
        request = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 QuantStudio local evidence collector",
            "Accept": "application/json,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,text/html,*/*",
            "Referer": referer,
        })
        try:
            with urllib.request.urlopen(request, timeout=40) as response:
                payload = response.read()
                return payload, dict(response.headers), response.geturl()
        except (OSError, urllib.error.URLError, http.client.IncompleteRead) as exc:
            last_error = exc
            if attempt < 2:
                time.sleep(0.5 * (attempt + 1))
    raise RuntimeError("PUBLIC_SOURCE_FETCH_FAILED") from last_error


def _create(path: Path, content: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(content)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private_output_dir", help="Existing owner-only directory outside repository")
    args = parser.parse_args()
    output = Path(args.private_output_dir)
    repo = Path(__file__).resolve().parents[2]
    if output.is_symlink() or not output.is_dir() or output.resolve() == repo or repo in output.resolve().parents:
        raise ValueError("PRIVATE_OUTPUT_DIRECTORY_REQUIRED")
    info = output.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise PermissionError("PRIVATE_OUTPUT_PERMISSIONS")
    sources = []
    base = "https://query.sse.com.cn/sseQuery/commonQuery.do"
    for stock_type in ("1", "2", "8"):
        params = {
            "jsonCallBack": "cb", "STOCK_TYPE": stock_type, "REG_PROVINCE": "",
            "CSRC_CODE": "", "STOCK_CODE": "",
            "sqlId": "COMMON_SSE_CP_GPJCTPZ_GPLB_GP_L",
            "COMPANY_STATUS": "2,4,5,7,8", "type": "inParams",
            "isPagination": "true", "pageHelp.cacheSize": "1",
            "pageHelp.beginPage": "1", "pageHelp.pageSize": "10000",
            "pageHelp.pageNo": "1", "pageHelp.endPage": "1",
        }
        url = base + "?" + urllib.parse.urlencode(params)
        data, headers, final = _fetch(url, "https://www.sse.com.cn/assortment/stock/list/share/")
        name = f"sse-stock-type-{stock_type}.json"
        _create(output / name, data)
        sources.append({"name": name, "source": "SSE public query API",
            "url": final, "query": params, "row_count": None,
            "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
            "content_type": headers.get("Content-Type")})
    xlsx_url = "https://www.szse.cn/api/report/ShowReport?" + urllib.parse.urlencode({
        "SHOWTYPE": "xlsx", "CATALOGID": "1110", "TABKEY": "tab1", "random": "0.693581009"})
    data, headers, final = _fetch(xlsx_url, "https://www.szse.cn/market/product/stock/list/index.html")
    name = "szse-a-share-list.xlsx"
    _create(output / name, data)
    sources.append({"name": name, "source": "SZSE public ShowReport XLSX",
        "url": final, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
        "content_type": headers.get("Content-Type")})
    bse_url = "https://www.bse.cn/service/code_mapping.html"
    data, headers, final = _fetch(bse_url, "https://www.bse.cn/")
    name = "bse-code-mapping.html"
    _create(output / name, data)
    sources.append({"name": name, "source": "BSE public old/new code mapping",
        "url": final, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
        "content_type": headers.get("Content-Type"), "etag": headers.get("ETag"),
        "last_modified": headers.get("Last-Modified")})
    # Official SSE on-exchange fund catalogue. The category field distinguishes
    # ETFs, LOFs, money-market funds and REITs; keep the original source rows.
    fund_params = {"isPagination": "false", "sqlId": "COMMON_JJZWZ_JJLB_L",
                   "CATEGORY": "F000", "type": "inParams", "jsonCallBack": "cb"}
    fund_url = "https://query.sse.com.cn/commonQuery.do?" + urllib.parse.urlencode(fund_params)
    data, headers, final = _fetch(fund_url, "https://etf.sse.com.cn/fundlist/")
    name = "sse-listed-funds.jsonp"
    _create(output / name, data)
    sources.append({"name": name, "source": "SSE public listed-fund catalogue API",
        "url": final, "query": fund_params, "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data), "content_type": headers.get("Content-Type")})
    parents = ["F000"]
    seen_parents = set()
    while parents:
        parent = parents.pop(0)
        if parent in seen_parents:
            continue
        seen_parents.add(parent)
        category_params = {"isPagination": "false", "sqlId": "COMMON_JJZWZ_JJLB_JJLX_C",
                           "CATEGORY_PARENT_CODE": parent, "jsonCallBack": "cb"}
        category_url = "https://query.sse.com.cn/commonQuery.do?" + urllib.parse.urlencode(category_params)
        data, headers, final = _fetch(category_url, "https://etf.sse.com.cn/fundlist/")
        name = f"sse-fund-categories-{parent}.jsonp"
        _create(output / name, data)
        sources.append({"name": name, "source": "SSE public fund category catalogue API",
            "url": final, "query": category_params, "sha256": hashlib.sha256(data).hexdigest(),
            "bytes": len(data), "content_type": headers.get("Content-Type")})
        start, end = data.find(b"("), data.rfind(b")")
        if start < 0 or end <= start:
            raise ValueError("SSE_FUND_CATEGORY_SHAPE")
        response = json.loads(data[start + 1:end])
        children = response.get("result")
        if not isinstance(children, list):
            raise ValueError("SSE_FUND_CATEGORY_SHAPE")
        parents.extend(item["CATEGORY_CODE"] for item in children
                       if item.get("CATEGORY_CODE") and item["CATEGORY_CODE"] not in seen_parents)
        if len(seen_parents) + len(parents) > 100:
            raise ValueError("SSE_FUND_CATEGORY_LIMIT")
    index_params = {"isPagination": "false", "sqlId": "DB_SZZSLB_ZSLB",
                    "jsonCallBack": "cb"}
    index_url = "https://query.sse.com.cn/commonSoaQuery.do?" + urllib.parse.urlencode(index_params)
    data, headers, final = _fetch(index_url, "https://www.sse.com.cn/market/sseindex/indexlist/")
    name = "sse-index-catalogue.jsonp"
    _create(output / name, data)
    sources.append({"name": name, "source": "SSE public index catalogue API",
        "url": final, "query": index_params, "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data), "content_type": headers.get("Content-Type")})
    for name, catalog_id, page, source in (
        ("szse-all-fund-list.xlsx", "1105", "https://www.szse.cn/market/product/list/all/index.html",
         "SZSE public all-fund catalogue XLSX"),
        ("szse-etf-list.xlsx", "1945", "https://www.szse.cn/market/product/list/etfList/index.html",
         "SZSE public ETF catalogue XLSX"),
        ("szse-lof-list.xlsx", "1945_LOF", "https://www.szse.cn/market/product/list/lofFundList/index.html",
         "SZSE public LOF catalogue XLSX"),
        ("szse-reit-list.xlsx", "scsj_cpml_jj_jcssjjlb", "https://www.szse.cn/market/product/list/reits/index.html",
         "SZSE public REIT catalogue XLSX"),
    ):
        fund_url = "https://www.szse.cn/api/report/ShowReport?" + urllib.parse.urlencode({
            "SHOWTYPE": "xlsx", "CATALOGID": catalog_id, "random": "0.41782031"})
        data, headers, final = _fetch(fund_url, page)
        _create(output / name, data)
        sources.append({"name": name, "source": source, "url": final,
            "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
            "content_type": headers.get("Content-Type")})
    # SZSE exposes these as public XLSX catalogues.  The name-change feed
    # identifies issuer-name events, not necessarily security short-name
    # effective intervals; the suspension/delisting export may be empty.
    for name, catalog_id, page, source in (
        ("szse-name-change-history.xlsx", "SSGSGMXX",
         "https://www.szse.cn/market/stock/changename/",
         "SZSE public name-change history export"),
        ("szse-suspension-delisting.xlsx", "1793_ssgs",
         "https://www.szse.cn/market/stock/suspend/",
         "SZSE public suspension/delisting export"),
    ):
        history_url = "https://www.szse.cn/api/report/ShowReport?" + urllib.parse.urlencode({
            "SHOWTYPE": "xlsx", "CATALOGID": catalog_id})
        data, headers, final = _fetch(history_url, page)
        _create(output / name, data)
        sources.append({"name": name, "source": source, "url": final,
            "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
            "content_type": headers.get("Content-Type")})
    for source in sources:
        source["acquired_at_utc"] = datetime.now(timezone.utc).isoformat()
        metadata = output / (source["name"] + ".meta.json")
        _create(metadata, json.dumps(source, ensure_ascii=False, indent=2).encode())
    print(json.dumps({"sources": sources, "output_mode": oct(output.stat().st_mode & 0o777)},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
