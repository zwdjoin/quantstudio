"""Bounded CSV preflight for synthetic, unadjusted CNY equity bars."""
import base64
import csv
from io import StringIO

from .model import utc

FIELDS = ("instrument_id", "trade_date", "open", "high", "low", "close",
          "volume", "turnover", "available_at", "revision")


def decode_csv(envelope, manifest, master, as_of):
    if set(envelope) != {"format", "content", "encoding", "mapping"}:
        raise ValueError("CSV_FIELDS")
    if (manifest["source"], manifest["license"]) != ("synthetic-m11", "project-test-only"):
        raise ValueError("CSV_LICENSE")
    encoding = envelope["encoding"]
    if encoding not in ("utf-8-sig", "gb18030"):
        raise ValueError("CSV_ENCODING")
    text = base64.b64decode(envelope["content"], validate=True).decode(encoding)
    mapping = envelope["mapping"]
    if not isinstance(mapping, dict) or set(mapping) != set(FIELDS):
        raise ValueError("CSV_MAPPING")
    data = {k: manifest[k] for k in (
        "calendar", "instruments", "source", "license", "master", "issuers", "sessions"
    )}
    data.update(facts=[], actions=[], factors=[], market_bar=[])
    equities = {x["instrument_id"] for x in manifest["master"] if x["asset_type"] == "equity"}
    reader = csv.reader(StringIO(text, newline=""), strict=True)
    try:
        header = next(reader, [])
        if (len(header) != len(FIELDS) or len(set(header)) != len(header)
                or set(header) != set(mapping.values()) or "" in header):
            raise ValueError("CSV_HEADER")
        for values in reader:
            if len(values) != len(header):
                raise ValueError("CSV_WIDTH")
            columns = dict(zip(header, values))
            row = {key: columns[name] for key, name in mapping.items()}
            if row["instrument_id"] not in equities or utc(row["available_at"]) > utc(as_of):
                raise ValueError("CSV_SCOPE")
            if not row["revision"].isascii() or not row["revision"].isdigit():
                raise ValueError("CSV_REVISION")
            row.update(period="1d", currency="CNY", status="TRADING", quality="VALID",
                       source=data["source"], revision=int(row["revision"]),
                       event_time=master.close_utc(row["trade_date"]).isoformat())
            data["market_bar"].append(row)
    except csv.Error:
        raise ValueError("CSV_SYNTAX") from None
    if not data["market_bar"]:
        raise ValueError("CSV_EMPTY")
    return data
