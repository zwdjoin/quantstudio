"""Versioned trading calendars with explicit coverage and evidence."""
from dataclasses import dataclass
from datetime import date, timedelta
import re
from .model import day
from .standard_model import TradingCalendarDay, TradingSession

STATES={'OPEN','CLOSED','HOLIDAY','EMERGENCY_CLOSURE','TRADING_DAY','NON_TRADING_DAY',
        'WEEKEND','SPECIAL_CLOSURE','HALF_DAY','UNKNOWN'}


@dataclass(frozen=True)
class CalendarEntry:
    day: TradingCalendarDay
    state: str

    def __post_init__(self):
        if self.state not in STATES or self.day.is_trading_day!=(self.state in ('OPEN','TRADING_DAY','HALF_DAY')):
            raise ValueError('CALENDAR_STATE')


@dataclass(frozen=True)
class CalendarVersion:
    calendar_id: str
    market: str
    asset_type: str
    version: str
    source: str
    evidence_sha256: str
    evidence_status: str
    entries: tuple
    published_at: str | None = None
    imported_at: str | None = None

    def __post_init__(self):
        if not all(isinstance(v,str) and v for v in (self.calendar_id,self.market,self.asset_type,self.version,self.source)):
            raise ValueError('CALENDAR_IDENTITY')
        if self.evidence_status not in ('OFFICIAL_VERIFIED','SYNTHETIC','UNKNOWN'):
            raise ValueError('CALENDAR_EVIDENCE')
        if self.evidence_status=='OFFICIAL_VERIFIED' and not re.fullmatch('[a-f0-9]{64}',self.evidence_sha256 or ''):
            raise ValueError('CALENDAR_EVIDENCE')
        entries=tuple(self.entries)
        if not entries:raise ValueError('CALENDAR_EMPTY')
        previous=None
        for entry in entries:
            d=entry.day
            if (d.calendar_id,d.market_id)!=(self.calendar_id,self.market):raise ValueError('CALENDAR_SCOPE')
            current=date.fromisoformat(d.trading_date)
            if previous is not None and current!=previous+timedelta(days=1):raise ValueError('CALENDAR_COVERAGE_GAP')
            previous=current
        object.__setattr__(self,'entries',entries)

    def lookup(self,on):
        day(on)
        first=date.fromisoformat(self.entries[0].day.trading_date)
        index=(date.fromisoformat(on)-first).days
        return self.entries[index] if 0<=index<len(self.entries) else None

    @property
    def content_hash(self):
        from dataclasses import asdict
        from .trust_registry import digest
        return digest([asdict(entry) for entry in self.entries])

    def summary(self):
        return dict(calendar_id=self.calendar_id,market=self.market,asset_type=self.asset_type,
                    version=self.version,source=self.source,evidence_status=self.evidence_status,
                    start=self.entries[0].day.trading_date,end=self.entries[-1].day.trading_date,
                    published_at=self.published_at,imported_at=self.imported_at,content_hash=self.content_hash)


class CalendarRegistry:
    def __init__(self,versions=()):
        self._versions={}
        for version in versions:
            key=(version.calendar_id,version.version)
            if key in self._versions:raise ValueError('CALENDAR_DUPLICATE')
            self._versions[key]=version

    def get(self,calendar_id,version):
        return self._versions.get((calendar_id,version))

    def summaries(self):
        return [v.summary() for _,v in sorted(self._versions.items())]

    def query(self,calendar_id,version,start,end):
        day(start);day(end)
        a,b=date.fromisoformat(start),date.fromisoformat(end)
        if b<a or (b-a).days>3660:raise ValueError('CALENDAR_RANGE')
        cal=self.get(calendar_id,version)
        if cal is None:return None
        result=[]
        for n in range((b-a).days+1):
            on=(a+timedelta(days=n)).isoformat()
            entry=cal.lookup(on)
            result.append(dict(date=on,state=entry.state if entry else 'UNKNOWN',
                               sessions=[dict(start=s.start,end=s.end,timezone=s.timezone,session_id=s.session_id)
                                         for s in entry.day.sessions] if entry else []))
        return result


def load_calendars(path):
    """Load operator-reviewed calendar evidence from a trusted local configuration."""
    import json
    from pathlib import Path
    data=json.loads(Path(path).read_text(encoding='utf-8'))
    return calendars_from_data(data)


def calendars_from_data(data):
    if not isinstance(data,list):raise ValueError('CALENDAR_CONFIG')
    versions=[]
    for item in data:
        entries=[]
        for row in item['entries']:
            sessions=tuple(TradingSession(**s) for s in row.get('sessions',[]))
            d=TradingCalendarDay(item['calendar_id'],item['market'],row['date'],
                                 row['state'] in ('OPEN','TRADING_DAY','HALF_DAY'),sessions,row.get('exception_code'))
            entries.append(CalendarEntry(d,row['state']))
        versions.append(CalendarVersion(item['calendar_id'],item['market'],item['asset_type'],item['version'],
                                        item['source'],item['evidence_sha256'],item['evidence_status'],tuple(entries),item.get('published_at'),item.get('imported_at')))
    return CalendarRegistry(versions)


def compare_versions(previous, current):
    """Return historical changes without treating missing coverage as a closure."""
    if (previous.calendar_id, previous.market, previous.asset_type) != (
            current.calendar_id, current.market, current.asset_type):
        raise ValueError("CALENDAR_SCOPE")
    old = {e.day.trading_date: e for e in previous.entries}
    new = {e.day.trading_date: e for e in current.entries}
    return [{"date": d, "previous": old[d].state if d in old else "UNKNOWN",
             "current": new[d].state if d in new else "UNKNOWN",
             "sessions_changed": bool(d in old and d in new and old[d].day.sessions != new[d].day.sessions)}
            for d in sorted(old.keys() | new.keys()) if old.get(d) != new.get(d)]
