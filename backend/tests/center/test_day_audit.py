import tempfile
import unittest
from pathlib import Path

from pfrt.datasets.day_audit import audit
from pfrt.datasets.tdx import DAY


class DayAudit(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.raw = DAY.pack(20240229, 100, 120, 90, 105, 105., 100, 123)

    def test_layout_and_quality(self):
        folder = self.root / 'sh' / 'lday'
        folder.mkdir(parents=True)
        (folder/'sh000001.day').write_bytes(self.raw)
        source = self.root / r'bj\lday\bj920001.day'
        broken = DAY.pack(20240230, 0, 0, 1, 2, float('nan'), 0, 0)
        source.write_bytes(self.raw + broken)
        (self.root/'sz000001.day').write_bytes(self.raw[:-1])
        self.assertEqual(audit(self.root), dict(sh_files=1, bj_files=1, sz_files=1,
            records=3, nonzero_tail=2, malformed_files=1, amount_errors=1,
            zero_activity=1, date_errors=1, ohlc_errors=1))
        self.assertEqual(source.read_bytes(), self.raw + broken)

    def test_duplicate_aliases_and_escape(self):
        source = self.root/'sh000001.day'
        source.write_bytes(self.raw)
        (self.root/r'sh\lday\sh000001.day').write_bytes(self.raw)
        (self.root/r'sz\lday\bj920001.day').write_bytes(self.raw)
        (self.root/'sz000002.day').symlink_to(source)
        self.assertEqual(audit(self.root), dict(duplicate_files=2, rejected_files=2))
