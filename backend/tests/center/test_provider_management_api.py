"""Authenticated ASGI integration using only synthetic local sources."""
import json
from pathlib import Path
import tempfile
import unittest

from pfrt.datasets.center import Center
from pfrt.datasets.local_tabular import CsvProvider
from pfrt.datasets.local_source_policy import registry_for
from pfrt.datasets.provider import Authorization
from pfrt.datasets.provider_access import UsageEvidence, UsagePolicy
from pfrt.datasets.registry import ProviderRegistry
from pfrt.market.api import create_market_app
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'fixtures/financial_golden'))
from center_fixture import fixture
TOKEN = 'test-native-session-' + 'n'*32
CODE = 'test-web-enrollment-' + 'w'*32


class ProviderManagementAPI(unittest.IsolatedAsyncioTestCase):
    async def request(self, path, body=None, method=None, auth=TOKEN):
        from urllib.parse import urlsplit
        url = urlsplit(path)
        headers = [(b'host', b'127.0.0.1:8785'), (b'origin', b'tauri://localhost'),
                   (b'content-type', b'application/json')]
        if auth:
            headers.append((b'authorization', ('Bearer '+auth).encode()))
        raw = json.dumps(body).encode() if body is not None else b''
        events = [dict(type='http.request', body=raw, more_body=False)]
        sent = []
        async def receive():
            return events.pop(0) if events else dict(type='http.disconnect')
        async def send(event):
            sent.append(event)
        await self.app(dict(type='http', asgi={'version':'3.0'}, http_version='1.1',
            scheme='http', method=method or ('POST' if body is not None else 'GET'),
            path=url.path, raw_path=url.path.encode(), query_string=url.query.encode(),
            headers=headers, client=('127.0.0.1',1234), server=('127.0.0.1',8785)), receive, send)
        start = next(e for e in sent if e['type']=='http.response.start')
        raw = b''.join(e.get('body',b'') for e in sent if e['type']=='http.response.body')
        return start['status'], json.loads(raw) if raw else None, dict(start['headers'])

    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        self.version = Center(self.root/'data').publish_request(fixture(), 'fixture')
        path = self.root/'synthetic.csv'
        path.write_text('instrument_id,trade_date,close\nSYN,2024-01-02,10\n')
        auth = Authorization('csv','project-test-only',('daily',),verified=True,synthetic=True,raw_retention_allowed=True)
        reg = ProviderRegistry(synthetic=True)
        reg.register(CsvProvider(path,auth,'daily','1d'),capabilities={('daily','1d')},purposes={'read'})
        policy = UsagePolicy([UsageEvidence('csv','daily','read_local','a'*64,'test','APPROVED')])
        catalog = reg, policy, {'csv':('CSV',{('daily','1d')})}
        tdx = self.root/'tdx'
        tdx.mkdir()
        tdx_auth = Authorization('tdx-local','project-test-only',('tdx-raw-day',),
                                 verified=True,synthetic=True,raw_retention_allowed=True)
        self.app = create_market_app(self.root/'data', self.version, self.root/'prefs.sqlite',
            TOKEN, CODE, provider_catalog=catalog, local_day_source=tdx,
            local_day_root=self.root/'raw', local_source_registry=registry_for(tdx_auth),
            local_worker_enabled=True)

    async def asyncTearDown(self):
        await self.app.router.shutdown()
        self.tmp.cleanup()

    async def test_authenticated_lifecycle_and_legacy_switch(self):
        base = '/api/v1/data-center/provider-management'
        self.assertEqual((await self.request(base, auth=''))[0], 401)
        status, data, _ = await self.request(base)
        self.assertEqual(status, 200)
        self.assertEqual({x['id'] for x in data['items']}, {'csv','tdx-local'})
        cfg = dict(max_batch_size=1, update_policy='manual', credential_ref=None)
        self.assertEqual((await self.request(base+'/csv/register', {'configuration':cfg}))[0], 200)
        self.assertEqual((await self.request(base+'/csv/register', {'configuration':cfg}))[0], 409)
        self.assertEqual((await self.request(base+'/csv/configuration',
            {'configuration':cfg,'expected_revision':0}, method='PUT'))[0], 422)
        self.assertEqual((await self.request(base+'/csv/configuration',
            {'configuration':cfg,'expected_revision':1}, method='PUT'))[1]['revision'], 2)
        self.assertEqual((await self.request(base+'/csv/health', {}))[1]['status'], 'AVAILABLE')
        self.assertEqual((await self.request(base+'/csv/health'))[1]['last_check']['status'], 'AVAILABLE')
        self.assertEqual((await self.request(base+'/csv/enabled', {'enabled':False},method='PUT'))[0], 200)
        self.assertEqual((await self.request('/api/v1/data-center/providers/csv/check', {}))[0], 403)
        self.assertEqual((await self.request('/api/v1/data-center/providers/csv/settings',
            {'enabled':True},method='PUT'))[0], 200)
        self.assertEqual((await self.request(base+'/csv/versions'))[1]['items'][0]['revision'], 2)
        self.assertNotIn(str(self.root), json.dumps((await self.request(base+'/csv'))[1]))
        status, error, _ = await self.request(base+'/csv/configuration',
            {'configuration':dict(cfg, password='secret-value'),'expected_revision':2},method='PUT')
        self.assertEqual(status, 422)
        self.assertNotIn('secret-value', json.dumps(error))

    async def test_tdx_disable_blocks_existing_task_entry(self):
        base = '/api/v1/data-center/provider-management'
        cfg = dict(max_batch_size=10000, update_policy='manual', credential_ref=None)
        self.assertEqual((await self.request(base+'/tdx-local/register', {'configuration':cfg}))[0], 200)
        self.assertEqual((await self.request(base+'/tdx-local/enabled', {'enabled':False},method='PUT'))[0], 200)
        status, _, _ = await self.request('/api/v1/local-day/tasks',
            {'kind':'LOCAL_INCREMENTAL','payload':{'mode':'incremental'},'idempotency_key':'test-disabled'})
        self.assertEqual(status, 403)
        self.assertEqual((await self.request(base+'/tdx-local/health', {}))[1]['status'], 'BLOCKED')
