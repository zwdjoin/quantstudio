"""Level 2A application query contracts over deterministic synthetic data."""
import tempfile
import unittest
from pathlib import Path

from pfrt.cloud_validation_scale import build_payload
from pfrt.datasets.center import Center, Query


class CenterQueryContracts(unittest.TestCase):
    def test_multi_security_date_range_ordering_paging_and_version(self):
        payload = build_payload(2_000, seed=320032)
        with tempfile.TemporaryDirectory(prefix="qs-l2a-query-") as td:
            center = Center(Path(td) / "center")
            version = center.publish_request(payload, "query-contract-seed320032")
            chosen = payload["instruments"][:2]
            # Two bounded pages cover disjoint calendar ranges. Their joined
            # result must equal a single application query on the full range.
            first_day, middle_day, last_day = payload["calendar"][0], payload["calendar"][2], payload["calendar"][5]
            first = center.fetch(Query(version=version, dataset="market_bar", as_of="2025-01-01T00:00:00Z", instruments=chosen, start=first_day, end=middle_day, limit=1000))
            second = center.fetch(Query(version=version, dataset="market_bar", as_of="2025-01-01T00:00:00Z", instruments=chosen, start=payload["calendar"][3], end=last_day, limit=1000))
            all_rows = center.fetch(Query(version=version, dataset="market_bar", as_of="2025-01-01T00:00:00Z", instruments=chosen, start=first_day, end=last_day, limit=1000))
            self.assertEqual(sorted(first + second, key=lambda row: (row["instrument_id"], row["period"], row["trade_date"], row["source"])), all_rows)
            self.assertEqual(len(all_rows), 12)
            self.assertEqual(all_rows, sorted(all_rows, key=lambda row: (row["instrument_id"], row["period"], row["trade_date"], row["source"])))
            self.assertEqual({row["instrument_id"] for row in all_rows}, set(chosen))
            self.assertTrue(all(first_day <= row["trade_date"] <= last_day for row in all_rows))
            self.assertEqual(center.latest_version(), version)
            self.assertEqual(center.list_versions()[0]["version"], version)
            self.assertEqual(center.fetch(Query(version=version, dataset="market_bar", as_of="2025-01-01T00:00:00Z", instruments=chosen, start=first_day, end=last_day, limit=1000)), all_rows)


if __name__ == "__main__":
    unittest.main()
