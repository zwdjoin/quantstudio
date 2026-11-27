"""Scope and actual-time acceptance, separate from production distribution trust."""
def soak_accepted(result):
 if result.get('status')!='PASS' or result.get('actual_monotonic_seconds',0)<1800:return False
 if result.get('session_rotations',0)<3 or not result.get('normal_window_close_backend_alive'):return False
 if len(result.get('backups',[]))<3:return False
 return {'process_pause_resume','backend_restart_during_soak','bounded_memory_guard_and_cancel'}.issubset({x.get('id') for x in result.get('events',[]) if x.get('status')=='PASS'})
def gate(cases):
 required={'install_signature','installed_launch_upgrade_rollback','dynamic_session_security','soak_30min','mixed_storage_restore','cancel_resume','baseline','quality_checks'}
 ids=[c['id'] for c in cases]
 if len(ids)!=len(set(ids)):return 3
 if any(c['status']=='FAIL' for c in cases):return 1
 if not required.issubset(ids) or any(c['status']!='PASS' for c in cases):return 2
 return 0

def backend_soak_accepted(result):
 if result.get('backend_continuity_status')!='PASS' or result.get('actual_monotonic_seconds',0)<1800:return False
 if len(result.get('heartbeats',[]))<100 or len(result.get('backups',[]))<3:return False
 required={'process_pause_resume','backend_restart_during_soak','bounded_memory_guard_and_cancel'}
 return required.issubset({x.get('id') for x in result.get('events',[]) if x.get('status')=='PASS'})
