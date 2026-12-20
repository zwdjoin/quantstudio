import base64
import json
from pathlib import Path
import sys
import unittest

from pfrt.datasets.csv_daily import FIELDS
from pfrt.datasets.preview import parse_selected
from pfrt.master import Master

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'fixtures/financial_golden'))
from center_fixture import fixture


class CsvDaily(unittest.TestCase):
    def parse(self, row, encoding='gb18030'):
        data = fixture()
        mapping = dict(zip(FIELDS, ('证券', *FIELDS[1:])))
        text = ','.join(mapping.values()) + '\n' + row
        body = dict(format='synthetic-csv-v1', encoding=encoding, mapping=mapping,
                    content=base64.b64encode(text.encode(encoding)).decode())
        return parse_selected(json.dumps(body).encode(), (None, data, Master(data)),
                              '2024-01-02T09:00:00Z')['market_bar']

    def test_mapping(self):
        for encoding in ('gb18030', 'utf-8-sig'):
            row, = self.parse('INS_SYN_00000,2024-01-02,10,11,9,10,100,1000,2024-01-02T08:00:00Z,1', encoding)
            self.assertEqual((row['close'], row['volume'], row['revision']), ('10', '100', 1))

    def test_reject_entire_import(self):
        good = 'INS_SYN_00000,2024-01-02,10,11,9,10,100,1000,2024-01-02T08:00:00Z,1'
        for bad in ('', 'invalid', good.replace(',11,', ',8,'), good.replace('08:', '10:'),
                    good.replace('1000', ''), good + ',extra', good):
            with self.assertRaises(ValueError):
                self.parse(good + '\n' + bad + '\n')
