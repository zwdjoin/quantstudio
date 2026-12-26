import unittest
from decimal import Decimal

from pfrt.backtest import simulate_candidate_snapshot, simulate_single_asset

VERSION = 'a' * 32
AS_OF = '2025-01-01T00:00:00Z'
INSTRUMENT = 'INS_SYN_00000'


def bar(day, value, status='TRADING'):
    return {
        'instrument_id': INSTRUMENT, 'period': '1d', 'trade_date': day,
        'open': str(value) if status == 'TRADING' else None,
        'close': str(value) if status == 'TRADING' else None,
        'status': status, 'available_at': day + 'T07:01:00Z',
    }


class DailyBacktestTests(unittest.TestCase):
    def run_bars(self, bars, formula='MA(C,2)', as_of=AS_OF):
        return simulate_single_asset(
            instrument_id=INSTRUMENT, bars=bars, formula=formula,
            initial_cash='1000', quantity=10, commission_per_fill='1',
            version=VERSION, as_of=as_of,
        )

    def test_independent_ledger_reference_and_next_open_execution(self):
        result = self.run_bars([
            bar('2024-01-02', 9), bar('2024-01-03', 10),
            bar('2024-01-04', 11), bar('2024-01-05', 10),
            bar('2024-01-08', 10),
        ])
        self.assertEqual([x['signal_date'] for x in result['fills']], ['2024-01-03', '2024-01-05'])
        self.assertEqual(result['fills'][0]['signal_available_at'], '2024-01-03T07:01:00.000000+00:00')
        self.assertEqual([x['fill_date'] for x in result['fills']], ['2024-01-04', '2024-01-08'])
        self.assertEqual(result['fills'][0]['price'], '11')
        self.assertEqual(result['fills'][0]['cash_after'], '889')
        self.assertEqual(result['fills'][0]['position_after'], 10)
        self.assertEqual(result['fills'][1]['price'], '10')
        self.assertEqual(result['fills'][1]['cash_after'], '988')
        self.assertEqual(result['fills'][1]['position_after'], 0)
        self.assertEqual(result['equity'], '988')
        self.assertEqual(result['model'], 'SYNTHETIC_DAILY_NEXT_OPEN_FIXED_QUANTITY_FIXED_FEE_V1')

    def test_last_close_signal_is_pending_and_never_fills_same_day(self):
        result = self.run_bars([bar('2024-01-02', 9), bar('2024-01-03', 10)])
        self.assertEqual(result['fills'], [])
        self.assertEqual(result['orders'][0]['status'], 'PENDING')
        self.assertEqual(result['orders'][0]['reason'], 'NO_NEXT_BAR')

    def test_pit_and_ordering_gates_fail_closed(self):
        late = bar('2024-01-02', 9)
        late['available_at'] = '2025-01-02T00:00:00Z'
        with self.assertRaisesRegex(ValueError, 'BACKTEST_BAR_NOT_PIT_VISIBLE'):
            self.run_bars([late])
        with self.assertRaisesRegex(ValueError, 'BACKTEST_BAR_ORDER'):
            self.run_bars([bar('2024-01-03', 10), bar('2024-01-02', 9)])
        with self.assertRaisesRegex(ValueError, 'FUTURE_FUNCTION_DETECTED'):
            self.run_bars([bar('2024-01-02', 9)], formula='BACKSET(C,1)')

    def test_money_exponents_and_scale_are_bounded_before_ledger_formatting(self):
        for value in ('1e999999999', '1e-999999999', '1.000000000'):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'BACKTEST_INITIAL_CASH'):
                simulate_single_asset(
                    instrument_id=INSTRUMENT, bars=[bar('2024-01-02', 9)], formula='C',
                    initial_cash=value, quantity=10, commission_per_fill='1',
                    version=VERSION, as_of=AS_OF,
                )

    def test_timezone_offsets_and_fractional_pit_are_compared_as_instants(self):
        equivalent = bar('2024-01-02', 9)
        equivalent['available_at'] = '2024-12-31T19:00:00.000000-05:00'
        self.run_bars([equivalent], as_of='2024-12-31T19:00:00-05:00')

        later_by_fraction = dict(equivalent)
        later_by_fraction['available_at'] = '2025-01-01T00:00:00.000001Z'
        with self.assertRaisesRegex(ValueError, 'BACKTEST_BAR_NOT_PIT_VISIBLE'):
            self.run_bars([later_by_fraction], as_of='2025-01-01T00:00:00Z')

    def test_suspended_mark_is_unknown_and_not_zero_while_holding(self):
        result = self.run_bars([
            bar('2024-01-02', 9), bar('2024-01-03', 10),
            bar('2024-01-04', 11), bar('2024-01-05', 10, 'SUSPENDED'),
            bar('2024-01-08', 10),
        ])
        self.assertEqual(len(result['fills']), 1)
        self.assertIsNone(result['equity_curve'][-2]['equity'])
        self.assertEqual(result['status'], 'COMPLETED_WITH_UNKNOWN_MARKS')

    def test_order_is_cancelled_when_next_bar_is_suspended(self):
        result = self.run_bars([
            bar('2024-01-02', 9), bar('2024-01-03', 10),
            bar('2024-01-04', 11, 'SUSPENDED'),
        ])
        self.assertEqual(result['fills'], [])
        self.assertEqual(result['orders'][0]['status'], 'CANCELLED')
        self.assertEqual(result['orders'][0]['reason'], 'NEXT_BAR_NOT_TRADING')
        self.assertEqual(result['equity'], '1000')
        self.assertEqual(result['status'], 'COMPLETED')

    def test_non_pit_candidate_snapshot_never_invents_availability_and_obeys_start(self):
        version = 'b' * 64
        context = {
            'source': 'TDX_LOCAL', 'source_version': version, 'symbol': 'sh600000',
            'identity_status': 'SOURCE_CODE_ONLY',
            'price_basis': 'ORIGINAL_FILE_CANDIDATE; adjustment status UNKNOWN',
            'price_divisor': '100', 'volume_multiplier': '1', 'turnover_multiplier': '1',
            'pit_status': 'NOT_VERIFIED', 'calendar_status': 'NOT_VERIFIED',
            'corporate_actions_status': 'NOT_VERIFIED', 'provider_terms': 'UNKNOWN',
        }
        rows = []
        for day, value in zip(('2024-01-02', '2024-01-03', '2024-01-04',
                               '2024-01-05', '2024-01-08'), (9, 10, 11, 10, 10)):
            rows.append({'instrument_id': 'TDX_LOCAL:sh600000', 'period': '1d',
                         'trade_date': day, 'open': str(value), 'close': str(value),
                         'status': 'OBSERVED'})

        report = simulate_candidate_snapshot(
            instrument_id='TDX_LOCAL:sh600000', bars=rows, formula='MA(C,2)',
            initial_cash='1000', quantity=10, commission_per_fill='1',
            version=version, signal_start='2024-01-04', slippage_bps='0',
            buy_fee_bps='0', sell_fee_bps='0', source_context=context)

        result = report['result']
        self.assertEqual(report['status'], 'RESEARCH_CANDIDATE_ONLY')
        self.assertFalse(report['strict_pit_allowed'])
        self.assertFalse(report['standard_allowed'])
        self.assertEqual(result['as_of'], None)
        self.assertEqual([order['signal_date'] for order in result['fills']],
                         ['2024-01-04', '2024-01-05'])
        self.assertEqual([order['fill_date'] for order in result['fills']],
                         ['2024-01-05', '2024-01-08'])
        self.assertTrue(all('signal_available_at' not in order and 'bar_available_at' not in order
                            for order in result['fills']))
        self.assertIn('historical revisions and survivor bias are unknown', result['limitations'])

    def test_non_pit_candidate_snapshot_rejects_timestamps_and_overclaims(self):
        version = 'c' * 64
        context = {'source': 'TDX_LOCAL', 'source_version': version, 'symbol': 'sh600000',
                   'identity_status': 'SOURCE_CODE_ONLY',
                   'price_basis': 'ORIGINAL_FILE_CANDIDATE', 'price_divisor': '100',
                   'volume_multiplier': '1', 'turnover_multiplier': '1',
                   'pit_status': 'NOT_VERIFIED', 'calendar_status': 'NOT_VERIFIED',
                   'corporate_actions_status': 'NOT_VERIFIED', 'provider_terms': 'UNKNOWN'}
        row = {'instrument_id': 'TDX_LOCAL:sh600000', 'period': '1d',
               'trade_date': '2024-01-02', 'open': '10', 'close': '10', 'status': 'OBSERVED'}
        args = dict(instrument_id='TDX_LOCAL:sh600000', bars=[row], formula='C',
                    initial_cash='1000', quantity=1, commission_per_fill='0',
                    version=version, signal_start='2024-01-02', slippage_bps='0',
                    buy_fee_bps='0', sell_fee_bps='0', source_context=context)
        with self.assertRaisesRegex(ValueError, 'BACKTEST_SOURCE_CONTEXT'):
            simulate_candidate_snapshot(**(args | {'source_context': context | {'pit_status': 'VERIFIED'}}))
        with self.assertRaisesRegex(ValueError, 'BACKTEST_CANDIDATE_BAR_SCOPE'):
            simulate_candidate_snapshot(**(args | {'bars': [row | {'available_at': AS_OF}]}))


if __name__ == '__main__':
    unittest.main()
