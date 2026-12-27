#!/usr/bin/env python3
"""Fetch public exchange identity tables into a private, non-repository directory."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import urllib.parse
import urllib.request
from datetime import datetime, timezone


def _fetch(url: str, referer: str) -> tuple[bytes, dict, str]:
    request = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 QuantStudio local evidence collector",
        "Accept": "application/json,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,text/html,*/*",
        "Referer": referer,
    })
    with urllib.request.urlopen(request, timeout=40) as response:
        return response.read(), dict(response.headers), response.geturl()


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
    for source in sources:
        source["acquired_at_utc"] = datetime.now(timezone.utc).isoformat()
        metadata = output / (source["name"] + ".meta.json")
        _create(metadata, json.dumps(source, ensure_ascii=False, indent=2).encode())
    print(json.dumps({"sources": sources, "output_mode": oct(output.stat().st_mode & 0o777)},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
