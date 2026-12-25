from dataclasses import replace
import unittest
from pfrt.datasets.trading_calendar import CalendarEntry, CalendarVersion, CalendarRegistry
from pfrt.datasets.standard_model import TradingCalendarDay, TradingSession
from pfrt.datasets.calendar_quality import evaluate_daily


def calendar(market='XSHG',status='SYNTHETIC'):
    cid='cal' if market=='XSHG' else 'cal-'+market
    entries=[]
    for on,state in [('2024-01-01','HOLIDAY'),('2024-01-02','OPEN'),('2024-01-03','OPEN'),
                     ('2024-01-04','OPEN'),('2024-01-05','OPEN')]:
        sessions=(TradingSession(on+'T09:30:00+08:00',on+'T15:00:00+08:00','Asia/Shanghai','day'),) if state=='OPEN' else ()
        entries.append(CalendarEntry(TradingCalendarDay(cid,market,on,state=='OPEN',sessions),state))
    return CalendarVersion(cid,market,'equity','v1','synthetic-fixture','a'*64,status,tuple(entries))


class CalendarQualityTests(unittest.TestCase):
    def evaluate(self,rows=(),cal=None,synthetic=True):
        return evaluate_daily(rows,dataset_version='version',source='fixture',market='XSHG',asset_type='equity',
            start='2024-01-01',end='2024-01-06',calendar=cal,instrument_id='SYN',
            instrument_status={'2024-01-02':'ACTIVE','2024-01-03':'SUSPENDED',
                               '2024-01-04':'ACTIVE','2024-01-05':'ACTIVE'},
            observed_through='2024-01-04',checked_at='2024-01-06T00:00:00Z',as_of='2024-01-06T00:00:00Z',synthetic=synthetic)

    def test_coverage_suspension_pending_and_unknown(self):
        row=dict(instrument_id='SYN',trade_date='2024-01-02',open='10',high='12',low='9',close='11',
                 volume='0',event_time='2024-01-02T15:00:00+08:00')
        report=self.evaluate([row,row],calendar())
        self.assertEqual((report['expected'],report['present'],report['coverage']),(2,1,.5))
        self.assertEqual((report['suspended_days'],report['not_updated_days'],report['undetermined_days']),(1,1,1))
        self.assertEqual(report['issue_counts'],{'ZERO_VOLUME':2,'DUPLICATE':1,'MISSING_TRADING_DAY':1})
        self.assertTrue(all(x['dataset_version']=='version' for x in report['issues']))

    def test_no_evidence_no_missing_and_market_isolation(self):
        for cal,synthetic in [(None,True),(calendar(),False),(calendar('XSHE'),True),
                              (calendar(status='UNKNOWN'),True)]:
            report=self.evaluate(cal=cal,synthetic=synthetic)
            self.assertIsNone(report['coverage'])
            self.assertEqual(report['calendar_status'],'UNDETERMINED')
            self.assertNotIn('MISSING_TRADING_DAY',report['issue_counts'])

    def test_calendar_contract_and_query(self):
        cal=calendar()
        with self.assertRaisesRegex(ValueError,'COVERAGE_GAP'):replace(cal,entries=cal.entries[::2])
        registry=CalendarRegistry([cal,calendar('XSHE')])
        self.assertEqual(len(registry.summaries()),2)
        rows=registry.query('cal','v1','2024-01-01','2024-01-06')
        self.assertEqual([r['state'] for r in rows],['HOLIDAY','OPEN','OPEN','OPEN','OPEN','UNKNOWN'])

    def test_missing_status_or_watermark_evidence_fails_closed(self):
        report=evaluate_daily([],dataset_version='v',source='s',market='XSHG',asset_type='equity',
            start='2024-01-02',end='2024-01-04',calendar=calendar(status='OFFICIAL_VERIFIED'),
            instrument_id='SYN',instrument_status={'2024-01-02':'ACTIVE','2024-01-03':'SUSPENDED'},
            observed_through='2024-01-04',checked_at='2024-01-05T00:00:00Z',as_of='2024-01-05T00:00:00Z')
        self.assertIsNone(report['coverage'])
        self.assertEqual(report['undetermined_days'],3)
        self.assertNotIn('MISSING_TRADING_DAY',report['issue_counts'])

    def test_invalid_rows_and_source_conflict(self):
        from pfrt.datasets.calendar_quality import evaluate_source_conflicts
        BAR=dict(instrument_id='SYN',period='1d',trade_date='2025-01-02',source='A',
                 open='10',high='12',low='9',close='11',volume='100',turnover='1050',
                 status='TRADING',currency='CNY',quality='VALID',revision=1,
                 event_time='2025-01-02T07:00:00Z',available_at='2025-01-02T07:01:00Z')
        row=dict(instrument_id='WRONG',trade_date='2024-01-02')
        report=self.evaluate([row],calendar())
        self.assertEqual(report['issue_counts']['INSTRUMENT_INVALID'],1)
        row=dict(instrument_id='SYN',trade_date='2024-01-02',open='12',high='10',low='9',
                 close='11',volume='-1',event_time='2024-01-03T15:00:00+08:00')
        counts=self.evaluate([row],calendar())['issue_counts']
        self.assertEqual((counts['OHLC'],counts['VOLUME_NEGATIVE'],counts['TIMESTAMP_DATE_MISMATCH']),(1,1,1))
        conflicts=evaluate_source_conflicts([BAR,dict(BAR,source='B',close='10')],
            as_of='2025-01-03T00:00:00Z',priority=['A','B'],dataset_version='v',
            checked_at='2025-01-03T00:00:00Z')
        self.assertEqual(conflicts[0]['sources'],['A','B'])

    def test_as_of_before_close_does_not_report_future_missing(self):
        report=evaluate_daily([],dataset_version='v',source='s',market='XSHG',asset_type='equity',
            start='2024-01-02',end='2024-01-04',calendar=calendar(),instrument_id='SYN',
            instrument_status={d:'ACTIVE' for d in ('2024-01-02','2024-01-03','2024-01-04')},
            observed_through='2024-01-04',checked_at='2024-01-05T00:00:00Z',
            as_of='2024-01-03T14:00:00+08:00',synthetic=True)
        self.assertEqual(report['issue_counts'],{'MISSING_TRADING_DAY':1})
        self.assertEqual((report['expected'],report['not_updated_days']),(1,2))
