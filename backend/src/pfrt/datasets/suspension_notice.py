"""Stage point-in-time suspension notices; never infer a resumption date."""
import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
from .model import day


def stage_suspension(*, source, document, text, fields, output):
    url=urlparse(source)
    if url.scheme!='https' or url.hostname not in ('www.sse.com.cn','www.szse.cn','www.bse.cn'):
        raise ValueError('SUSPENSION_SOURCE')
    if not document or not isinstance(text,str):
        raise ValueError('SUSPENSION_DOCUMENT')
    if set(fields)!={'exchange','code','state','effective_date','reason','evidence_fragments'}:
        raise ValueError('SUSPENSION_FIELDS')
    if (fields['exchange'] not in ('XSHG','XSHE','XBSE') or not re.fullmatch(r'\d{6}',fields['code'])
            or fields['state'] not in ('SUSPENDED','RESUMED')):
        raise ValueError('SUSPENSION_FIELDS')
    day(fields['effective_date'])
    clean=lambda s:re.sub(r'\s+','',s)
    fragments=fields['evidence_fragments']
    if (not isinstance(fragments,list) or not fragments or any(not isinstance(f,str) or
            not clean(f) or clean(f) not in clean(text) for f in fragments)):
        raise ValueError('SUSPENSION_TEXT_EVIDENCE')
    sha=lambda b:hashlib.sha256(b).hexdigest()
    result=dict(status='CANDIDATE',source=source,document_sha256=sha(document),
        text_sha256=sha(text.encode()),retrieved_at=datetime.now(timezone.utc).isoformat(),
        available_at=None,instrument_id=None,fields=fields,admission=False)
    output=Path(output)
    if output.parent.stat().st_mode & 0o077:raise ValueError('SUSPENSION_PRIVATE_DIRECTORY')
    fd=os.open(output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w') as f:json.dump(result,f,ensure_ascii=False,sort_keys=True,indent=2)
    return {'status':'CANDIDATE','admission':False}
