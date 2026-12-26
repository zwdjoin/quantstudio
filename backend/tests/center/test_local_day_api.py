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
        if kwargs.get('local_worker_enabled') and 'local_source_registry' not in kwargs:
            from pfrt.datasets.local_source_policy import registry_for
            from pfrt.datasets.provider import Authorization
            kwargs['local_source_registry']=registry_for(Authorization('tdx-local','project-test-only',('tdx-raw-day',),
                verified=True,synthetic=True,raw_retention_allowed=True))
        self.app = create_market_app(self.root / "data", self.version, self.root / "prefs.sqlite",
                                     TOKEN, "w" * 32, **kwargs)
        self.addAsyncCleanup(self.app.router.shutdown)

    async def get(self, query="", token=TOKEN, path=None, method="GET", body=None):
        events = []

        async def receive():
            return dict(type="http.request", body=json.dumps(body).encode() if body is not None else b"", more_body=False)

        async def send(event):
            events.append(event)

        await self.app(dict(type="http", method=method, path=path if path and path.startswith('/api/') else BASE + (path or ("/sample" if "symbol=" in query else "/quality" if "version=" in query else "")),
                            query_string=query.encode(), headers=[
                                (b"host", b"127.0.0.1:8785"), (b"origin", NATIVE.encode()),
                                (b"authorization", ("Bearer " + token).encode()), (b"content-type",b"application/json")]), receive, send)
        return events[0]["status"], json.loads(events[1]["body"])

    async def test_default_disabled(self):
        self.launch()
        self.assertEqual((await self.get())[0], 403)
        status,value=await self.get(path='/api/v1/data-center/overview')
        self.assertEqual((status,value['enabled']),(200,False))
        self.assertEqual((await self.get(path='/api/v1/data-center/versions'))[1]['items'],[])

    async def test_center_catalog_reads_committed_versions_and_bounds_pages(self):
        from pfrt.datasets.day_store import DAY, ingest
        source=self.root/'source';source.mkdir()
        (source/'sh600000.day').write_bytes(DAY.pack(20240102,100,120,90,110,110.,100,0))
        destination=self.root/'raw-store'
        result=ingest(source,destination)
        self.launch(local_day_root=destination,local_day_source=source)
        base='/api/v1/data-center'
        self.assertEqual((await self.get(path=base+'/overview',token='wrong'))[0],401)
        status,overview=await self.get(path=base+'/overview')
        self.assertEqual((status,overview['version_count'],overview['latest']['version']),(200,1,result['version']))
        status,page=await self.get('offset=1&limit=1',path=base+'/versions')
        self.assertEqual((status,page['total'],page['items']),(200,1,[]))
        self.assertEqual((await self.get('limit=101',path=base+'/versions'))[0],422)
        status,sources=await self.get(path=base+'/sources')
        self.assertEqual((status,sources['items'][0]['id']),(200,'tdx-local'))
        self.assertNotIn(str(source),json.dumps(sources))
        (source/'sh600000.day').write_bytes(DAY.pack(20240103,110,130,100,120,120.,200,0))
        second=ingest(source,destination)['version']
        status,diff=await self.get('before='+result['version']+'&after='+second,path=base+'/compare')
        self.assertEqual((status,diff['added_partitions'],diff['removed_partitions']),(200,1,1))
        self.assertEqual((await self.get('before=bad&after='+second,path=base+'/compare'))[0],422)
        status,detail=await self.get(path=base+'/versions/'+result['version']+'/lineage')
        self.assertEqual((status,detail['source_fingerprint']),(200,result['version']))
        self.assertFalse(detail['pit_eligible'])
        self.assertEqual(detail['import_run_count'],1)
        self.assertNotIn(str(source),json.dumps(detail))
        self.assertNotIn('sh600000',json.dumps(detail))
        self.assertEqual((await self.get(path=base+'/versions/'+'f'*64+'/lineage'))[0],404)
        self.assertEqual((await self.get(path=base+'/versions/bad/lineage'))[0],422)
        self.assertEqual((await self.get(path=base+'/versions/'+result['version']+'/lineage',token='wrong'))[0],401)
        status,other=await self.get(path=base+'/versions/'+second+'/lineage')
        self.assertEqual((status,other['source_fingerprint']),(200,second))
        self.assertNotEqual(detail['source_fingerprint'],other['source_fingerprint'])

    async def test_raw_history_query_is_version_locked_filtered_and_paged(self):
        from pfrt.datasets.day_store import DAY, ingest
        source=self.root/'source';source.mkdir()
        (source/'sh600000.day').write_bytes(b''.join([
            DAY.pack(20240102,100,120,90,110,110.25,100,7),
            DAY.pack(20240103,110,130,100,120,120.5,200,8),
            DAY.pack(20240104,120,140,110,130,130.75,300,9),
        ]))
        (source/'sz000001.day').write_bytes(DAY.pack(20240103,200,220,190,210,210.0,400,10))
        destination=self.root/'raw-store';version=ingest(source,destination)['version']
        self.launch(local_day_root=destination,local_day_source=source)
        endpoint='/api/v1/local-day/history'
        query=f'symbol=sh600000&version={version}&start=2024-01-02&end=2024-01-04&limit=2&offset=1'
        self.assertEqual((await self.get(query,path=endpoint,token='wrong'))[0],401)
        status,page=await self.get(query,path=endpoint)
        self.assertEqual((status,page.get('dataset_layer'),page.get('scope')),(200,'RAW','LOCAL_REAL_RAW'),page)
        self.assertEqual((page['total'],page['offset'],len(page['rows'])),(3,1,2))
        self.assertEqual([row['trade_date'] for row in page['rows']],[20240103,20240104])
        self.assertEqual((page['rows'][0]['amount_raw'],page['rows'][0]['volume_raw'],page['rows'][0]['tail_raw']),
                         (120.5,200,8))
        self.assertEqual(page['field_semantics'],'UNKNOWN')
        self.assertFalse(page['standard_allowed']);self.assertFalse(page['strict_pit_allowed'])
        self.assertEqual((await self.get(f'symbol=sh600000&version={version}&start=2024-02-01&end=2024-01-01',path=endpoint))[0],422)
        self.assertEqual((await self.get(f'symbol=sh600000&version={version}&limit=501',path=endpoint))[0],422)
        self.assertEqual((await self.get(f'symbol=sh600000&version={"f"*64}',path=endpoint))[0],404)


    async def test_source_settings_gate_new_imports_and_persist(self):
        source=self.root/'source';source.mkdir()
        self.launch(local_day_root=self.root/'store',local_day_source=source,local_worker_enabled=True)
        path='/api/v1/data-center/sources/tdx-local'
        status,value=await self.get(path=path,method='PUT',body={'name':'本地测试','accept_new_tasks':False})
        self.assertEqual((status,value['accept_new_tasks']),(200,False))
        payload={'kind':'LOCAL_INCREMENTAL','payload':{'mode':'incremental'},'idempotency_key':'disabled-source'}
        self.assertEqual((await self.get(path='/tasks',method='POST',body=payload))[0],409)
        status,sources=await self.get(path='/api/v1/data-center/sources')
        self.assertEqual((status,sources['items'][0]['name']),(200,'本地测试'))
        self.assertEqual((await self.get(path=path,method='PUT',body={'name':'x','accept_new_tasks':'yes'}))[0],422)

    async def test_source_without_valid_usage_grant_is_denied(self):
        from pfrt.datasets.local_source_policy import registry_for
        from pfrt.datasets.provider import Authorization
        source=self.root/'source';source.mkdir()
        grant=Authorization('tdx-local','project-test-only',('tdx-raw-day',),verified=True,synthetic=True,
                            raw_retention_allowed=True,expires_at='2000-01-01T00:00:00Z')
        self.launch(local_day_root=self.root/'store',local_day_source=source,local_worker_enabled=True,
                    local_source_registry=registry_for(grant))
        status,value=await self.get(path='/api/v1/data-center/sources')
        self.assertEqual((status,value['items'][0]['authorization']),(200,'UNVERIFIED'))
        payload={'kind':'LOCAL_INCREMENTAL','payload':{'mode':'incremental'},'idempotency_key':'expired-grant'}
        self.assertEqual((await self.get(path='/tasks',method='POST',body=payload))[0],403)

    async def test_backup_restore_tasks_use_independent_destinations(self):
        from pfrt.datasets.day_store import DAY,ingest,summary
        source=self.root/'source';source.mkdir()
        (source/'sh600000.day').write_bytes(DAY.pack(20240102,100,120,90,110,110.,100,0))
        store=self.root/'store';version=ingest(source,store)['version']
        backups=self.root/'backups';restores=self.root/'restores'
        self.launch(local_day_root=store,local_day_source=source,local_worker_enabled=True,
                    local_backup_root=backups,local_restore_root=restores)
        await self.app.router.startup()
        async def execute(kind,body,key):
            status,created=await self.get(path='/tasks',method='POST',body={'kind':kind,'payload':body,'idempotency_key':key})
            self.assertEqual(status,200,created)
            ident=created['task']['task_id']
            for _ in range(200):
                _,detail=await self.get(path='/tasks/'+ident)
                if detail['task']['state'] in ('succeeded','failed'):break
                await asyncio.sleep(.05)
            self.assertEqual(detail['task']['state'],'succeeded',detail)
            return ident
        backup=await execute('LOCAL_BACKUP',{},'backup-test')
        restore=await execute('LOCAL_RESTORE',{'backup_id':backup},'restore-test')
        self.assertEqual(summary(restores/restore)['version'],version)
        self.assertEqual(summary(store)['version'],version)
        status,health=await self.get(path='/api/v1/data-center/storage/health')
        self.assertEqual((status,health['status'],health['automatic_deletion']),(200,'CLEAN',False))
        self.assertTrue(any(t['kind']=='LOCAL_RESTORE' for t in health['recent_backup_tasks']))
        self.assertEqual((await self.get(path='/api/v1/data-center/storage/health',token='wrong'))[0],401)
        status,inventory=await self.get(path='/api/v1/data-center/backups')
        self.assertEqual((status,inventory['items']),(200,[{'id':backup,'verification':'NOT_CHECKED'}]))

    async def test_provider_preview_authorization_and_audit(self):
        import sqlite3
        from pfrt.datasets.local_tabular import CsvProvider
        from pfrt.datasets.provider import Authorization
        from pfrt.datasets.provider_access import UsageEvidence,UsagePolicy
        from pfrt.datasets.registry import ProviderRegistry
        path=self.root/'synthetic.csv'
        path.write_text('instrument_id,trade_date,close\nSYN,2024-01-02,10\n')
        auth=Authorization('csv','project-test-only',('daily',),verified=True,synthetic=True)
        registry=ProviderRegistry(synthetic=True)
        registry.register(CsvProvider(path.resolve(),auth,'daily','1d'),capabilities={('daily','1d')},purposes={'read'})
        uses=[UsageEvidence('csv','daily',u,'a'*64,'operator','APPROVED') for u in ('read_local','display_local')]
        self.launch(provider_catalog=(registry,UsagePolicy(uses),{'csv':('CSV',{('daily','1d')})}))
        body=dict(dataset='daily',frequency='1d',start='2024-01-01',end='2024-01-03')
        endpoint='/api/v1/data-center/providers/csv/preview'
        self.assertEqual((await self.get(path=endpoint,method='POST',token='wrong',body=body))[0],401)
        denied=await self.get(path=endpoint,method='POST',body=dict(body,dataset='other'))
        self.assertEqual(denied[0],403)
        status,result=await self.get(path=endpoint,method='POST',body=body)
        self.assertEqual((status,result['records'][0]['close']),(200,'10'))
        audit=self.root/'data'/'provider-audit.sqlite'
        self.assertEqual(audit.stat().st_mode & 0o777,0o600)
        with sqlite3.connect(audit) as db:
            self.assertEqual(db.execute('SELECT provider,dataset,status,records FROM provider_access_events ORDER BY rowid').fetchall(),
                             [('csv','other','DENIED',0),('csv','daily','SUCCESS',1)])
        settings='/api/v1/data-center/providers/csv/settings'
        self.assertEqual((await self.get(path=settings,method='PUT',body={'enabled':False}))[0],200)
        self.assertEqual((await self.get(path=endpoint,method='POST',body=body))[0],403)
        self.assertFalse((await self.get(path='/api/v1/data-center/providers'))[1]['items'][0]['enabled'])
        self.assertEqual((await self.get(path=settings,method='PUT',body={'enabled':'true'}))[0],422)
        self.assertEqual((await self.get(path=settings,method='PUT',body={'enabled':True}))[0],200)
        self.assertEqual((await self.get(path=endpoint,method='POST',body=body))[0],200)


    async def test_calendar_quality_report_http_and_history(self):
        from pfrt.datasets.trading_calendar import CalendarEntry,CalendarVersion
        from pfrt.datasets.standard_model import TradingCalendarDay,TradingSession
        days=[]
        for on in ('2024-01-02','2024-01-03','2024-01-04'):
            session=TradingSession(on+'T09:30:00+08:00',on+'T15:00:00+08:00','Asia/Shanghai','day')
            days.append(CalendarEntry(TradingCalendarDay('cal','XSHG',on,True,(session,)),'OPEN'))
        calendar=CalendarVersion('cal','XSHG','equity','v1','synthetic','a'*64,'SYNTHETIC',tuple(days))
        from pfrt.datasets.trading_calendar import CalendarRegistry
        from pfrt.datasets.quality_evidence import QualityEvidence,QualityEvidenceRegistry
        calendars=CalendarRegistry([calendar])
        evidence=QualityEvidenceRegistry([QualityEvidence(self.version,'synthetic-m11','XSHG','equity',
            'INS_SYN_00000','e1','SYNTHETIC','a'*64,
            {'2024-01-02':'ACTIVE','2024-01-03':'SUSPENDED','2024-01-04':'ACTIVE'},'2024-01-04','2024-01-05T00:00:00Z')])
        self.launch(calendar_catalog=calendars,quality_evidence=evidence,quality_synthetic=True)
        base='/api/v1/data-center'
        self.assertEqual((await self.get(path=base+'/calendars'))[1]['items'][0]['market'],'XSHG')
        status,days=await self.get('start=2024-01-01&end=2024-01-06',path=base+'/calendars/cal/v1')
        self.assertEqual((status,days['items'][-1]['state']),(200,'UNKNOWN'))
        body=dict(version=self.version,calendar_id='cal',calendar_version='v1',instrument_id='INS_SYN_00000',
                  start='2024-01-02',end='2024-01-04',as_of='2024-01-10T00:00:00Z')
        status,result=await self.get(path=base+'/quality/reports',method='POST',body=body)
        self.assertEqual(status,200,result)
        self.assertEqual(result['report']['suspended_days'],1)
        self.assertEqual(result['report']['coverage'],1)
        self.assertEqual((await self.get('version='+self.version,path=base+'/quality/reports'))[1]['items'][0]['id'],result['id'])
        self.assertEqual((await self.get(path=base+'/quality/reports/'+result['id']))[1],result['report'])
        self.assertEqual((await self.get(path=base+'/quality/reports',token='wrong',method='POST',body=body))[0],401)
        self.assertEqual((await self.get(path=base+'/quality/reports',method='POST',body=dict(body,instrument_id='bad')))[0],422)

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
