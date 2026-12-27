"""Read-only adapter for the project's transcribed annual exchange closure plans.

These rows describe plans, not actual sessions or original exchange documents.
The market identifier occupies the registry's scope key for preview only.
This adapter deliberately has no raw-ingestion completeness contract.
"""
from datetime import date, timedelta

from .official_calendar import NOTICES


class OfficialCalendarPlanProvider:
    stable_cursor = False
    dataset = 'calendar_plan'
    frequency = '1d'

    def __init__(self, authorization):
        self.authorization = authorization

    def check(self):
        if not NOTICES:
            raise ValueError('CALENDAR_PLAN_EMPTY')

    def fetch_page_cancelled(self, request, cancelled):
        if (request.dataset, request.frequency) != (self.dataset, self.frequency):
            raise ValueError('SOURCE_SCOPE')
        if not request.instruments or set(request.instruments) - {'XSHG', 'XSHE', 'XBSE'}:
            raise ValueError('CALENDAR_MARKETS_REQUIRED')
        start, end = date.fromisoformat(request.start), date.fromisoformat(request.end)
        if (end - start).days > 366:
            raise ValueError('CALENDAR_PLAN_RANGE')
        markets = sorted(set(request.instruments))
        offset = int(request.cursor or '0')
        total = ((end - start).days + 1) * len(markets)
        if offset < 0 or offset >= total:
            raise ValueError('CALENDAR_CURSOR')
        rows = []
        for index in range(offset, min(total, offset + request.batch_size)):
            if cancelled():
                raise RuntimeError('PROVIDER_CANCELLED')
            market = markets[index % len(markets)]
            on = start + timedelta(days=index // len(markets))
            notice = next((n for n in NOTICES if (n.exchange, n.year) == (market, on.year)), None)
            state = notice.query(on.isoformat(), on.isoformat())[0]['state'] if notice else 'UNKNOWN'
            rows.append(dict(instrument_id=market, trade_date=on.isoformat(), market=market,
                             state=state, scope='ANNUAL_PLAN', verification_status='CANDIDATE',
                             source_url=notice.url if notice else None,
                             source_version=notice.version if notice else None,
                             published_date=notice.published_date if notice else None,
                             published_at=None, available_at=None))
        next_offset = offset + len(rows)
        return rows, str(next_offset) if next_offset < total else None

    def fetch_page(self, request):
        return self.fetch_page_cancelled(request, lambda: False)
