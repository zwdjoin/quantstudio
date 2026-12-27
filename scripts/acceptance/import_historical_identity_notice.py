"""Import the allowlisted SZSE historical notice into a private sidecar."""
import argparse
from pathlib import Path
from urllib.request import Request, urlopen
from pfrt.datasets.historical_identity import SOURCE, import_notice

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--store',required=True,type=Path)
    args=p.parse_args()
    target=args.store.resolve()
    repo=Path(__file__).resolve().parents[2]
    if target==repo or repo in target.parents:raise SystemExit('PRIVATE_STORE_REQUIRED')
    with urlopen(Request(SOURCE,headers={'User-Agent':'Mozilla/5.0'}),timeout=30) as r:
        if r.geturl()!=SOURCE:raise SystemExit('UNEXPECTED_REDIRECT')
        body=r.read(2_000_001)
    if len(body)>2_000_000:raise SystemExit('NOTICE_TOO_LARGE')
    print(import_notice(target,body))
