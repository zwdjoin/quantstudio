"""Authenticated local day API, synthetic data only (#20, #22)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pfrt.datasets.center import Center
from pfrt.market.api import NATIVE, create_market_app

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "fixtures/financial_golden"))
from center_fixture import fixture

BASE = "/api/v1/local-day"
VERSION = "a" * 64
TOKEN = "n" * 32


class LocalDayAPI(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.version = Center(self.root / "data").publish_request(fixture(), "fixture")

    def launch(self, **kwargs):
        self.app = create_market_app(self.root / "data", self.version, self.root / "prefs.sqlite",
                                     TOKEN, "w" * 32, **kwargs)
        self.addAsyncCleanup(self.app.router.shutdown)

    async def get(self, query="", token=TOKEN):
        events = []

        async def receive():
            return dict(type="http.request", body=b"", more_body=False)

        async def send(event):
            events.append(event)

        await self.app(dict(type="http", method="GET", path=BASE + ("/sample" if query else ""),
                            query_string=query.encode(), headers=[
                                (b"host", b"127.0.0.1:8785"), (b"origin", NATIVE.encode()),
                                (b"authorization", ("Bearer " + token).encode())]), receive, send)
        return events[0]["status"], json.loads(events[1]["body"])

    async def test_default_disabled(self):
        self.launch()
        self.assertEqual((await self.get())[0], 403)

    async def test_authorization_and_errors(self):
        self.launch(local_day_root=self.root)
        with patch("pfrt.datasets.day_store.summary", return_value={"version": VERSION}) as summary:
            self.assertEqual((await self.get(token="wrong"))[0], 401)
            summary.assert_not_called()
            self.assertEqual(await self.get(), (200, {"version": VERSION}))
            summary.assert_called_once_with(self.root)
            summary.side_effect = ValueError("/private/example")
            self.assertEqual(await self.get(), (503, {"detail": "LOCAL_DAY_UNAVAILABLE"}))

    async def test_sample(self):
        self.launch(local_day_root=self.root)
        with patch("pfrt.datasets.day_store.sample", return_value=[]) as sample:
            for symbol, version in (("../secret", VERSION), ("sh600000", "z" * 64), ("sh600000", "a")):
                self.assertEqual((await self.get(f"symbol={symbol}&version={version}"))[0], 422)
            sample.assert_not_called()
            self.assertEqual(await self.get("symbol=sh600000&version=" + VERSION), (200, {"rows": []}))
            sample.assert_called_once_with(self.root, VERSION, "sh600000")
