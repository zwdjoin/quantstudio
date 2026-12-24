"""Explicit, read-only storage diagnostics. No cleanup is performed."""
from datetime import datetime,timezone
import shutil
from .catalog import external_root
from .day_store import storage_inventory


def diagnose(root,queue=None):
    checked=datetime.now(timezone.utc).isoformat()
    root=external_root(root)
    parent=root
    while not parent.exists() and parent!=parent.parent:parent=parent.parent
    try:
        usage=shutil.disk_usage(parent)
        capacity={'total_bytes':usage.total,'free_bytes':usage.free,'used_bytes':usage.used}
    except OSError:
        return dict(status='UNAVAILABLE',checked_at=checked,reason='CAPACITY_UNAVAILABLE',automatic_deletion=False)
    try:
        inventory=storage_inventory(root)
        status=inventory['status']
        reason=None if status=='CLEAN' else 'INVENTORY_REVIEW_REQUIRED'
    except Exception:
        # Database and filesystem exceptions may contain local paths.
        inventory=None;status='UNAVAILABLE';reason='INVENTORY_UNAVAILABLE'
    history=[]
    if queue is not None:
        history=[{k:t.get(k) for k in ('task_id','kind','state','started_at','finished_at','error_code')}
                 for t in queue.list(100,kinds=('LOCAL_BACKUP','LOCAL_RESTORE'))]
    return dict(status=status,reason=reason,checked_at=checked,capacity=capacity,inventory=inventory,
                recent_backup_tasks=history,history_window='LATEST_100_BACKUP_RESTORE_TASKS',automatic_deletion=False)
