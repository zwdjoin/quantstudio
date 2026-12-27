"""Capture the BSE code mapping table without inferring code switch dates."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from datetime import datetime, timezone
from urllib.request import Request, urlopen
from pfrt.datasets.bse_code_mapping import parse_mapping, mapping_summary

SOURCE='https://www.bse.cn/service/code_mapping.html'


def save(path, data):
    try:fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    except FileExistsError:
        if path.read_bytes()!=data:raise ValueError('ARCHIVE_COLLISION')
        return
    with os.fdopen(fd,'wb') as f:f.write(data)


def capture(output):
    out=Path(output).resolve()
    if out.is_relative_to(Path(__file__).resolve().parents[2]):raise ValueError('PRIVATE_OUTPUT')
    out.mkdir(parents=True,exist_ok=True,mode=0o700)
    if out.stat().st_mode & 0o077:raise ValueError('PRIVATE_DIRECTORY')
    with urlopen(Request(SOURCE,headers={'User-Agent':'Mozilla/5.0'}),timeout=30) as r:
        if r.geturl()!=SOURCE:raise ValueError('SOURCE_REDIRECT')
        body=r.read(5_000_001)
    if len(body)>5_000_000:raise ValueError('SOURCE_SIZE')
    rows=parse_mapping(body);sha=hashlib.sha256(body).hexdigest()
    save(out/(sha+'.html'),body)
    record=dict(source=SOURCE,source_sha256=sha,retrieved_at=datetime.now(timezone.utc).isoformat(),
                published_at=None,available_at=None,status='CANDIDATE',rows=rows)
    raw=json.dumps(record,ensure_ascii=False,sort_keys=True).encode()
    save(out/(hashlib.sha256(raw).hexdigest()+'.json'),raw)
    return mapping_summary(rows)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True)
    print(json.dumps(capture(p.parse_args().output)))
