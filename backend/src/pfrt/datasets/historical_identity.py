"""Private, append-only observations from exchange notices, not full identities.

An observation on a notice's effective date does not establish an identity
interval, instrument type, listing date, or historical availability.
"""
import hashlib
import html
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from .model import day

SOURCE = 'https://www.szse.cn/disclosure/notice/general/t20100621_500464.html'
EFFECTIVE = '2010-07-01'


def parse_notice(body):
    text=body.decode('utf-8')
    plain=html.unescape(re.sub(r'<[^>]+>','',text))
    if '本所于2010年7月1日起调整融资融券标的证券名单' not in plain:
        raise ValueError('IDENTITY_NOTICE_SCOPE')
    tables=re.findall(r'<table\b.*?</table>',text,re.I|re.S)
    found=[]
    for table in tables:
        rows=[]
        for row in re.findall(r'<tr\b.*?</tr>',table,re.I|re.S):
            cells=[re.sub(r'\s+','',html.unescape(re.sub(r'<[^>]+>','',x)))
                   for x in re.findall(r'<t[dh]\b[^>]*>(.*?)</t[dh]>',row,re.I|re.S)]
            rows.append(cells)
        if not rows or rows[0][:2]!=['证券代码','证券简称']:continue
        for cells in rows[1:]:
            if len(cells)!=6 or not re.fullmatch(r'\d{6}',cells[0]) or not cells[1]:
                raise ValueError('IDENTITY_NOTICE_ROW')
            rowspec=(cells[0],cells[1])
            found.append(rowspec)
    if not found or len({c for c,_ in found})!=len(found):
        raise ValueError('IDENTITY_NOTICE_DUPLICATE_OR_EMPTY')
    return tuple(found)


def import_notice(path, body, *, retrieved_at=None):
    """Write a new source revision; identical content is idempotent."""
    rows=parse_notice(body)
    sha=hashlib.sha256(body).hexdigest()
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    import os
    if path.parent.stat().st_mode & 0o077:raise ValueError('IDENTITY_STORE_PERMISSIONS')
    try:
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        os.close(fd)
    except FileExistsError:
        if path.stat().st_mode & 0o077:raise ValueError('IDENTITY_STORE_PERMISSIONS')
    with sqlite3.connect(path) as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS notices (sha TEXT PRIMARY KEY, source TEXT NOT NULL,
          retrieved_at TEXT NOT NULL, body BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS observations (sha TEXT NOT NULL, exchange TEXT NOT NULL,
          code TEXT NOT NULL, name TEXT NOT NULL, on_date TEXT NOT NULL,
          PRIMARY KEY(sha,exchange,code,on_date));
        CREATE INDEX IF NOT EXISTS observation_lookup ON observations(exchange,code,on_date);
        """)
        db.execute('INSERT OR IGNORE INTO notices VALUES (?,?,?,?)',
            (sha,SOURCE,retrieved_at or datetime.now(timezone.utc).isoformat(),body))
        db.executemany('INSERT OR IGNORE INTO observations VALUES (?,?,?,?,?)',
            ((sha,'XSHE',code,name,EFFECTIVE) for code,name in rows))
    return {'observations':len(rows),'effective_date':EFFECTIVE,'status':'POINT_OBSERVATION'}


def query_observations(path, exchange, code, on):
    day(on)
    if exchange not in ('XSHG','XSHE','XBSE') or not re.fullmatch(r'\d{6}',code):
        raise ValueError('IDENTITY_QUERY')
    from urllib.parse import quote
    uri='file:'+quote(str(Path(path).resolve()))+'?mode=ro'
    with sqlite3.connect(uri,uri=True) as db:
        rows=db.execute("""SELECT o.name,n.source,n.retrieved_at FROM observations o
          JOIN notices n ON n.sha=o.sha WHERE o.exchange=? AND o.code=? AND o.on_date=?
          ORDER BY n.retrieved_at""",(exchange,code,on)).fetchall()
    names={r[0] for r in rows}
    return {'exchange':exchange,'code':code,'date':on,
            'status':'CONFLICT' if len(names)>1 else 'POINT_OBSERVATION' if rows else 'UNKNOWN',
            'observations':[dict(name=n,source=s,retrieved_at=t) for n,s,t in rows],
            'instrument_type':'UNKNOWN','identity_interval':'UNKNOWN'}
