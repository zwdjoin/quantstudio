"""Read-only diagnostic: compare Raw dates to annual exchange plans.

The file venue is a hint only; this is not identity or suspension verification.
"""
import argparse
import json
import os
from collections import Counter
from pathlib import Path
from pfrt.datasets.day_store import manifest_at
from pfrt.datasets.tdx_real import read_raw_symbol
from pfrt.datasets.official_calendar import get_notice, compare_observations


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--raw-root',required=True,type=Path)
    p.add_argument('--symbols',required=True,nargs='+')
    p.add_argument('--output',required=True,type=Path)
    p.add_argument('--authorized-local',required=True,action='store_true')
    a=p.parse_args()
    output=a.output.resolve()
    repo=Path(__file__).resolve().parents[2]
    if output.is_relative_to(repo) or output.is_relative_to(a.raw_root.resolve()):
        raise SystemExit('PRIVATE_OUTPUT_REQUIRED')
    if output.parent.stat().st_mode & 0o077:raise SystemExit('PRIVATE_DIRECTORY_REQUIRED')
    import sqlite3
    catalog=(a.raw_root/'tdx-raw'/'catalog.sqlite').resolve()
    with sqlite3.connect(catalog.as_uri()+'?mode=ro',uri=True) as db:
        active=None
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='day_active_version'").fetchone():
            active=db.execute('SELECT version FROM day_active_version WHERE id=1').fetchone()
        row=db.execute('SELECT version FROM day_versions WHERE ? IS NULL OR version=? ORDER BY rowid DESC LIMIT 1',
                       (active[0] if active else None,active[0] if active else None)).fetchone()
    if not row:raise SystemExit('RAW_VERSION_NOT_FOUND')
    version=row[0]
    manifest_at(a.raw_root,version)
    results=[]
    for symbol in a.symbols:
        try:rows=read_raw_symbol(a.raw_root,version,symbol)
        except ValueError as exc:
            if str(exc)!='TDX_SYMBOL_NOT_IN_VERSION':raise
            results.append(dict(symbol=symbol,status='NOT_IN_RAW',counts={},detail=[]))
            continue
        exchange={'sh':'XSHG','sz':'XSHE','bj':'XBSE'}[symbol[:2]]
        from datetime import datetime
        dates=set()
        invalid=0
        for r in rows:
            try:dates.add(datetime.strptime(str(r['trade_date']), '%Y%m%d').date().isoformat())
            except ValueError:invalid+=1
        for year in (2025,2026):
            notice=get_notice(exchange,year)
            observed={d for d in dates if d.startswith(str(year))}
            if not observed:continue
            # Restrict to observed span; file end is not a market watermark.
            detail=compare_observations(notice,min(observed),max(observed),observed)
            results.append(dict(symbol=symbol,year=year,venue_hint=exchange,invalid_dates=invalid,
                identity='NOT_VERIFIED',counts=dict(Counter(x['outcome'] for x in detail)),detail=detail))
    report=dict(raw_version=version,scope='PLAN_DIAGNOSTIC_ONLY',results=results)
    fd=os.open(output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w') as f:json.dump(report,f,ensure_ascii=False)
    print(json.dumps(dict(samples=len(results),counts=dict(sum((Counter(r['counts']) for r in results),Counter())))))


if __name__=='__main__':main()
