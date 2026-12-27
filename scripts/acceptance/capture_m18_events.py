"""Capture official HTML notices and candidate transcriptions in private storage."""
import argparse
import hashlib
import html
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import re
from urllib.request import Request, urlopen
from urllib.error import URLError
import time
from pfrt.datasets.official_event_sources import SOURCES


def notice_text(body):
    text=body.decode('utf-8')
    text=re.sub(r'<(script|style)\b[^>]*>.*?</\1>', '', text, flags=re.I|re.S)
    return re.sub(r'\s+','',html.unescape(re.sub(r'<[^>]+>','',text)))


def save_new(path, data):
    try:fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    except FileExistsError:
        if path.read_bytes()!=data:raise ValueError('ARCHIVE_COLLISION')
        return
    with os.fdopen(fd,'wb') as f:f.write(data)


def capture(out):
    out=Path(out).resolve()
    if out.is_relative_to(Path(__file__).resolve().parents[2]):raise ValueError('PRIVATE_OUTPUT')
    out.mkdir(parents=True,exist_ok=True,mode=0o700)
    if out.stat().st_mode & 0o077:raise ValueError('PRIVATE_DIRECTORY')
    summary=[]
    for source in SOURCES:
        for attempt in range(3):
            try:
                with urlopen(Request(source['url'],headers={'User-Agent':'Mozilla/5.0'}),timeout=30) as r:
                    if r.geturl()!=source['url']:raise ValueError('SOURCE_REDIRECT')
                    body=r.read(2_000_001)
                break
            except (URLError, TimeoutError):
                if attempt==2:body=None
                else:time.sleep(attempt+1)
        if body is None:
            summary.append(dict(source=source['id'],status='FETCH_FAILED'));continue
        if len(body)>2_000_000:raise ValueError('SOURCE_SIZE')
        text=notice_text(body)
        for event in source['events']:
            if any(re.sub(r'\s+','',f) not in text for f in event['fragments']):
                raise ValueError('SOURCE_TEXT_MISMATCH:'+source['id'])
        sha=hashlib.sha256(body).hexdigest()
        save_new(out/(sha+'.html'),body)
        receipt=dict(source_id=source['id'],source_url=source['url'],source_sha256=sha,
            exchange=source['exchange'],code=source['code'],events=source['events'],
            retrieved_at=datetime.now(timezone.utc).isoformat(),published_at=None,
            available_at=None,received_at=None,verification_status='CANDIDATE')
        raw=json.dumps(receipt,ensure_ascii=False,sort_keys=True).encode()
        save_new(out/(hashlib.sha256(raw).hexdigest()+'.json'),raw)
        summary.append(dict(source=source['id'],events=len(source['events'])))
    return summary


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--output',type=Path,required=True)
    print(json.dumps(capture(p.parse_args().output),ensure_ascii=False))
