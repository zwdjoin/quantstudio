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
from market import test_api as api_tests


class ProviderManagementAPI(unittest.IsolatedAsyncioTestCase):
    request = api_tests.MarketAPI.request

    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        self.version = Center(self.root/'data').publish_request(api_tests.fixture(), 'fixture')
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
            api_tests.TOKEN, api_tests.CODE, provider_catalog=catalog, local_day_source=tdx,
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
