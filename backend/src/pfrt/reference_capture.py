"""Operate authorized remote daily-bar reference captures through the durable local worker."""
import argparse
import json
import os
from pathlib import Path
import stat

from pfrt.datasets.catalog import external_root
from pfrt.datasets.provider_access import load_local_providers
from pfrt.datasets.provider_management import ProviderManagement
from pfrt.datasets.reference_capture import (ReferenceCaptureHandler, ReferenceComparisonHandler, ReferenceHealthHandler,
    _private_dir, validate_capture, ReferenceScheduler)
from pfrt.datasets.provider_ingestion import hashed
from pfrt.market.task_queue import TaskQueue
from pfrt.market.worker import Worker


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--providers',required=True,help='Private trusted provider configuration')
    parser.add_argument('--workspace',required=True,help='Private external capture directory')
    parser.add_argument('--comparison-config',help='Private signed-evidence comparison configuration')
    sub=parser.add_subparsers(dest='command',required=True)
    reg=sub.add_parser('register');reg.add_argument('provider')
    submit=sub.add_parser('submit')
    for name in ('provider','instrument','start','end','operation_id'):submit.add_argument(name)
    submit.add_argument('--batch-size',type=int,default=300)
    export=sub.add_parser('export')
    for name in ('provider','operation_id','symbol','source_id','output'):export.add_argument(name)
    compare=sub.add_parser('compare-submit')
    for name in ('provider','operation_id','symbol','source_id'):compare.add_argument(name)
    schedule=sub.add_parser('schedule-set')
    for name in ('provider','instrument','time','zone'):schedule.add_argument(name)
    schedule.add_argument('--lookback-days',type=int,default=7)
    schedule.add_argument('--symbol');schedule.add_argument('--source-id')
    disable=sub.add_parser('schedule-disable');disable.add_argument('id')
    health=sub.add_parser('health-submit')
    for name in ('provider','instrument','date'):health.add_argument(name)
    sub.add_parser('worker')
    sub.add_parser('worker-once')
    status=sub.add_parser('status');status.add_argument('task_id')
    args=parser.parse_args()
    try:
        config=Path(args.providers).absolute()
        info=config.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or stat.S_IMODE(info.st_mode)&0o077:
            raise PermissionError('PROVIDER_CONFIG_PRIVATE')
        root=_private_dir(args.workspace)
        catalog=load_local_providers(config)
        manager=ProviderManagement(root/'providers.sqlite',catalog)
        catalog[0].management_guard=manager.require_batch
        queue=TaskQueue(root/'tasks.sqlite')
        comparison=None
        if args.comparison_config:
            path=Path(args.comparison_config).absolute()
            meta=path.lstat()
            if not stat.S_ISREG(meta.st_mode) or meta.st_uid!=os.getuid() or stat.S_IMODE(meta.st_mode)&0o077:
                raise PermissionError('COMPARISON_CONFIG_PRIVATE')
            comparison=json.loads(path.read_text())
            if set(comparison)!={'raw_root','raw_version','store','bundle','policy','evidence_root','source_version'}:
                raise ValueError('COMPARISON_CONFIG')
        if args.command=='register':
            adapter=catalog[0]._entries[args.provider].provider
            from pfrt.datasets.tushare_daily import TushareDailyProvider
            if not isinstance(adapter,TushareDailyProvider):raise ValueError('CAPTURE_PROVIDER')
            manager.register(args.provider,dict(max_batch_size=300,update_policy='manual',credential_ref=adapter.credential_ref))
            manager.set_enabled(args.provider,True)
            result=dict(registered=args.provider)
        elif args.command=='submit':
            payload={k:getattr(args,k) for k in ('provider','instrument','start','end','operation_id','batch_size')}
            validate_capture(payload,catalog,manager)
            task,created=queue.enqueue('REFERENCE_CAPTURE',payload,'capture-'+args.operation_id)
            result=dict(task_id=task['task_id'],created=created)
        elif args.command=='export':
            from pfrt.datasets.reference_capture import export_reference
            import hashlib
            data=export_reference(catalog,manager,root,args.provider,args.operation_id,args.symbol,args.source_id)
            output=external_root(args.output)
            parent=output.parent.stat()
            if parent.st_uid!=os.getuid() or stat.S_IMODE(parent.st_mode)&0o077:raise PermissionError('OUTPUT_PRIVATE')
            fd=os.open(output,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
            with os.fdopen(fd,'wb') as stream:stream.write(data)
            result=dict(sha256=hashlib.sha256(data).hexdigest(),status='EXPORTED_NOT_VERIFIED')
        elif args.command=='health-submit':
            payload={k:getattr(args,k) for k in ('provider','instrument','date')}
            import uuid
            task,created=queue.enqueue('REFERENCE_HEALTH',payload,'health-'+uuid.uuid4().hex)
            result=dict(task_id=task['task_id'],created=created)
        elif args.command=='compare-submit':
            if comparison is None:raise ValueError('COMPARISON_CONFIG_REQUIRED')
            payload={k:getattr(args,k) for k in ('provider','operation_id','symbol','source_id')}
            payload['binding']=hashed(comparison)
            task,created=queue.enqueue('REFERENCE_COMPARE',payload,'compare-'+hashed(payload))
            result=dict(task_id=task['task_id'],created=created)
        elif args.command=='schedule-set':
            result=ReferenceScheduler(queue,catalog,manager,comparison).set_daily(args.provider,args.instrument,args.time,args.zone,args.lookback_days,
                symbol=args.symbol,source_id=args.source_id)
        elif args.command=='schedule-disable':
            ReferenceScheduler(queue,catalog,manager).disable(args.id)
            result=dict(disabled=True)
        elif args.command in ('worker','worker-once'):
            handlers={'REFERENCE_CAPTURE':ReferenceCaptureHandler(catalog,manager,root/'captures'),
                      'REFERENCE_HEALTH':ReferenceHealthHandler(catalog,manager)}
            if comparison is not None:
                handlers['REFERENCE_COMPARE']=ReferenceComparisonHandler(catalog,manager,root,comparison)
            worker=Worker(queue,handlers,max_runtime_seconds=3600)
            scheduler=ReferenceScheduler(queue,catalog,manager,comparison)
            if args.command=='worker':
                import time
                try:
                    while True:
                        scheduler.tick()
                        if worker.run_once() is None:time.sleep(1)
                except KeyboardInterrupt:
                    worker.stop()
                result=dict(stopped=True)
            else:
                scheduler.tick()
                result=dict(task_id=worker.run_once())
        else:
            task=queue.get(args.task_id)
            result={k:task[k] for k in ('task_id','state','error_code','progress','result')}
        print(json.dumps(result,ensure_ascii=False))
    except (OSError,ValueError,KeyError,PermissionError,RuntimeError):
        parser.exit(2,'CAPTURE_OPERATION_FAILED; check local configuration and authorization\n')


if __name__=='__main__':main()
