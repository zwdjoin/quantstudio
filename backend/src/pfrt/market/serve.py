"""Explicit local service launcher. Secrets arrive at runtime, never compiled into the UI."""
from pathlib import Path
import os,argparse
import uvicorn
from .api import create_market_app

def main():
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--version',default=None,help='optional dataset version; omit to open the latest committed version');p.add_argument('--port',type=int,default=8785);p.add_argument('--web-port',type=int,default=5184,help='Authorized loopback Web origin port')
 p.add_argument('--evidence-bundle',type=Path,help='Private read-only evidence bundle')
 p.add_argument('--evidence-trust-policy',type=Path,help='Independently provisioned private trust policy')
 p.add_argument('--evidence-root',type=Path,help='Private local evidence documents')
 p.add_argument('--experimental-real-root',type=Path,help='Explicitly enable read-only experimental real datasets')
 p.add_argument('--local-day-root',type=Path,help='External Raw Day Store directory; read-only UI unless local Worker is explicitly enabled')
 p.add_argument('--local-day-source',type=Path,help='Explicitly authorize local Raw Day source directory for Worker imports')
 p.add_argument('--enable-local-worker',action='store_true',help='Start the local DayStore Worker; off by default')
 p.add_argument('--local-backup-root',type=Path,help='Authorize an independent local backup directory')
 p.add_argument('--local-restore-root',type=Path,help='Authorize independent new restore directories')
 p.add_argument('--local-source-authorization',type=Path,help='Trusted local Raw usage authorization JSON')
 p.add_argument('--local-provider-config',type=Path,help='Trusted local provider configuration; never sent to the browser')
 p.add_argument('--provider-credential-dir',type=Path,help='Private local credential alias directory')
 p.add_argument('--provider-management-db',type=Path,help='Private provider metadata database shared with Data Operations')
 p.add_argument('--local-provider-descriptors',type=Path,help='Private remote endpoint metadata; does not enable remote access')
 p.add_argument('--local-calendar-config',type=Path,help='Trusted local versioned calendar evidence')
 p.add_argument('--local-historical-identity-store',type=Path,help='Private read-only historical identity observations')
 p.add_argument('--local-research-snapshot-dir',type=Path,help='Private independent directory for research scope snapshots')
 p.add_argument('--local-historical-event-dir',type=Path,help='Private read-only official event candidates')
 p.add_argument('--operations-config',type=Path,help='Private data operations configuration; worker runs separately')
 p.add_argument('--local-quality-evidence',type=Path,help='Trusted scoped security status and source watermark evidence')
 a=p.parse_args()
 if any((a.evidence_bundle,a.evidence_trust_policy,a.evidence_root)) and not all((a.evidence_bundle,a.evidence_trust_policy,a.evidence_root)):raise SystemExit('All three evidence options are required')
 evidence=sources=research=None
 if a.evidence_bundle:
  from pfrt.datasets.evidence_registry import load_local_evidence
  evidence,sources,research=load_local_evidence(a.evidence_bundle,a.evidence_trust_policy,a.evidence_root)
 token=os.environ.get('PFRT_NATIVE_TOKEN','');code=os.environ.get('PFRT_WEB_ENROLLMENT','')
 if len(token)<32 or len(code)<32:raise SystemExit('Runtime session credentials required; do not place them in source or logs')
 if a.enable_local_worker and (a.local_day_root is None or (a.local_day_source is None and a.local_provider_config is None)):raise SystemExit('--enable-local-worker requires --local-day-root and a source or provider config')
 from pfrt.datasets.local_source_policy import load_registry
 from pfrt.datasets.provider_access import load_local_providers
 from pfrt.datasets.provider_management import CredentialReferences
 from pfrt.datasets.trading_calendar import load_calendars
 from pfrt.datasets.quality_evidence import load_quality_evidence
 quality_evidence=load_quality_evidence(a.local_quality_evidence) if a.local_quality_evidence else None
 calendars=load_calendars(a.local_calendar_config) if a.local_calendar_config else None
 provider_credentials=CredentialReferences(directory=a.provider_credential_dir) if a.provider_credential_dir else CredentialReferences()
 catalog=load_local_providers(a.local_provider_config,credentials=provider_credentials) if a.local_provider_config else None
 from pfrt.datasets.provider_management import load_remote_descriptors
 descriptors=load_remote_descriptors(a.local_provider_descriptors) if a.local_provider_descriptors else None
 registry=load_registry(a.local_source_authorization) if a.local_source_authorization else None
 app=create_market_app(a.root/'data',a.version,a.root/'preferences.sqlite',token,code,a.port,local_day_root=a.local_day_root,local_day_source=a.local_day_source,local_worker_enabled=a.enable_local_worker,local_backup_root=a.local_backup_root,local_restore_root=a.local_restore_root,local_source_registry=registry,provider_catalog=catalog,provider_descriptors=descriptors,provider_management_db=a.provider_management_db,provider_credential_dir=a.provider_credential_dir,calendar_catalog=calendars,quality_evidence=quality_evidence,experimental_real_root=a.experimental_real_root,evidence_registry=evidence,source_registry=sources,research_catalog=research,historical_identity_store=a.local_historical_identity_store,historical_event_dir=a.local_historical_event_dir,research_snapshot_dir=a.local_research_snapshot_dir,operations_config=a.operations_config,web_origin='http://127.0.0.1:'+str(a.web_port));uvicorn.run(app,host='127.0.0.1',port=a.port,access_log=False)
if __name__=='__main__':main()
