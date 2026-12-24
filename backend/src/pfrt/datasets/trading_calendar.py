"""Versioned trading calendars with explicit coverage and evidence."""
from dataclasses import dataclass
from datetime import date, timedelta
import re
from .model import day
from .standard_model import TradingCalendarDay, TradingSession

STATES={'OPEN','CLOSED','HOLIDAY','EMERGENCY_CLOSURE'}


@dataclass(frozen=True)
class CalendarEntry:
    day: TradingCalendarDay
    state: str

    def __post_init__(self):
        if self.state not in STATES or self.day.is_trading_day!=(self.state=='OPEN'):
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

    def summary(self):
        return dict(calendar_id=self.calendar_id,market=self.market,asset_type=self.asset_type,
                    version=self.version,source=self.source,evidence_status=self.evidence_status,
                    start=self.entries[0].day.trading_date,end=self.entries[-1].day.trading_date)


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
    if not isinstance(data,list):raise ValueError('CALENDAR_CONFIG')
    versions=[]
    for item in data:
        entries=[]
        for row in item['entries']:
            sessions=tuple(TradingSession(**s) for s in row.get('sessions',[]))
            d=TradingCalendarDay(item['calendar_id'],item['market'],row['date'],
                                 row['state']=='OPEN',sessions,row.get('exception_code'))
            entries.append(CalendarEntry(d,row['state']))
        versions.append(CalendarVersion(item['calendar_id'],item['market'],item['asset_type'],item['version'],
                                        item['source'],item['evidence_sha256'],item['evidence_status'],tuple(entries)))
    return CalendarRegistry(versions)
