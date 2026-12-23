"""Authenticated local day API, synthetic data only (#20, #22)."""
import json
import asyncio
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

    async def get(self, query="", token=TOKEN, path=None, method="GET", body=None):
        events = []

        async def receive():
            return dict(type="http.request", body=json.dumps(body).encode() if body is not None else b"", more_body=False)

        async def send(event):
            events.append(event)

        await self.app(dict(type="http", method=method, path=BASE + (path or ("/sample" if "symbol=" in query else "/quality" if "version=" in query else "")),
                            query_string=query.encode(), headers=[
                                (b"host", b"127.0.0.1:8785"), (b"origin", NATIVE.encode()),
                                (b"authorization", ("Bearer " + token).encode()), (b"content-type",b"application/json")]), receive, send)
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

    async def test_quality_is_authenticated_and_redacted(self):
        self.launch(local_day_root=self.root)
        with patch("pfrt.datasets.day_quality.report", return_value={"pit_eligible": False}) as report:
            self.assertEqual(await self.get("version="+VERSION), (200,{"pit_eligible":False}))
            report.assert_called_once_with(self.root, VERSION)

    async def test_import_history_and_storage_are_authenticated_and_redacted(self):
        self.launch(local_day_root=self.root)
        with patch("pfrt.datasets.day_store.import_history", return_value={"runs": []}) as history, \
             patch("pfrt.datasets.day_store.storage_inventory", return_value={"status": "CLEAN"}) as inventory:
            self.assertEqual((await self.get(path='/imports', token='wrong'))[0], 401)
            self.assertEqual(await self.get(path='/imports'), (200, {"runs": []}))
            self.assertEqual(await self.get(path='/storage'), (200, {"status": "CLEAN"}))
            history.assert_called_once_with(self.root, 50)
            inventory.assert_called_once_with(self.root)

    async def test_task_api_is_bounded_idempotent_and_authenticated(self):
        self.launch(local_day_root=self.root)
        status,result=await self.get(path='/tasks',token='wrong')
        self.assertEqual(status,401)
        status,result=await self.get(path='/tasks',token=TOKEN)
        self.assertEqual((status,result), (200,{'tasks':[],'worker':{'enabled':False,'running':False,'worker_id':None}}))
        payload={'kind':'LOCAL_INCREMENTAL','payload':{'mode':'incremental'},'idempotency_key':'test-refresh-0001'}
        self.assertEqual((await self.get(path='/tasks',method='POST',body=payload))[0],409)

    async def test_enabled_worker_executes_real_day_handler_through_api(self):
        from pfrt.datasets.day_store import DAY,summary
        source=self.root/'source';source.mkdir();(source/'sh600000.day').write_bytes(DAY.pack(20240102,100,120,90,110,110.,100,0))
        destination=self.root/'raw-store'
        self.launch(local_day_root=destination,local_day_source=source,local_worker_enabled=True)
        await self.app.router.startup()
        payload={'kind':'LOCAL_INCREMENTAL','payload':{'mode':'incremental'},'idempotency_key':'api-real-handler-1'}
        status,created=await self.get(path='/tasks',method='POST',body=payload)
        self.assertEqual(status,200);self.assertTrue(created['created'])
        for _ in range(100):
            status,value=await self.get(path='/tasks/'+created['task']['task_id'])
            self.assertEqual(status,200,value)
            if value['task']['state'] in ('succeeded','failed'):break
            await asyncio.sleep(.05)
        self.assertEqual(value['task']['state'],'succeeded',value)
        self.assertEqual(value['task']['result']['version'],summary(destination)['version'])
        self.assertTrue(any(item['state']=='PUBLISHED' for item in value['dataset_events']))
        self.assertTrue(any(item['state']=='PUBLISHED' for item in __import__('pfrt.datasets.day_store',fromlist=['import_history']).import_history(destination)['runs'][0]['events']))

    async def test_sample(self):
        self.launch(local_day_root=self.root)
        with patch("pfrt.datasets.day_store.sample", return_value=[]) as sample:
            for symbol, version in (("../secret", VERSION), ("sh600000", "z" * 64), ("sh600000", "a")):
                self.assertEqual((await self.get(f"symbol={symbol}&version={version}"))[0], 422)
            sample.assert_not_called()
            self.assertEqual(await self.get("symbol=sh600000&version=" + VERSION), (200, {"rows": []}))
            sample.assert_called_once_with(self.root, VERSION, "sh600000")
