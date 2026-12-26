"""Authenticated direct-source reads use generated candidate DAY records only."""
from pathlib import Path
import importlib.util
import sys
import tempfile
import unittest

from pfrt.datasets.tdx import DAY
from pfrt.market.api import create_market_app
from pfrt.datasets.center import Center

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "fixtures/financial_golden"))
from center_fixture import fixture

spec = importlib.util.spec_from_file_location(
    "qs_market_test_helpers", Path(__file__).resolve().parents[1] / "market" / "test_api.py")
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)


class LocalTdxSourceAPI(unittest.IsolatedAsyncioTestCase):
    async def request(self, *args, **kwargs):
        return await api.MarketAPI.request(self, *args, **kwargs)

    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.source = self.root / "tdx"
        self.source.mkdir()
        self.day_file = self.source / "sh\\lday\\sh600000.day"
        rows = []
        for day, close in zip((20240102, 20240103, 20240104, 20240105, 20240108, 20240109, 20240110),
                              (1000, 1100, 1200, 1300, 1400, 1500, 1600)):
            rows.append(DAY.pack(day, close - 50, close + 50, close - 100,
                                 close, 1234.5, 700, 9))
        self.day_file.write_bytes(b"".join(rows))
        (self.source / "unrecognized.day").write_bytes(b"untrusted-name")
        version = Center(self.root / "data").publish_request(fixture(), "fixture")
        self.app = create_market_app(self.root / "data", version,
                                     self.root / "prefs.sqlite", api.TOKEN, api.CODE,
                                     local_day_source=self.source)

    async def test_authenticated_source_listing_and_non_pit_candidate_bars(self):
        status, _, _ = await self.request("/api/v1/local-tdx/assets?q=600000", auth="")
        self.assertEqual(status, 401)
        status, assets, _ = await self.request("/api/v1/local-tdx/assets?q=600000")
        self.assertEqual(status, 200)
        self.assertEqual(assets["scope"], "LOCAL_REAL")
        self.assertEqual(assets["items"], [{"symbol": "sh600000", "name": None,
                                             "asset_type": "UNKNOWN", "market_prefix": "sh"}])
        status, bars, _ = await self.request(
            "/api/v1/local-tdx/bars?symbol=sh600000&start=2024-01-08&end=2024-01-10")
        self.assertEqual(status, 200)
        self.assertEqual(bars["scope"], "LOCAL_REAL")
        self.assertEqual(bars["pit_status"], "NOT_VERIFIED")
        self.assertFalse(bars["standard_allowed"])
        self.assertFalse(bars["historical_availability_claimed"])
        self.assertEqual(len(bars["source_version"]), 64)
        self.assertEqual([row["trade_date"] for row in bars["rows"]],
                         ["2024-01-08", "2024-01-09", "2024-01-10"])
        self.assertEqual(bars["rows"][0]["close"], "14")
        self.assertEqual(bars["rows"][0]["volume"], "700")
        self.assertEqual(bars["rows"][0]["raw"]["tail_raw"], 9)
        self.assertIsNotNone(bars["rows"][0]["ma5"])
        self.assertNotIn("available_at", bars["rows"][0])
        self.assertEqual(bars["semantics"]["volume"],
                         "raw integer multiplier 1 candidate; unit UNKNOWN")

    async def test_query_validation_and_missing_source_symbol_fail_closed(self):
        self.assertEqual((await self.request(
            "/api/v1/local-tdx/bars?symbol=../sh600000"))[0], 422)
        self.assertEqual((await self.request(
            "/api/v1/local-tdx/bars?symbol=sh600000&start=2024-02-01&end=2024-01-01"))[0], 422)
        self.assertEqual((await self.request(
            "/api/v1/local-tdx/bars?symbol=sh000001"))[0], 404)

    async def test_bounded_non_pit_research_backtest_is_hash_locked(self):
        _, bars, _ = await self.request("/api/v1/local-tdx/bars?symbol=sh600000")
        body = {
            "symbol": "sh600000", "source_version": bars["source_version"],
            "start": "2024-01-04", "end": "2024-01-10", "formula": "MA(C,2)",
            "initial_cash": "1000", "quantity": 10, "commission_per_fill": "1",
            "slippage_bps": "0", "buy_fee_bps": "0", "sell_fee_bps": "0",
            "price_divisor": "100", "volume_multiplier": "1", "turnover_multiplier": "1",
        }
        status, report, _ = await self.request("/api/v1/local-tdx/research-backtest", body)
        self.assertEqual(status, 200)
        self.assertEqual(report["status"], "RESEARCH_CANDIDATE_ONLY")
        self.assertEqual(report["scope"], "LOCAL_REAL")
        self.assertFalse(report["strict_pit_allowed"])
        self.assertFalse(report["standard_allowed"])
        self.assertEqual(report["source_version"], body["source_version"])
        self.assertIsNone(report["result"]["as_of"])
        self.assertTrue(all("signal_available_at" not in item for item in report["result"]["orders"]))

        status, error, _ = await self.request("/api/v1/local-tdx/research-backtest",
                                              body | {"source_version": "f" * 64})
        self.assertEqual(status, 409)
        self.assertEqual(error["detail"], "LOCAL_TDX_SOURCE_VERSION_CHANGED")


if __name__ == "__main__":
    unittest.main()
