"""Resolve already authorized, normalized Center daily bars without writing a snapshot."""
from collections import defaultdict

from .center_model import KEYS
from .model import number, utc


def _signature(row):
    # Compare monetary and share values numerically, preserving original strings in reports.
    values = tuple(number(row[k]) if row[k] is not None else None
                   for k in ("open", "high", "low", "close", "volume", "turnover"))
    return row["currency"], row["status"], utc(row["event_time"]), values


def reconcile_daily(rows, *, as_of, priority):
    """Resolve PIT revisions before comparing sources. No implicit conflict tolerance.

    Callers must first apply license, instrument, calendar, OHLC and unit validation.
    Source order breaks ties only when all eligible values agree.
    """
    cutoff = utc(as_of)
    if (not isinstance(priority, (list, tuple)) or not priority
            or not all(isinstance(s, str) and s for s in priority)
            or len(set(priority)) != len(priority)):
        raise ValueError("SOURCE_PRIORITY")
    rank = {source: i for i, source in enumerate(priority)}
    report = dict(as_of=cutoff, priority=list(priority), selected=[], conflicts=[], quarantined=[])
    fields = [field for field in KEYS["market_bar"] if field != "source"]
    timelines = defaultdict(list)
    for row in rows:
        if row["source"] not in rank:
            raise ValueError("UNRANKED_SOURCE")
        if row["period"] != "1d" or row["quality"] not in ("VALID", "QUARANTINED"):
            raise ValueError("BAR_FLAGS")
        available = utc(row.get("available_at"))
        if available < utc(row["event_time"]):
            raise ValueError("AVAILABILITY_BEFORE_EVENT")
        if available > cutoff:
            continue
        revision = row["revision"]
        if type(revision) is not int or revision < 1:
            raise ValueError("REVISION")
        key = tuple(row[k] for k in fields)
        timelines[key, rank[row["source"]]].append((revision, available, dict(row)))

    groups = defaultdict(list)
    for (key, _), history in sorted(timelines.items()):
        history.sort(key=lambda item: item[0])
        for previous, current in zip(history, history[1:]):
            if previous[0] == current[0] or previous[1] >= current[1]:
                raise ValueError("REVISION_ORDER")
        latest = history[-1][2]
        if latest["quality"] == "QUARANTINED":
            report["quarantined"].append(latest)
        else:
            groups[key].append(latest)

    for candidates in groups.values():
        if len({_signature(row) for row in candidates}) > 1:
            report["conflicts"].append(candidates)
        else:
            report["selected"].append(candidates[0])
    return report
