"""Synthetic-only HTTP fixture. Never used by the application launcher."""
import argparse
import os
from pathlib import Path

import uvicorn
from pfrt.datasets.local_source_policy import registry_for
from pfrt.datasets.provider import Authorization
from pfrt.market.api import create_market_app
from pfrt.datasets.local_tabular import CsvProvider
from pfrt.datasets.provider_access import UsageEvidence, UsagePolicy
from pfrt.datasets.registry import ProviderRegistry

parser=argparse.ArgumentParser()
for name in ('root','local-day-root','local-day-source','local-backup-root','local-restore-root'):
    parser.add_argument('--'+name,type=Path,required=True)
parser.add_argument('--port',type=int,required=True)
parser.add_argument('--web-port',type=int,required=True)
a=parser.parse_args()
grant=Authorization('tdx-local','project-test-only',('tdx-raw-day',),verified=True,synthetic=True,raw_retention_allowed=True)
csv_path=a.root/'synthetic-provider.csv'
if not csv_path.exists():csv_path.write_text('instrument_id,trade_date,close\nSYN,2024-01-02,10\n')
provider_auth=Authorization('synthetic-csv','project-test-only',('daily',),verified=True,synthetic=True,raw_retention_allowed=True)
registry=ProviderRegistry(synthetic=True)
registry.register(CsvProvider(csv_path.resolve(),provider_auth,'daily','1d'),capabilities={('daily','1d')},purposes={'read'})
policy=UsagePolicy([UsageEvidence('synthetic-csv','daily',use,'a'*64,'test-operator','APPROVED')
                    for use in ('read_local','retain_local','display_local')])
catalog=(registry,policy,{'synthetic-csv':('CSV',{('daily','1d')})})
from pfrt.datasets.center import Center
from pfrt.datasets.trading_calendar import CalendarEntry,CalendarVersion,CalendarRegistry
from pfrt.datasets.standard_model import TradingCalendarDay,TradingSession
from pfrt.datasets.quality_evidence import QualityEvidence,QualityEvidenceRegistry
from datetime import date,timedelta
version=Center(a.root/'data').latest_version()
days=[]
for n in range(5):
    on=(date(2024,1,2)+timedelta(days=n)).isoformat()
    sessions=(TradingSession(on+'T09:30:00+08:00',on+'T15:00:00+08:00','Asia/Shanghai','day'),)
    days.append(CalendarEntry(TradingCalendarDay('fixture-cal','XSHG',on,True,sessions),'OPEN'))
calendars=CalendarRegistry([CalendarVersion('fixture-cal','XSHG','equity','v1','synthetic','a'*64,'SYNTHETIC',tuple(days))])
evidence=QualityEvidenceRegistry([QualityEvidence(version,'synthetic-m11','XSHG','equity','INS_SYN_00000',
    'fixture-v1','SYNTHETIC','a'*64,{d.day.trading_date:'ACTIVE' for d in days},'2024-01-06','2024-01-07T00:00:00Z')])
app=create_market_app(a.root/'data',None,a.root/'preferences.sqlite',os.environ['PFRT_NATIVE_TOKEN'],
    os.environ['PFRT_WEB_ENROLLMENT'],a.port,local_day_root=a.local_day_root,local_day_source=a.local_day_source,
    local_worker_enabled=True,local_source_registry=registry_for(grant),local_backup_root=a.local_backup_root,
    local_restore_root=a.local_restore_root,provider_catalog=catalog,calendar_catalog=calendars,quality_evidence=evidence,quality_synthetic=True,web_origin='http://127.0.0.1:'+str(a.web_port))
uvicorn.run(app,host='127.0.0.1',port=a.port,access_log=False)
