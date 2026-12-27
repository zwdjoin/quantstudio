"""Capture allowlisted exchange notices into a private, immutable local archive.

The checked intervals describe announced plans, never observed trading sessions.
"""
import argparse
import hashlib
import html
import json
import os
from pathlib import Path
import re
from urllib.request import Request, urlopen

from pfrt.datasets.official_calendar import NOTICES


def extract_intervals(body, year):
    text = body.decode('utf-8')
    text = re.sub(r'<(script|style)\b[^>]*>.*?</\1>', '', text, flags=re.I | re.S)
    text = html.unescape(re.sub(r'<[^>]+>', '', text))
    text = re.sub(r'\s+', '', text)
    text = re.sub(r'[（(]星期[一二三四五六日天][）)]', '', text)
    if '一、休市安排' not in text:
        raise ValueError('NOTICE_SECTION_MISSING')
    section = text.split('一、休市安排', 1)[1].split('二、', 1)[0]
    found = re.findall(r'(\d{1,2})月(\d{1,2})日(?:至(\d{1,2})月(\d{1,2})日)?休市', section)
    return tuple((f'{int(m):02}-{int(d):02}', f'{int(m2 or m):02}-{int(d2 or d):02}')
                 for m,d,m2,d2 in found)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--output', required=True, type=Path)
    args=p.parse_args()
    out=args.output.resolve()
    repo=Path(__file__).resolve().parents[2]
    if out==repo or repo in out.parents:
        raise SystemExit('OUTPUT_MUST_BE_OUTSIDE_REPOSITORY')
    out.mkdir(parents=True, exist_ok=True, mode=0o700)
    if out.stat().st_mode & 0o077:
        raise SystemExit('OUTPUT_PERMISSIONS_TOO_BROAD')
    from datetime import datetime, timezone
    results=[]
    for notice in NOTICES:
        req=Request(notice.url,headers={'User-Agent':'Mozilla/5.0'})
        with urlopen(req,timeout=30) as response:
            if response.geturl()!=notice.url:raise ValueError('NOTICE_REDIRECT')
            body=response.read(2_000_001)
        if len(body)>2_000_000:raise ValueError('NOTICE_TOO_LARGE')
        parsed=extract_intervals(body,notice.year)
        if parsed!=notice.intervals:
            raise ValueError(f'NOTICE_INTERVAL_MISMATCH:{notice.version}:{parsed}')
        sha=hashlib.sha256(body).hexdigest()
        def save(name,content):
            path=out/name
            try:
                fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            except FileExistsError:
                if path.read_bytes()!=content:raise ValueError('ARCHIVE_COLLISION')
                return
            with os.fdopen(fd,'wb') as f:f.write(content)
        save(sha+'.html',body)
        receipt=dict(version=notice.version,source=notice.url,sha256=sha,
                     retrieved_at=datetime.now(timezone.utc).isoformat(),
                     published_date=notice.published_date,intervals=parsed,
                     status='PLAN_TRANSCRIPTION_MATCH')
        raw=json.dumps(receipt,ensure_ascii=False,sort_keys=True).encode()
        save(hashlib.sha256(raw).hexdigest()+'.json',raw)
        results.append(notice.version)
    print(json.dumps(dict(captured=results,count=len(results))))


if __name__=='__main__':
    main()
