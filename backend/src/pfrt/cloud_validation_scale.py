"""Fixed-seed synthetic Center scale payloads for isolated Level 2A checks."""
from datetime import date, timedelta
import random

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
        instrument_index, day_index = divmod(ordinal, day_count)
        ident = instruments[instrument_index]
        trade_date = calendar[day_index]
        # Integer-cent arithmetic avoids platform float formatting differences.
        close_cents = 1_000 + rng.randrange(90_000) + day_index % 17
        open_cents = close_cents - 2
        high_cents = close_cents + 5
        low_cents = close_cents - 7
        close = f"{close_cents // 100}.{close_cents % 100:02d}"
        payload["market_bar"].append({
            "instrument_id": ident,
            "period": "1d",
            "trade_date": trade_date,
            "open": f"{open_cents // 100}.{open_cents % 100:02d}",
            "high": f"{high_cents // 100}.{high_cents % 100:02d}",
            "low": f"{low_cents // 100}.{low_cents % 100:02d}",
            "close": close,
            "volume": "100",
            "turnover": str(close_cents),
            "status": "TRADING",
            "source": source,
            "currency": "CNY",
            "quality": "VALID",
            "event_time": f"{trade_date}T07:00:00Z",
            "available_at": f"{trade_date}T07:01:00Z",
            "revision": 1,
        })
    return payload


