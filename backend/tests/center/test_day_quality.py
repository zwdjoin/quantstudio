from pathlib import Path
import sys
import tempfile
import unittest

from pfrt.datasets.day_quality import report
from pfrt.datasets.day_store import DAY, ingest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'fixtures/financial_golden'))


class QualityReport(unittest.TestCase):
    def test_partition_counts_and_pit_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); src=root/'src';src.mkdir()
            (src/'sh600000.day').write_bytes(
                DAY.pack(20240102,100,110,90,105,1000.,100,0)+
                DAY.pack(20240103,100,110,90,105,0.,0,7)+
                DAY.pack(20240104,100,110,120,105,1000.,100,0))
            ingest(src,root/'db')
            result=report(root/'db')
            self.assertEqual(result['quality'],{'UNCHECKED_UNITS':1,'ZERO_ACTIVITY':1,'OHLC':1})
            self.assertFalse(result['pit_eligible'])
            self.assertEqual(len(result['partitions']),1)
