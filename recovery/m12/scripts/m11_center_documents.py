from pathlib import Path
import csv,json
R=Path(__file__).resolve().parents[1]
if (R/'M11_TRACEABILITY.csv').exists():raise SystemExit('One-time scaffolding only; preserve reviewed traceability and maintain it explicitly.')
def read(name):return list(csv.DictReader((R/name).open(encoding='utf-8-sig')))
original={r['requirement_id']:r for r in read('REQUIREMENTS.csv')}
links=[('REQ-MASTER-0001','M11-MASTER','test_center.CenterTests.test_master_alias_listing_sessions_calendar'),('REQ-PRODUCT-0004','M11-BARS','test_center.CenterTests.test_time_boundary_and_pit_revision_raw_unchanged'),('REQ-DATA-0001','M11-BARS','test_center.CenterTests.test_bars_schema_ohlc_duplicates_unknown_calendar'),('REQ-DATA-0002','M11-FACTOR','test_center.CenterTests.test_factors_adjusted_view_not_execution_price'),('REQ-DATA-0004','M11-ACTION','test_center.CenterTests.test_actions_complex_revision_times'),('REQ-DATA-0007','M11-PROVIDER','test_center.CenterTests.test_providers_blocked'),('REQ-DATA-0068','M11-MASTER','test_center.CenterTests.test_alias_history_and_delisting'),('REQ-OPS-0095','M11-PUBLISH','test_center.CenterTests.test_request_idempotency_crash_confirmation'),('REQ-BACKUP-0015','M11-RESTORE','test_center.CenterTests.test_backup_restore_preserves_new_assets')]
with (R/'M11_TRACEABILITY.csv').open('w') as f:
 fields=['requirement_id','source_ids','confirmation_status','original_task','original_test','original_acceptance','current_task','current_test','current_acceptance','scope'];w=csv.DictWriter(f,fieldnames=fields,lineterminator='\n');w.writeheader()
 for req,task,test in links:
  r=original[req];w.writerow(dict(requirement_id=req,source_ids=r['source_ids'],confirmation_status=r['confirmation_status'],original_task=r['task_id'],original_test=r['test_id'],original_acceptance=r['acceptance_id'],current_task=task,current_test=test,current_acceptance='AC-'+task,scope='synthetic schema-2 contract only; original acceptance unchanged; real supplier BLOCKED'))
p=R/'M1_BACKLOG.csv';rows=read('M1_BACKLOG.csv');fields=list(rows[0])
for r in rows:
 if r['task_id'].startswith('DEF-DAT-'):r['priority']='P0'
 # Existing DONE items refer to their historic datasets-m11.1 acceptance; no rewrite into new scope.
with p.open('w') as f:w=csv.DictWriter(f,fieldnames=fields,lineterminator='\n');w.writeheader();w.writerows(rows)
