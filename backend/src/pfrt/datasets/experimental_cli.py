"""Explicit local experimental import and recovery. Configuration stays outside the repository."""
import argparse
import hashlib
import json
import re
from pathlib import Path
from .experimental_real import ExperimentalStore, ExperimentalImportHandler, encode
from pfrt.market.task_queue import TaskQueue
from pfrt.market.worker import Worker


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--evidence-bundle',type=Path)
    p.add_argument('--evidence-trust-policy',type=Path)
    p.add_argument('--evidence-root',type=Path)
    sub=p.add_subparsers(dest='command',required=True)
    imp=sub.add_parser('import')
    group=imp.add_mutually_exclusive_group(required=True)
    group.add_argument('--raw-root',type=Path)
    group.add_argument('--sources',type=Path,help='Local symbol to raw_root and raw_version mapping')
    imp.add_argument('--raw-version')
    imp.add_argument('--identities',type=Path,required=True,help='Local JSON mapping TDX symbols to name, type and evidence')
    imp.add_argument('--symbol',action='append',required=True)
    imp.add_argument('--reference',type=Path,action='append',default=[],help='Local THS reference batch')
    imp.add_argument('--parent')
    imp.add_argument('--expected')
    imp.add_argument('--start')
    imp.add_argument('--end')
    sub.add_parser('versions')
    task=sub.add_parser('task');task.add_argument('queue_id');task.add_argument('action',choices=['list','cancel','retry']);task.add_argument('task_id',nargs='?')
    work=sub.add_parser('work')
    group=work.add_mutually_exclusive_group(required=True)
    group.add_argument('--raw-root',type=Path)
    group.add_argument('--sources',type=Path)
    work.add_argument('--identities',type=Path,required=True)
    work.add_argument('--reference',type=Path,action='append',default=[])
    sel=sub.add_parser('select');sel.add_argument('version');sel.add_argument('--expected')
    bak=sub.add_parser('backup');bak.add_argument('destination',type=Path)
    res=sub.add_parser('restore');res.add_argument('backup',type=Path)
    a=p.parse_args()
    from .operation_authorization import require_operation, AuthorizedImportHandler
    source_registry=None
    config=(a.evidence_bundle,a.evidence_trust_policy,a.evidence_root)
    if any(config):
        if not all(config): raise SystemExit('All evidence options required')
        from .evidence_registry import load_local_evidence
        _,source_registry,_=load_local_evidence(*config)
    if a.command=='restore':
        import sqlite3
        if a.backup.is_symlink() or not a.backup.is_file(): raise SystemExit('Invalid backup')
        with sqlite3.connect(a.backup.absolute().as_uri()+'?mode=ro',uri=True) as db:
            versions=[r[0] for r in db.execute('SELECT id FROM versions')]
        for version in versions:
            require_operation(source_registry,'experimental',version,'personal_local','backup','persistence')
        if not versions: raise SystemExit('Empty backup')
        ExperimentalStore.restore(a.backup,a.root)
        print('RESTORED');return
    sources=None
    raw_root=getattr(a,'raw_root',None)
    if a.command in ('import','work'):
        if a.sources:
            config=json.loads(a.sources.read_text())
            sources={s:(item['raw_root'],item['raw_version']) for s,item in config.items()}
            if a.command=='import' and a.raw_version: raise SystemExit('Use either sources or raw version')
        elif a.command=='import' and not a.raw_version: raise SystemExit('Raw version required')
        for path in ([p for p,v in sources.values()] if sources else [raw_root]):
            raw,target=Path(path).resolve(),a.root.resolve()
            if raw.is_relative_to(target) or target.is_relative_to(raw):
                raise SystemExit('Raw and experimental roots must be separate')
    if a.command=='import':
        versions=([v for _,v in sources.values()] if sources else [a.raw_version])
        for version in versions:
            require_operation(source_registry,'raw',version,'personal_local','persistence','conversion')
    store=ExperimentalStore(a.root,create=a.command=='import')
    if a.command=='task':
        if not re.fullmatch('[a-f0-9]{64}',a.queue_id): raise SystemExit('Invalid queue ID')
        path=a.root/('tasks-'+a.queue_id+'.sqlite')
        if not path.is_file(): raise SystemExit('Unknown queue')
        queue=TaskQueue(path)
        if a.action=='list': print(encode(queue.list()))
        elif not a.task_id: raise SystemExit('Task ID required')
        elif a.action=='cancel': print(encode(queue.cancel(a.task_id)))
        else: print(encode(queue.retry(a.task_id)))
        return
    if a.command=='work':
        identities=json.loads(a.identities.read_text())
        evidence={e['references'][0]['symbol']:e for e in (json.loads(f.read_text()) for f in a.reference)}
        handler=ExperimentalImportHandler(store,raw_root,identities,evidence,sources)
        path=a.root/('tasks-'+handler.config_id+'.sqlite')
        if not path.is_file(): raise SystemExit('Unknown queue')
        queue=TaskQueue(path)
        print(encode({'task_id':Worker(queue,{'EXPERIMENTAL_IMPORT':AuthorizedImportHandler(handler,source_registry)}).run_once()}))
        return
    if a.command=='import':
        identities=json.loads(a.identities.read_text())
        evidence={e['references'][0]['symbol']:e for e in (json.loads(f.read_text()) for f in a.reference)}
        request={'raw_version':a.raw_version,'symbols':sorted(a.symbol),'parent':a.parent,
                 'expected':a.expected,'start':a.start,'end':a.end}
        handler=ExperimentalImportHandler(store,raw_root,identities,evidence,sources)
        request['config_id']=handler.config_id
        queue=TaskQueue(a.root/('tasks-'+handler.config_id+'.sqlite'))
        # Bind idempotency to identity evidence as well as the requested raw snapshot.
        key=hashlib.sha256(encode([request,identities,evidence]).encode()).hexdigest()
        task,_=queue.enqueue('EXPERIMENTAL_IMPORT',request,key)
        worker=Worker(queue,{'EXPERIMENTAL_IMPORT':AuthorizedImportHandler(handler,source_registry)})
        while queue.get(task['task_id'])['state'] in ('queued','running'):
            if worker.run_once() is None: break
        result=queue.get(task['task_id'])
        print(encode({'state':result['state'],'result':result['result'],'error_code':result['error_code']}))
        if result['state']!='succeeded': raise SystemExit(1)
    elif a.command=='versions':
        print(encode({'active':store.active(),'versions':[m['version'] for m in store.versions()]}))
    elif a.command=='select':
        require_operation(source_registry,'experimental',a.version,'personal_local','persistence')
        store.select(a.version,a.expected);print('SELECTED')
    elif a.command=='backup':
        versions=[m['version'] for m in store.versions()]
        if not versions: raise SystemExit('Empty store')
        for version in versions:
            require_operation(source_registry,'experimental',version,'personal_local','backup','persistence')
        store.backup(a.destination);print('BACKED_UP')


if __name__=='__main__': main()
