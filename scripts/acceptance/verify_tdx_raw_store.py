"""Privately verify every local source DAY record against one immutable Raw version."""
import argparse
import json
from pathlib import Path
import sys

from pfrt.datasets.tdx_store_audit import audit_store, save_private_report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--store',type=Path,required=True)
    parser.add_argument('--version',required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    report=audit_store(args.source,args.store,args.version)
    save_private_report(report,args.output,source_root=args.source,repo_root=Path(__file__).resolve().parents[2])
    print(json.dumps({'status':report['status'],'files':report['imported_files'],
                      'records_compared':report['records_compared'],'differences':report['row_differences']}))
    return 0 if report['status']=='PASS' else 1

if __name__=='__main__':
    try:raise SystemExit(main())
    except (OSError,ValueError,RuntimeError,KeyError) as exc:
        print(json.dumps({'status':'FAIL','error':type(exc).__name__}),file=sys.stderr)
        raise SystemExit(2)
