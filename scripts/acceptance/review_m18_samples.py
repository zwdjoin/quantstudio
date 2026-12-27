"""Compare captured official event candidates with immutable Raw date observations."""
import argparse
from collections import Counter
from datetime import date, timedelta
import hashlib
import json
import os
from pathlib import Path
import sqlite3

from pfrt.datasets.official_event_sources import load_candidates, candidate_view
from pfrt.datasets.security_history import evaluate_security_history
from pfrt.datasets.evidence_registry import Scope
from pfrt.datasets.tdx_real import read_raw_symbol


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--raw-root',type=Path,required=True)
    p.add_argument('--candidates',type=Path,required=True)
    p.add_argument('--prior-notices',type=Path)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--authorized-local',action='store_true',required=True)
    a=p.parse_args()
    out=a.output.resolve()
    if out.is_relative_to(Path(__file__).resolve().parents[2]) or out.is_relative_to(a.raw_root.resolve()):
        raise SystemExit('PRIVATE_OUTPUT_REQUIRED')
    if out.parent.stat().st_mode & 0o077:raise SystemExit('PRIVATE_DIRECTORY_REQUIRED')
    catalog=(a.raw_root/'tdx-raw'/'catalog.sqlite').resolve()
    with sqlite3.connect(catalog.as_uri()+'?mode=ro',uri=True) as db:
        active=None
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='day_active_version'").fetchone():
            active=db.execute('SELECT version FROM day_active_version WHERE id=1').fetchone()
        version=db.execute('SELECT version FROM day_versions WHERE ? IS NULL OR version=? ORDER BY rowid DESC LIMIT 1',
                          (active[0] if active else None,active[0] if active else None)).fetchone()[0]
    scope=Scope('TDX_LOCAL','raw',version)
    records=load_candidates(a.candidates);results=[]
    for exchange,code in sorted({(r['exchange'],r['code']) for r in records}):
        symbol={'XSHG':'sh','XSHE':'sz','XBSE':'bj'}[exchange]+code
        try:rows=read_raw_symbol(a.raw_root,version,symbol)
        except ValueError as e:
            if str(e)!='TDX_SYMBOL_NOT_IN_VERSION':raise
            rows=[]
        dates={str(r['trade_date']) for r in rows}
        for event in candidate_view(records,exchange,code,'1900-01-01','9999-12-31'):
            effective=event['effective_date']
            if effective is None:continue
            d=date.fromisoformat(effective)
            start=(d-timedelta(days=5)).isoformat();end=(d+timedelta(days=5)).isoformat()
            report=evaluate_security_history(instrument=symbol,exchange=exchange,version=version,
                start=start,end=end,fields=['open','close'],price_basis='RAW',events=[],coverages=[],
                scope=scope,registry=None,sources={})
            results.append(dict(symbol=symbol,event=event,raw_file_present=bool(rows),
                raw_observation_on_date=d.strftime('%Y%m%d') in dates,
                raw_observed_in_window=sum(start.replace('-','')<=x<=end.replace('-','') for x in dates),
                identity='NOT VERIFIED',review=report))
    prior=[]
    if a.prior_notices:
        for stem,doc_ext in (('bse-action','pdf'),('sz-action','pdf'),
                             ('bse-resumption','pdf'),('sz-suspension','html')):
            receipt=json.loads((a.prior_notices/(stem+'.candidate.json')).read_text())
            fields=receipt['fields']
            document=(a.prior_notices/(stem+'.'+doc_ext)).read_bytes()
            text=(a.prior_notices/(stem+'.txt')).read_bytes()
            expected=receipt.get('pdf_sha256') or receipt.get('document_sha256')
            if (hashlib.sha256(document).hexdigest()!=expected or
                hashlib.sha256(text).hexdigest()!=receipt['text_sha256'] or
                receipt.get('status')!='CANDIDATE'):
                raise ValueError('PRIOR_NOTICE_INTEGRITY')
            symbol={'XSHG':'sh','XSHE':'sz','XBSE':'bj'}[fields['exchange']]+fields['code']
            try:rows=read_raw_symbol(a.raw_root,version,symbol)
            except ValueError as e:
                if str(e)!='TDX_SYMBOL_NOT_IN_VERSION':raise
                rows=[]
            dates={str(r['trade_date']) for r in rows}
            for key in ('record_date','ex_date','effective_date'):
                if fields.get(key):
                    prior.append(dict(symbol=symbol,date_type=key,date=fields[key],
                        raw_file_present=bool(rows),raw_observation=fields[key].replace('-','') in dates,
                        source=receipt['source'],status='CANDIDATE',available_at=None))
    report=dict(scope='CANDIDATE_DIAGNOSTIC',raw_version=version,results=results,prior_notice_checks=prior)
    fd=os.open(out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w') as f:json.dump(report,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(event_checks=len(results),files_present=len({r['symbol'] for r in results if r['raw_file_present']}),
        prior_date_checks=len(prior),status_counts=dict(Counter(r['review']['status'] for r in results)))))


if __name__=='__main__':main()
