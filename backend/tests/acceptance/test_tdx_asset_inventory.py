import hashlib
import os
from pathlib import Path
import tempfile
import unittest

from pfrt.datasets.tdx import DAY
from scripts.tdx_asset_inventory import inventory, save_private_report


def write_day(path: Path, rows):
    path.write_bytes(b"".join(DAY.pack(*row) for row in rows))


class TdxAssetInventoryTests(unittest.TestCase):
    def test_inventory_hashes_and_counts_candidate_rows_without_modifying_source(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "raw"
            root.mkdir()
            source = root / "sh\\lday\\sh600000.day"
            write_day(source, [
                (20240102, 1000, 1100, 900, 1050, 12.5, 500, 0),
                (20240103, 1050, 1120, 1010, 1090, 13.5, 600, 0),
            ])
            before = source.stat()
            expected_hash = hashlib.sha256(source.read_bytes()).hexdigest()

            report = inventory(root)

            after = source.stat()
            self.assertEqual(report["directory_inventory"]["recognized_day_file_count"], 1)
            self.assertEqual(report["directory_inventory"]["aggregate_candidate_record_count"], 2)
            self.assertEqual(report["directory_inventory"]["market_prefix_file_counts"], {"sh": 1})
            item = report["files"][0]
            self.assertEqual(item["sha256"], expected_hash)
            self.assertEqual(item["first_trade_date_candidate"], "20240102")
            self.assertEqual(item["last_trade_date_candidate"], "20240103")
            self.assertEqual(item["field_semantics"], "UNKNOWN")
            self.assertEqual((before.st_size, before.st_mtime_ns), (after.st_size, after.st_mtime_ns))

    def test_unaligned_file_and_unrecognized_extensions_are_reported(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "raw"
            root.mkdir()
            (root / "sh\\lday\\sh600000.day").write_bytes(b"broken")
            (root / "sh\\fzline\\sh600000.lc1").write_bytes(b"opaque")

            report = inventory(root)

            self.assertEqual(report["directory_inventory"]["extension_counts"], {".day": 1, ".lc1": 1})
            self.assertEqual(report["directory_inventory"]["recognized_day_file_count"], 1)
            self.assertEqual(report["files"][0]["parse_status"], "FAIL_LAYOUT")
            self.assertEqual(report["files"][0]["record_count_candidate"], None)

    def test_private_report_is_new_0600_and_rejects_source_descendant(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            root = base / "raw"
            private = base / "private"
            root.mkdir()
            private.mkdir(mode=0o700)
            os.chmod(private, 0o700)
            source = root / "sh\\lday\\sh600000.day"
            write_day(source, [(20240102, 1000, 1100, 900, 1050, 12.5, 500, 0)])
            report = inventory(root)
            output = private / "inventory.json"

            save_private_report(report, output, root)

            self.assertEqual(output.stat().st_mode & 0o777, 0o600)
            with self.assertRaisesRegex(ValueError, "REPORT_MUST_BE_OUTSIDE_SOURCE"):
                save_private_report(report, root / "report.json", root)
            with self.assertRaises(FileExistsError):
                save_private_report(report, output, root)

    def test_source_root_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            root = base / "raw"
            root.mkdir()
            alias = base / "alias"
            alias.symlink_to(root, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "SOURCE_ROOT_SYMLINK"):
                inventory(alias)


if __name__ == "__main__":
    unittest.main()
