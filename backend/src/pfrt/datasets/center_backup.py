"""Explicitly configured local backup jobs, with independent restore targets."""
from pathlib import Path
import re

from pfrt.market.execution import ExecutionResult
from . import day_backup
from .catalog import external_root

_ID = re.compile(r'[a-f0-9]{32}')


def separate_roots(*values):
    roots = [external_root(v) for v in values if v is not None]
    if any(a == b or a in b.parents or b in a.parents for i, a in enumerate(roots) for b in roots[i+1:]):
        raise ValueError('DATA_ROOTS_MUST_BE_INDEPENDENT')


def inventory(root):
    if root is None:return {'items': []}
    root = external_root(root)
    if not root.exists():return {'items': []}
    items=[]
    for path in sorted(root.iterdir(), reverse=True):
        if not _ID.fullmatch(path.name) or path.is_symlink() or not (path/'tdx-raw'/'catalog.sqlite').is_file():continue
        items.append({'id':path.name,'verification':'NOT_CHECKED'})
    return {'items':items}


class LocalBackupHandler:
    def __init__(self, store, backup_root, restore_root=None, *, restore=False):
        self.store=external_root(store)
        self.backup_root=external_root(backup_root)
        self.restore_root=external_root(restore_root) if restore_root else None
        self.restore=restore
        separate_roots(self.store,self.backup_root,self.restore_root)

    def execute(self, request, context):
        if self.restore:
            if not isinstance(request,dict) or set(request)!={'backup_id'} or not isinstance(request['backup_id'],str) or not _ID.fullmatch(request['backup_id']):
                return ExecutionResult('failed',code='BACKUP_REQUEST_INVALID')
            source=self.backup_root/request['backup_id'];destination=self.restore_root/context.task_id
        else:
            if request!={}:return ExecutionResult('failed',code='BACKUP_REQUEST_INVALID')
            source=self.store;destination=self.backup_root/context.task_id
        context.cancellation_token.raise_if_cancelled();context.check_lease()
        if destination.is_symlink():return ExecutionResult('failed',code='BACKUP_DESTINATION_UNSAFE')
        published=(destination/'tdx-raw'/'catalog.sqlite').is_file()
        if destination.exists() and not published:
            prefix='.tdx-restore-' if self.restore else '.tdx-backup-'
            if not destination.is_dir() or any(p.is_symlink() or not p.is_dir() or not p.name.startswith(prefix) for p in destination.iterdir()):
                return ExecutionResult('failed',code='BACKUP_DESTINATION_CONFLICT')
        if published:
            # A prior attempt may have published before its queue acknowledgement.
            with day_backup._store_lock(day_backup._store_root(destination)):
                result=day_backup._validated(day_backup._store_root(destination))
            if self.restore:
                with day_backup._store_lock(day_backup._store_root(source)):
                    if result!=day_backup._validated(day_backup._store_root(source)):
                        return ExecutionResult('failed',code='BACKUP_REPLAY_CONFLICT')
        else:
            operation=day_backup.restore if self.restore else day_backup.backup
            def check():
                context.cancellation_token.raise_if_cancelled()
                context.check_lease()
            result=operation(source,destination,before_publish=context.before_commit,check=check)
        return ExecutionResult('succeeded',{'artifact_id':context.task_id,'versions':result['versions'],
            'version':result['latest']['version'],'operation':'RESTORE' if self.restore else 'BACKUP'})
