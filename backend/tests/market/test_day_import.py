import base64
import struct
import tempfile
import unittest
from pathlib import Path

if __package__:
    from . import test_api as api
else:
    import test_api as api
from pfrt.datasets.center import Center, Query


class DayImport(unittest.IsolatedAsyncioTestCase):
    request = api.MarketAPI.request
    asyncTearDown = api.MarketAPI.asyncTearDown

    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        data = api.fixture()
        data["market_bar"].pop(0)
        self.center = Center(self.root / "data")
        self.version = self.center.publish_request(data, "initial")
        self.app = api.create_market_app(self.root / "data", self.version,
                                         self.root / "prefs.sqlite", api.TOKEN, api.CODE)
        self.raw = struct.pack("<5IfII", 20240102, 1000, 1100, 900, 1025, 1025., 100, 0)
        self.body = dict(format="synthetic-day-v1", filename="shSYN00000.day",
                         content=base64.b64encode(self.raw).decode(),
                         available_at="2024-01-02T08:00:00Z")
        self.headers = {"X-As-Of": "2025-01-01T00:00:00Z"}

    async def test_invalid_never_publishes(self):
        for change in [dict(filename="sh600000.day"), dict(filename="../shSYN00000.day"),
                       dict(available_at=None), dict(available_at="2024-01-02T06:00:00Z"),
                       dict(content=base64.b64encode(self.raw[:-1]).decode()),
                       dict(content=base64.b64encode(self.raw * 2).decode()),
                       dict(content=base64.b64encode(self.raw[:8]+bytes(4)+self.raw[12:]).decode())]:
            status, _, _ = await self.request("/api/v1/imports", dict(self.body, **change),
                                               extra_headers=self.headers)
            self.assertEqual(status, 422)
        self.assertEqual(self.center.latest_version(), self.version)

    async def test_preview_publish_and_replay(self):
        async def post(path):
            status, result, _ = await self.request("/api/v1/"+path, self.body,
                                                   extra_headers=self.headers)
            self.assertEqual(status, 200, result)
            return result
        preview = await post("preview")
        self.assertEqual(self.center.latest_version(), self.version)
        row, = preview["rows"]
        self.assertEqual((row["close"], row["volume"], row["turnover"]), ("10.25", "100", "1025.0"))
        published = await post("imports")
        self.assertTrue((await post("imports"))["idempotent_replay"])
        def fetch(version, time):
            return self.center.fetch(Query(version=version, dataset="market_bar",
                as_of="2024-01-02T"+time+"Z", instruments=["INS_SYN_00000"]))
        self.assertFalse(fetch(self.version, "08:00:00"))
        self.assertFalse(fetch(published["version"], "07:59:59"))
        self.assertEqual(fetch(published["version"], "08:00:00")[0]["close"], "10.25")

    async def test_catalog(self):
        self.assertIn((await self.request("/api/v1/catalog", auth=None))[0], (401, 403))
        status, data, _ = await self.request("/api/v1/catalog")
        self.assertEqual(status, 200)
        self.assertEqual(data["versions"][0]["rows"], 14)
        self.assertGreater(data["free_bytes"], 0)
