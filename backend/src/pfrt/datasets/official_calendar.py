"""Exchange annual closure notices, transcribed as *plans*, not observed sessions.

Weekdays outside the notices are planned openings only. Emergency closures,
security suspensions and actual openings require separate evidence.
"""
from dataclasses import dataclass
from datetime import date, timedelta
from .model import day


@dataclass(frozen=True)
class ClosureNotice:
    exchange: str
    year: int
    url: str
    published_date: str
    intervals: tuple[tuple[str, str], ...]

    @property
    def version(self):
        return f'{self.exchange}-{self.year}-ANNUAL'

    def summary(self):
        return dict(exchange=self.exchange, year=self.year, version=self.version,
                    source=self.url, published_date=self.published_date,
                    status='CANDIDATE', scope='ANNUAL_PLAN',
                    start=f'{self.year}-01-01', end=f'{self.year}-12-31')

    def query(self, start, end):
        a, b = date.fromisoformat(day(start)), date.fromisoformat(day(end))
        if b < a or (b-a).days > 366:
            raise ValueError('CALENDAR_PLAN_RANGE')
        result = []
        for n in range((b-a).days+1):
            d = a + timedelta(days=n); on = d.isoformat(); md = on[5:]
            if d.year != self.year: state = 'UNKNOWN'
            elif any(x <= md <= y for x,y in self.intervals): state = 'PLANNED_HOLIDAY'
            elif d.weekday() >= 5: state = 'PLANNED_WEEKEND'
            else: state = 'PLANNED_OPEN'
            result.append(dict(date=on, state=state))
        return result


# Independent transcriptions of each exchange's annual notice. These describe
# announced closures only; they cannot establish actual trading or PIT visibility.
_Y25 = (('01-01','01-01'),('01-28','02-04'),('04-04','04-06'),
        ('05-01','05-05'),('05-31','06-02'),('10-01','10-08'))
_Y26 = (('01-01','01-03'),('02-15','02-23'),('04-04','04-06'),
        ('05-01','05-05'),('06-19','06-21'),('09-25','09-27'),('10-01','10-07'))
NOTICES = (
    ClosureNotice('XSHG',2025,'https://big5.sse.com.cn/site/cht/www.sse.com.cn/disclosure/announcement/general/c/c_20241223_10767108.shtml','2024-12-23',_Y25),
    ClosureNotice('XSHE',2025,'https://www.szse.cn/disclosure/notice/t20241223_611283.html','2024-12-23',_Y25),
    ClosureNotice('XBSE',2025,'https://www.bse.cn/important_news/200024437.html','2024-12-23',_Y25),
    ClosureNotice('XSHG',2026,'https://www.sse.com.cn/disclosure/announcement/general/c/c_20251222_10802507.shtml','2025-12-22',_Y26),
    ClosureNotice('XSHE',2026,'https://www.szse.cn/disclosure/notice/t20251222_618087.html','2025-12-22',_Y26),
    ClosureNotice('XBSE',2026,'https://www.bse.cn/important_news/200027428.html','2025-12-22',_Y26),
)


def get_notice(exchange, year):
    return next((n for n in NOTICES if (n.exchange,n.year)==(exchange,year)), None)


def compare_observations(notice, start, end, observed_dates, *, suspension_dates=()):
    """Diagnostic only: suspension dates must come from independent evidence.

    This function does not infer suspensions or promote plans to actual sessions.
    Callers must separately validate any suspension evidence.
    """
    observed = {day(d) for d in observed_dates}
    suspended = {day(d) for d in suspension_dates}
    result = []
    for row in notice.query(start, end):
        on, state = row['date'], row['state']
        if state == 'UNKNOWN': outcome = 'CALENDAR_UNKNOWN'
        elif state != 'PLANNED_OPEN':
            outcome = 'OBSERVED_ON_PLANNED_CLOSURE' if on in observed else 'PLANNED_CLOSED'
        elif on in suspended:
            outcome = 'SUSPENSION_CONFLICT' if on in observed else 'EVIDENCED_SUSPENSION'
        else:
            outcome = 'OBSERVED' if on in observed else 'UNEXPLAINED_MISSING'
        result.append(dict(date=on, plan=state, outcome=outcome))
    return result
