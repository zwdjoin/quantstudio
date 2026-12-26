"""Explicit TDX candidate format specifications. No format is inferred from a file."""
from dataclasses import asdict, dataclass
from datetime import datetime
import math
import struct

from .trust_registry import digest

TYPES = {"u32": "I", "i32": "i", "f32": "f", "u16": "H"}


@dataclass(frozen=True)
class Field:
    name: str
    offset: int
    type: str
    unit: str = "UNKNOWN"
    scale: str = "UNKNOWN"
    precision: str = "UNKNOWN"
    calculation: str = "UNKNOWN"
    adjustment: str = "UNKNOWN"
    status: str = "UNKNOWN"
    evidence: tuple = ()


@dataclass(frozen=True)
class FormatSpec:
    format_id: str
    version: str
    source_reference: str
    byte_order: str
    record_length: int
    fields: tuple
    date_encoding: str = "YYYYMMDD"
    markets: tuple = ("SSE", "SZSE")
    security_types: tuple = ("A_SHARE",)
    compatibility: str = "UNKNOWN"
    status: str = "UNKNOWN"

    def __post_init__(self):
        if self.byte_order not in ("<", ">") or not 1 <= self.record_length <= 256:
            raise ValueError("TDX_SPEC_LAYOUT")
        if self.date_encoding != "YYYYMMDD":
            raise ValueError("TDX_SPEC_DATE")
        used, names = set(), set()
        for f in self.fields:
            if f.type not in TYPES or f.offset < 0 or f.name in names:
                raise ValueError("TDX_SPEC_FIELD")
            end = f.offset + struct.calcsize(self.byte_order + TYPES[f.type])
            span = set(range(f.offset, end))
            if end > self.record_length or used & span:
                raise ValueError("TDX_SPEC_OFFSET")
            used |= span
            names.add(f.name)
        if not {"trade_date", "open", "high", "low", "close", "volume", "turnover"} <= names:
            raise ValueError("TDX_SPEC_REQUIRED")

    @property
    def fingerprint(self):
        return digest(asdict(self))


CANDIDATE = FormatSpec("tdx-day-candidate", "1", "project candidate; official specification UNKNOWN",
    "<", 32, tuple(Field(n, i * 4, t) for i, (n, t) in enumerate((
        ("trade_date", "u32"), ("open", "u32"), ("high", "u32"), ("low", "u32"),
        ("close", "u32"), ("turnover", "f32"), ("volume", "u32"), ("reserved", "u32")))))


class FormatRegistry:
    def __init__(self, specs=(CANDIDATE,)):
        self.specs = {}
        for spec in specs:
            key = (spec.format_id, spec.version)
            if key in self.specs:
                raise ValueError("TDX_SPEC_DUPLICATE")
            self.specs[key] = spec

    @classmethod
    def from_documents(cls, documents):
        specs = []
        for doc in documents:
            values = dict(doc)
            values["fields"] = tuple(Field(**f) for f in values["fields"])
            for key in ("markets", "security_types"):
                if key in values:
                    values[key] = tuple(values[key])
            specs.append(FormatSpec(**values))
        return cls(specs)

    def parse(self, data, format_id, version):
        spec = self.specs[(format_id, version)]
        records, issues, seen = [], [], set()
        size = spec.record_length
        if len(data) % size:
            issues.append({"offset": len(data) - len(data) % size, "reason": "TRUNCATED_TAIL"})
        previous = None
        for offset in range(0, len(data) - len(data) % size, size):
            raw = data[offset:offset + size]
            row = {f.name: struct.unpack_from(spec.byte_order + TYPES[f.type], raw, f.offset)[0]
                   for f in spec.fields}
            errors = []
            try:
                d = datetime.strptime(str(row["trade_date"]), "%Y%m%d").date().isoformat()
            except ValueError:
                d = None
                errors.append("INVALID_DATE")
            if d is not None:
                if d in seen:
                    errors.append("DUPLICATE_DATE")
                if previous and d < previous:
                    errors.append("DATE_ORDER")
                seen.add(d)
                previous = d
            if not all(math.isfinite(v) for v in row.values()):
                errors.append("NONFINITE")
            elif not (0 < row["low"] <= min(row["open"], row["close"])
                      <= max(row["open"], row["close"]) <= row["high"]):
                errors.append("OHLC_RANGE")
            if row["volume"] < 0 or row["turnover"] < 0:
                errors.append("NEGATIVE_ACTIVITY")
            record = {"offset": offset, "date": d, "raw": row, "issues": errors}
            records.append(record)
            issues.extend({"offset": offset, "reason": e} for e in errors)
        if not records:
            issues.append({"offset": 0, "reason": "EMPTY_FILE"})
        return {"format_id": format_id, "version": version, "spec_sha256": spec.fingerprint,
                "records": records, "issues": issues, "status": "UNKNOWN"}


FIELD_DESCRIPTIONS = {
    "open": "开盘价", "high": "最高价", "low": "最低价", "close": "收盘价",
    "volume": "成交量", "turnover": "成交额", "trade_date": "交易日期",
    "adjustment_factor": "复权因子", "available_at": "历史首次可用时间",
    "source_timestamp": "来源时间戳",
}


def field_dictionary(spec=CANDIDATE):
    fields = {f.name: f for f in spec.fields}
    result = {}
    for name, description in FIELD_DESCRIPTIONS.items():
        f = fields.get(name)
        result[name] = {"description": description, "type": f.type if f else "UNKNOWN",
            "unit": f.unit if f else "UNKNOWN", "precision": f.precision if f else "UNKNOWN",
            "calculation": f.calculation if f else "UNKNOWN", "source": spec.source_reference,
            "markets": spec.markets, "security_types": spec.security_types,
            "adjustment": f.adjustment if f else "UNKNOWN", "status": f.status if f else "UNKNOWN",
            "evidence": f.evidence if f else ()}
    return result


def compare_candidate(raw):
    """Compare the candidate decoder against the existing decoder on actual bytes.

    Agreement establishes decoder consistency only, not format authority or units.
    """
    from .tdx_real import inspect_bytes
    import hashlib
    old = inspect_bytes(raw)
    parsed = FormatRegistry().parse(raw, CANDIDATE.format_id, CANDIDATE.version)
    mismatches = []
    for a, b in zip(old, parsed["records"]):
        r = b["raw"]
        expected = tuple(a[k] for k in ("date_raw", "open_raw", "high_raw", "low_raw",
                                        "close_raw", "amount_raw", "volume_raw", "tail_raw"))
        actual = tuple(r[k] for k in ("trade_date", "open", "high", "low", "close",
                                      "turnover", "volume", "reserved"))
        if expected != actual:
            mismatches.append(a["source_row"])
    return {"format_id": CANDIDATE.format_id, "version": CANDIDATE.version,
            "sha256": hashlib.sha256(raw).hexdigest(), "records": len(old),
            "parsed_records": len(parsed["records"]), "mismatches": mismatches,
            "issues": parsed["issues"], "status": "PASS" if not mismatches
            and len(old) == len(parsed["records"]) and not parsed["issues"] else "REVIEW",
            "semantics": "UNKNOWN", "authorization": "UNKNOWN", "official_format": "UNKNOWN"}
