"""Fixed-seed synthetic Center scale payloads for isolated Level 2A checks."""
from datetime import date, timedelta
import gzip
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import random
import re

GENERATOR_VERSION = "center-scale-v1"
SOURCE = "synthetic-m11"
LICENSE = "project-test-only"
MAX_ROWS = 1_000_000
SESSION = [["09:30:00", "11:30:00"], ["13:00:00", "15:00:00"]]


def _trading_days(count: int) -> list[str]:
    days = []
    current = date(2020, 1, 2)
    while len(days) < count:
        if current.weekday() < 5:
            days.append(current.isoformat())
        current += timedelta(days=1)
    return days


def _bar_row(ordinal: int, day_count: int, instruments: list[str], calendar: list[str], rng: random.Random) -> dict:
    instrument_index, day_index = divmod(ordinal, day_count)
    trade_date = calendar[day_index]
    close_cents = 1_000 + rng.randrange(90_000) + day_index % 17
    open_cents, high_cents, low_cents = close_cents - 2, close_cents + 5, close_cents - 7
    close = f"{close_cents // 100}.{close_cents % 100:02d}"
    return {
        "instrument_id": instruments[instrument_index], "period": "1d", "trade_date": trade_date,
        "open": f"{open_cents // 100}.{open_cents % 100:02d}",
        "high": f"{high_cents // 100}.{high_cents % 100:02d}",
        "low": f"{low_cents // 100}.{low_cents % 100:02d}",
        "close": close, "volume": "100", "turnover": str(close_cents),
        "status": "TRADING", "source": SOURCE, "currency": "CNY", "quality": "VALID",
        "event_time": f"{trade_date}T07:00:00Z", "available_at": f"{trade_date}T07:01:00Z", "revision": 1,
    }


def _require_seeded_payload(payload: dict, row_count: int, seed: int) -> None:
    if type(row_count) is not int or not 1 <= row_count <= MAX_ROWS:
        raise ValueError("SCALE_SYNTHETIC_REGENERATION_MISMATCH")
    day_count = min(1_000, row_count)
    instrument_count = (row_count + day_count - 1) // day_count
    calendar = _trading_days(day_count)
    instruments = [f"INS_L2A_{i:05d}" for i in range(instrument_count)]
    top = {"calendar", "instruments", "source", "license", "facts", "actions", "master", "issuers", "sessions", "market_bar", "factors"}
    if not isinstance(payload, dict) or set(payload) != top:
        raise ValueError("SCALE_SYNTHETIC_REGENERATION_MISMATCH")
    if (payload["calendar"] != calendar or payload["instruments"] != instruments
            or payload["source"] != SOURCE or payload["license"] != LICENSE
            or payload["facts"] != [] or payload["actions"] != [] or payload["factors"] != []
            or payload["sessions"] != {d: [list(x) for x in SESSION] for d in calendar}):
        raise ValueError("SCALE_SYNTHETIC_REGENERATION_MISMATCH")
    expected_issuers = [{"issuer_id": f"ISS_L2A_{i:05d}", "name": f"Synthetic Level2A Issuer {i:05d}"} for i in range(instrument_count)]
    expected_master = []
    for i, ident in enumerate(instruments):
        expected_master.append({
            "instrument_id": ident, "issuer_id": f"ISS_L2A_{i:05d}", "exchange": "XSHG" if i % 2 == 0 else "XSHE",
            "market": "CN", "asset_type": "equity", "timezone": "Asia/Shanghai", "listed_on": calendar[0], "delisted_on": None,
            "aliases": [{"code": f"L2A{i:06d}", "name": f"Synthetic Level2A {i:05d}", "valid_from": calendar[0], "valid_to": None}],
        })
    if payload["issuers"] != expected_issuers or payload["master"] != expected_master:
        raise ValueError("SCALE_SYNTHETIC_REGENERATION_MISMATCH")
    bars = payload["market_bar"]
    if not isinstance(bars, list) or len(bars) != row_count:
        raise ValueError("SCALE_SYNTHETIC_REGENERATION_MISMATCH")
    rng = random.Random(seed)
    for ordinal, actual in enumerate(bars):
        if actual != _bar_row(ordinal, day_count, instruments, calendar, rng):
            raise ValueError("SCALE_SYNTHETIC_REGENERATION_MISMATCH")


def build_payload(row_count: int, seed: int = 320032) -> dict:
    """Build a schema-v2 synthetic payload with exactly ``row_count`` daily bars.

    Rows are spread across at most 1,000 synthetic instruments and 1,000
    generated weekdays. This intentionally respects the existing Center limit
    of 1,000,000 records per dataset and requires no checked-in fixture data.
    """
    if type(row_count) is not int or not 1 <= row_count <= MAX_ROWS:
        raise ValueError("ROW_COUNT_LIMIT")
    if type(seed) is not int or seed < 0:
        raise ValueError("SEED_INVALID")
    day_count = min(1_000, row_count)
    instrument_count = (row_count + day_count - 1) // day_count
    calendar = _trading_days(day_count)
    rng = random.Random(seed)
    instruments = [f"INS_L2A_{i:05d}" for i in range(instrument_count)]
    source = SOURCE
    payload = {
        "calendar": calendar,
        "instruments": instruments,
        "source": source,
        "license": LICENSE,
        "facts": [],
        "actions": [],
        "master": [],
        "issuers": [],
        "sessions": {d: [list(x) for x in SESSION] for d in calendar},
        "market_bar": [],
        "factors": [],
    }
    for i, ident in enumerate(instruments):
        exchange = "XSHG" if i % 2 == 0 else "XSHE"
        issuer = f"ISS_L2A_{i:05d}"
        alias = f"L2A{i:06d}"
        payload["issuers"].append({"issuer_id": issuer, "name": f"Synthetic Level2A Issuer {i:05d}"})
        payload["master"].append({
            "instrument_id": ident,
            "issuer_id": issuer,
            "exchange": exchange,
            "market": "CN",
            "asset_type": "equity",
            "timezone": "Asia/Shanghai",
            "listed_on": calendar[0],
            "delisted_on": None,
            "aliases": [{"code": alias, "name": f"Synthetic Level2A {i:05d}", "valid_from": calendar[0], "valid_to": None}],
        })
    for ordinal in range(row_count):
        payload["market_bar"].append(_bar_row(ordinal, day_count, instruments, calendar, rng))
    return payload


def _identity(manifest: dict) -> str:
    identity = {key: value for key, value in manifest.items() if key != "package_id"}
    return hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:24]


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _uncompressed_size(path: Path) -> int:
    total = 0
    with gzip.open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            total += len(block)
    return total


def write_scale_package(payload: dict, package_dir: Path, seed: int = 320032, source_commit: str = "") -> dict:
    """Write deterministic synthetic JSON compressed to gzip plus a manifest."""
    row_count = len(payload.get("market_bar", ()))
    if type(seed) is not int or seed < 0 or not re.fullmatch(r"[0-9a-f]{40}", source_commit):
        raise ValueError("SCALE_PACKAGE_IDENTITY")
    if payload.get("source") != SOURCE or payload.get("license") != LICENSE:
        raise ValueError("SCALE_PACKAGE_PROVENANCE")
    _require_seeded_payload(payload, row_count, seed)
    root = Path(package_dir)
    if root.exists() and (root.is_symlink() or not root.is_dir() or any(root.iterdir())):
        raise ValueError("SCALE_PACKAGE_DIRECTORY")
    root.mkdir(parents=True, exist_ok=True)
    relative = PurePosixPath("data/market-bars.synthetic.json.gz")
    data_path = root.joinpath(*relative.parts)
    data_path.parent.mkdir(parents=True, exist_ok=True)
    with data_path.open("wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0, compresslevel=6) as compressed:
            with io.TextIOWrapper(compressed, encoding="utf-8", newline="") as text:
                json.dump(payload, text, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    manifest = {
        "format_version": "1", "classification": "synthetic", "schema_version": 2,
        "source_commit": source_commit,
        "profile": {"level": "2A", "dataset": "market_bar", "rows": row_count},
        "generator": {"name": GENERATOR_VERSION, "seed": seed},
        "source": SOURCE, "license": LICENSE,
        "files": [{"path": relative.as_posix(), "classification": "synthetic", "bytes": data_path.stat().st_size,
                   "uncompressed_bytes": _uncompressed_size(data_path), "sha256": _file_sha256(data_path), "rows": row_count}],
    }
    manifest["package_id"] = _identity(manifest)
    (root / "manifest.json").write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return manifest


def read_scale_package(package_dir: Path) -> tuple[dict, dict]:
    """Check allowlist, manifest identity, compressed hash and payload before Center."""
    root = Path(package_dir).resolve(strict=True)
    manifest_path = root / "manifest.json"
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise ValueError("SCALE_MANIFEST_MISSING")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("format_version") != "1" or manifest.get("classification") != "synthetic" or manifest.get("schema_version") != 2:
        raise ValueError("SCALE_MANIFEST_CONTRACT")
    if manifest.get("source") != SOURCE or manifest.get("license") != LICENSE:
        raise ValueError("SCALE_PACKAGE_PROVENANCE")
    generator = manifest.get("generator")
    if (not isinstance(generator, dict) or generator.get("name") != GENERATOR_VERSION
            or type(generator.get("seed")) is not int or generator["seed"] < 0):
        raise ValueError("SCALE_PACKAGE_GENERATOR")
    if not re.fullmatch(r"[0-9a-f]{40}", str(manifest.get("source_commit", ""))) or manifest.get("package_id") != _identity(manifest):
        raise ValueError("SCALE_PACKAGE_IDENTITY")
    expected_path = "data/market-bars.synthetic.json.gz"
    files = manifest.get("files")
    if not isinstance(files, list) or len(files) != 1 or files[0].get("path") != expected_path or files[0].get("classification") != "synthetic":
        raise ValueError("SCALE_FILE_ALLOWLIST")
    path = root / expected_path
    if path.is_symlink() or not path.resolve().is_relative_to(root) or not path.is_file():
        raise ValueError("SCALE_FILE_PATH")
    item = files[0]
    if path.stat().st_size != item.get("bytes") or _file_sha256(path) != item.get("sha256"):
        raise ValueError("SCALE_FILE_HASH")
    expanded = _uncompressed_size(path)
    if expanded != item.get("uncompressed_bytes") or expanded > 512 * 1024**2:
        raise ValueError("SCALE_UNCOMPRESSED_LIMIT")
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() and p.name != "manifest.json"}
    if actual != {expected_path}:
        raise ValueError("SCALE_UNKNOWN_FILE")
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        payload = json.load(stream)
    rows = manifest.get("profile", {}).get("rows")
    if (type(rows) is not int or not 1 <= rows <= MAX_ROWS or len(payload.get("market_bar", ())) != rows
            or item.get("rows") != rows or payload.get("source") != SOURCE or payload.get("license") != LICENSE):
        raise ValueError("SCALE_PAYLOAD_CONTRACT")
    _require_seeded_payload(payload, rows, manifest["generator"]["seed"])
    return manifest, payload


