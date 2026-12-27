"""Compare BSE mapping candidates with Raw file identifiers without promotion."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from pfrt.datasets.bse_code_mapping import parse_mapping, mapping_summary
from pfrt.datasets.day_store import manifest_at


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--authorized-local',action='store_true',required=True)
    for name in ('raw-root','mapping-html','output'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args()
    out=a.output.resolve()
    if out.is_relative_to(Path(__file__).resolve().parents[2]) or out.is_relative_to(a.raw_root.resolve()):
        raise SystemExit('PRIVATE_OUTPUT_REQUIRED')
    if out.parent.stat().st_mode & 0o077:raise SystemExit('PRIVATE_DIRECTORY_REQUIRED')
    body=a.mapping_html.read_bytes();rows=parse_mapping(body)
    _,manifest=manifest_at(a.raw_root)
    names=set(manifest['hashes'])
    result=[dict(old=r['old_code'],new=r['new_code'],
        old_file_hint='bj'+r['old_code'] in names,new_file_hint='bj'+r['new_code'] in names,
        code_effective_date=None,status='CANDIDATE') for r in rows]
    counts=dict(old_hint=sum(r['old_file_hint'] for r in result),
                new_hint=sum(r['new_file_hint'] for r in result),
                both_hints=sum(r['old_file_hint'] and r['new_file_hint'] for r in result))
    report=dict(source_sha256=hashlib.sha256(body).hexdigest(),mapping=mapping_summary(rows),
                counts=counts,rows=result,identity_verified=False)
    fd=os.open(out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w') as f:json.dump(report,f,ensure_ascii=False,indent=2)
    print(json.dumps(counts))


if __name__=='__main__':main()
