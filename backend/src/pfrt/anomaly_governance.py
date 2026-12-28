"""Operator CLI for local investigation and evidence-bound comparisons."""
import argparse
import json
import os
from pathlib import Path
import stat

from pfrt.datasets import anomaly_governance as gov
from pfrt.datasets.evidence_registry import Scope, load_local_evidence


def private_bytes(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077 or info.st_size > 16*1024*1024):
            raise PermissionError('PRIVATE_REFERENCE_REQUIRED')
        return stream.read(16*1024*1024+1)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command', required=True)
    a = sub.add_parser('analyze')
    for name in ('raw-root','quality','output'):
        a.add_argument('--'+name, type=Path, required=True)
    a.add_argument('--run', required=True)
    a.add_argument('--symbol', action='append', default=[])
    a.add_argument('--rule', action='append', choices=gov.RULES)
    a.add_argument('--start', type=int)
    a.add_argument('--end', type=int)
    for name in ('show','records','review'):
        a = sub.add_parser(name)
        a.add_argument('--store', type=Path, required=True)
        a.add_argument('--id', required=True)
        if name == 'records':
            a.add_argument('--offset', type=int, default=0)
            a.add_argument('--limit', type=int, default=100)
            a.add_argument('--rule', choices=gov.RULES)
        if name == 'review':
            a.add_argument('--state', choices=gov.STATES[1:], required=True)
            a.add_argument('--actor', required=True)
            a.add_argument('--reason', required=True)
            a.add_argument('--cause', default='UNKNOWN')
            a.add_argument('--expires-at')
            a.add_argument('--recheck')
            a.add_argument('--raw-root', type=Path)
            a.add_argument('--quality', type=Path)
            for key in ('bundle','policy','evidence-root'):
                a.add_argument('--'+key, type=Path)
            a.add_argument('--version')
    a = sub.add_parser('jump-policy')
    for name in ('store','policy-file','bundle','policy','evidence-root'):
        a.add_argument('--'+name, type=Path, required=True)
    a.add_argument('--id', required=True)
    a = sub.add_parser('compare')
    for name in ('raw-root','reference','bundle','policy','evidence-root','store'):
        a.add_argument('--'+name, type=Path, required=True)
    for name in ('version','symbol','provider','dataset','source-version','source-id'):
        a.add_argument('--'+name, required=True)
    a = sub.add_parser('reassess')
    for name in ('store','quality'):
        a.add_argument('--'+name,type=Path,required=True)
    a.add_argument('--id',required=True)
    a.add_argument('--run',required=True)
    a = sub.add_parser('compare-versions')
    for name in ('raw-root','store'):
        a.add_argument('--'+name,type=Path,required=True)
    for name in ('before','after','symbol','start','end'):
        a.add_argument('--'+name,required=True)
    a = sub.add_parser('scan-jumps')
    for name in ('raw-root','store','policy-file','bundle','policy','evidence-root'):
        a.add_argument('--'+name,type=Path,required=True)
    for name in ('version','start','end'):
        a.add_argument('--'+name,required=True)
    a.add_argument('--symbol',action='append',required=True)
    a = sub.add_parser('compare-actions')
    for name in ('left','right','bundle','policy','evidence-root','store'):
        a.add_argument('--'+name, type=Path, required=True)
    for name in ('symbol','left-provider','left-dataset','left-version','left-source',
                 'right-provider','right-dataset','right-version','right-source'):
        a.add_argument('--'+name, required=True)
    args = p.parse_args()
    try:
        if args.command == 'analyze':
            result = gov.analyze(args.raw_root,args.quality,args.run,args.output,symbols=args.symbol,
                                 start=args.start,end=args.end,rules=args.rule or gov.RULES)
            # Detailed distributions remain in the private catalog.
            result = {k:result[k] for k in ('id','counts','reasons','partitions','cause','publication')}
        elif args.command == 'show':
            result = gov.investigation(args.store,args.id)
        elif args.command == 'records':
            result = gov.records(args.store,args.id,offset=args.offset,limit=args.limit,rule=args.rule)
        elif args.command == 'review':
            registry = None
            if any((args.bundle,args.policy,args.evidence_root,args.version)):
                if not all((args.bundle,args.policy,args.evidence_root,args.version)):
                    raise ValueError('EVIDENCE_CONFIG')
                registry, _, _ = load_local_evidence(args.bundle,args.policy,args.evidence_root)
            result = gov.record_event(args.store,args.id,state=args.state,actor=args.actor,reason=args.reason,
                cause=args.cause,expires_at=args.expires_at,recheck=args.recheck,raw_root=args.raw_root,
                quality_path=args.quality,registry=registry,scope=Scope('TDX_LOCAL','raw',args.version) if args.version else None)
        elif args.command == 'reassess':
            result = gov.reassess(args.store,args.id,args.quality,args.run)
        elif args.command == 'compare-versions':
            from pfrt.datasets.catalog import external_root
            if external_root(args.store).is_relative_to(external_root(args.raw_root)):
                raise ValueError('GOVERNANCE_OUTPUT_OVERLAP')
            report = gov.compare_versions(args.raw_root,args.before,args.after,args.symbol,args.start,args.end)
            result = dict(id=gov.save_comparison(args.store,report),changes=len(report['changes']))
        elif args.command == 'scan-jumps':
            registry,_,_ = load_local_evidence(args.bundle,args.policy,args.evidence_root)
            report = gov.scan_jump_policy(args.raw_root,args.version,args.symbol,args.start,args.end,
                                          json.loads(private_bytes(args.policy_file)),registry)
            result = dict(id=gov.save_jump_research(args.store,report),publication='BLOCKED')
        elif args.command == 'compare-actions':
            registry,sources,_ = load_local_evidence(args.bundle,args.policy,args.evidence_root)
            left = Scope(args.left_provider,args.left_dataset,args.left_version)
            right = Scope(args.right_provider,args.right_dataset,args.right_version)
            report = gov.compare_actions(private_bytes(args.left),left,args.left_source,
                private_bytes(args.right),right,args.right_source,registry,sources,args.symbol)
            result = dict(id=gov.save_comparison(args.store,report),records=len(report['results']))
        elif args.command == 'jump-policy':
            registry,_,_ = load_local_evidence(args.bundle,args.policy,args.evidence_root)
            record = gov.record(args.store,args.id)
            result = gov.jump_assessment(record,json.loads(private_bytes(args.policy_file)),registry=registry,
                                         scope=Scope('TDX_LOCAL','raw',record['version']))
        else:
            from pfrt.datasets.catalog import external_root
            if external_root(args.store).is_relative_to(external_root(args.raw_root)):
                raise ValueError('GOVERNANCE_OUTPUT_OVERLAP')
            registry,sources,_ = load_local_evidence(args.bundle,args.policy,args.evidence_root)
            report = gov.compare_reference(args.raw_root,args.version,args.symbol,private_bytes(args.reference),
                Scope(args.provider,args.dataset,args.source_version),args.source_id,registry,sources)
            result = dict(id=gov.save_comparison(args.store,report),records=len(report['results']))
        print(json.dumps(result,sort_keys=True,ensure_ascii=False,allow_nan=False))
    except (ValueError, KeyError, PermissionError, OSError) as exc:
        code = str(exc)
        p.exit(1,(code if code.isupper() and code.replace('_','').isalnum() else 'GOVERNANCE_UNAVAILABLE')+'\n')


if __name__ == '__main__':
    main()
