"""Synthetic equity .day contract. Never infer historical availability from file dates."""
import base64
import math
import re
import struct
from datetime import datetime
from decimal import Decimal

from .model import utc

DAY = struct.Struct("<5IfII")
MARKETS = {"sh": "XSHG", "sz": "XSHE", "bj": "XBSE"}


def decode_day(envelope, manifest, master, as_of):
    if set(envelope) != {"format", "filename", "content", "available_at"}:
        raise ValueError("DAY_FIELDS")
    if (manifest["source"], manifest["license"]) != ("synthetic-m11", "project-test-only"):
        raise ValueError("DAY_LICENSE")
    match = re.fullmatch(r"(sh|sz|bj)(SYN[0-9]{5})\.day", envelope["filename"])
    if not match:
        raise ValueError("DAY_ALIAS")
    market, code = match.groups()
    raw = base64.b64decode(envelope["content"], validate=True)
    available = utc(envelope["available_at"])
    if not raw or len(raw) % DAY.size or available > utc(as_of):
        raise ValueError("DAY_SIZE_OR_TIME")
    equities = {x["instrument_id"] for x in manifest["master"] if x["asset_type"] == "equity"}
    data = {k: manifest[k] for k in (
        "calendar", "instruments", "source", "license", "master", "issuers", "sessions"
    )}
    data.update(facts=[], actions=[], factors=[], market_bar=[])
    previous = 0
    for date, o, h, low, c, amount, shares, reserved in DAY.iter_unpack(raw):
        if date <= previous or reserved or not math.isfinite(amount) or not shares or amount <= 0:
            raise ValueError("DAY_RECORD")
        previous = date
        on = datetime.strptime(str(date), "%Y%m%d").date().isoformat()
        if int(on.replace("-", "")) != date:
            raise ValueError("DAY_DATE")
        instrument = master.resolve(MARKETS[market], code, on)
        event = master.close_utc(on).isoformat()
        if instrument not in equities or available < utc(event):
            raise ValueError("DAY_INSTRUMENT_OR_TIME")
        prices = [format(Decimal(p).scaleb(-2), "f") for p in (o, h, low, c)]
        data["market_bar"].append(dict(
            instrument_id=instrument, period="1d", trade_date=on, open=prices[0],
            high=prices[1], low=prices[2], close=prices[3], volume=str(shares),
            turnover=format(Decimal(str(amount)), "f"), status="TRADING",
            source=data["source"], currency="CNY", quality="VALID",
            event_time=event, available_at=available, revision=1,
        ))
    return data
