"""Stage manually transcribed exchange notices without granting action admission.

PDF text extraction is supplied by the operator. The stored text and PDF hashes
bind the review inputs, not the authenticity or completeness of the extraction.
"""
import hashlib
import json
import os
import re
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlparse
from .model import day


def stage_notice(*, source, pdf, text, fields, output):
    host=urlparse(source)
    if host.scheme!='https' or host.hostname not in ('www.sse.com.cn','disc.static.szse.cn','www.bse.cn'):
        raise ValueError('ACTION_SOURCE')
    if not pdf.startswith(b'%PDF-') or not isinstance(text,str):
        raise ValueError('ACTION_DOCUMENT')
    required={'exchange','code','record_date','ex_date','cash_per_share','capitalization_per_share',
              'published_date','evidence_fragments'}
    if set(fields)!=required or fields['exchange'] not in ('XSHG','XSHE','XBSE') or not re.fullmatch(r'\d{6}',fields['code']):
        raise ValueError('ACTION_FIELDS')
    for k in ('record_date','ex_date','published_date'):
        if fields[k] is not None:day(fields[k])
    if not fields['record_date'] or not fields['ex_date'] or fields['record_date']>fields['ex_date']:
        raise ValueError('ACTION_DATES')
    for k in ('cash_per_share','capitalization_per_share'):
        value=fields[k]
        if value is not None and (not isinstance(value,str) or not Decimal(value).is_finite() or Decimal(value)<0):
            raise ValueError('ACTION_AMOUNT')
    clean=lambda s:re.sub(r'\s+','',s)
    fragments=fields['evidence_fragments']
    if not isinstance(fragments,list) or not fragments or any(not isinstance(f,str) or not clean(f) or clean(f) not in clean(text) for f in fragments):
        raise ValueError('ACTION_TEXT_EVIDENCE')
    sha=lambda b:hashlib.sha256(b).hexdigest()
    record=dict(status='CANDIDATE',source=source,pdf_sha256=sha(pdf),text_sha256=sha(text.encode()),
                retrieved_at=datetime.now(timezone.utc).isoformat(),published_at=None,available_at=None,
                instrument_id=None,fields=fields,admission=False)
    path=Path(output)
    if path.parent.stat().st_mode & 0o077:raise ValueError('ACTION_PRIVATE_DIRECTORY')
    raw=json.dumps(record,ensure_ascii=False,sort_keys=True,indent=2).encode()
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb') as f:f.write(raw)
    return {'status':'CANDIDATE','admission':False}
