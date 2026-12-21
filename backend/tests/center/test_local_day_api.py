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

    async def test_task_api_is_bounded_idempotent_and_authenticated(self):
        self.launch(local_day_root=self.root)
        status,result=await self.get(path='/tasks',token='wrong')
        self.assertEqual(status,401)
        status,result=await self.get(path='/tasks',token=TOKEN)
        self.assertEqual((status,result), (200,{'tasks':[]}))
        payload={'kind':'LOCAL_INCREMENTAL','payload':{'scope':'authorized-source-directory'},'idempotency_key':'test-refresh-0001'}
        status,first=await self.get(path='/tasks',method='POST',body=payload)
        status2,second=await self.get(path='/tasks',method='POST',body=payload)
        self.assertEqual(status,200);self.assertTrue(first['created'])
        self.assertEqual(status2,200);self.assertFalse(second['created'])
        task=first['task']
        cancelled=await self.get(path='/tasks/'+task['task_id']+'/cancel',method='POST',body={})
        self.assertEqual(cancelled,(200,{'cancelled':True}))
        self.assertEqual((await self.get(path='/tasks'))[1]['tasks'][0]['state'],'cancelled')
        events=await self.get(path='/tasks/'+first['task']['task_id']+'/events')
        self.assertEqual(events[0],200);self.assertEqual(events[1]['events'][-1]['code'],'USER_CANCELLED')
        retried=await self.get(path='/tasks/'+first['task']['task_id']+'/retry',method='POST',body={})
        self.assertEqual(retried,(200,{'retried':True}))
        self.assertEqual((await self.get(path='/tasks'))[1]['tasks'][0]['state'],'queued')

    async def test_worker_http_runs_real_tdx_handler(self):
        from pfrt.datasets.day_store import DAY,summary
        import asyncio
        source=self.root/'source';source.mkdir()
        (source/'sh600000.day').write_bytes(DAY.pack(20240102,100,120,90,101,101.,100,0))
        self.launch(local_day_root=self.root/'database',local_day_source=source,run_local_worker=True)
        await self.app.router.startup()
        monitor=await self.get(path='/worker')
        self.assertEqual(monitor[0],200);self.assertTrue(monitor[1]['enabled'])
        self.assertIn('process',monitor[1]['worker'])
        status,result=await self.get(path='/tasks',method='POST',body={
          'kind':'LOCAL_INCREMENTAL','payload':{'mode':'incremental'},'idempotency_key':'http-worker-01'})
        self.assertEqual(status,200)
        for _ in range(100):
            task=(await self.get(path='/tasks'))[1]['tasks'][0]
            if task['state']=='succeeded':break
            await asyncio.sleep(.02)
        self.assertEqual(task['state'],'succeeded',task)
        self.assertEqual(task['progress']['phase'],'complete')
        self.assertEqual(summary(self.root/'database')['records'],1)

    async def test_sample(self):
        self.launch(local_day_root=self.root)
        with patch("pfrt.datasets.day_store.sample", return_value=[]) as sample:
            for symbol, version in (("../secret", VERSION), ("sh600000", "z" * 64), ("sh600000", "a")):
                self.assertEqual((await self.get(f"symbol={symbol}&version={version}"))[0], 422)
            sample.assert_not_called()
            self.assertEqual(await self.get("symbol=sh600000&version=" + VERSION), (200, {"rows": []}))
            sample.assert_called_once_with(self.root, VERSION, "sh600000")
