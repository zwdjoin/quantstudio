"""Read-only real Raw diagnostics. Candidate notices do not grant verified evidence."""
import argparse
from collections import Counter
from datetime import date
import json
import os
from pathlib import Path
import sqlite3

from pfrt.datasets.evidence_registry import Scope
from pfrt.datasets.official_event_sources import load_candidates, candidate_view
from pfrt.datasets.research_scope import evaluate, ResearchSnapshots
from pfrt.datasets.tdx_real import read_raw_symbol


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--authorized-local',action='store_true',required=True)
    for k in ('raw-root','candidates','output'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--snapshot-dir',type=Path,help='Existing independent private snapshot directory')
    a=p.parse_args();out=a.output.resolve()
    if out.is_relative_to(Path(__file__).resolve().parents[2]) or out.is_relative_to(a.raw_root.resolve()):
        raise ValueError('PRIVATE_OUTPUT_REQUIRED')
    st=out.parent.stat()
    if st.st_uid!=os.getuid() or st.st_mode&0o077:raise ValueError('PRIVATE_DIRECTORY_REQUIRED')
    catalog=(a.raw_root/'tdx-raw'/'catalog.sqlite').resolve()
    with sqlite3.connect(catalog.as_uri()+'?mode=ro',uri=True) as db:
        active=db.execute('SELECT version FROM day_active_version WHERE id=1').fetchone()
        version=db.execute('SELECT version FROM day_versions WHERE ? IS NULL OR version=? ORDER BY rowid DESC LIMIT 1',
            (active[0] if active else None,active[0] if active else None)).fetchone()[0]
    scope=Scope('TDX_LOCAL','raw',version)
    notices=load_candidates(a.candidates)
    # Dates and symbols are publicly documented candidates, not verified identity claims.
    cases=[
        ('identity',['sh688605'],'2024-12-12','2024-12-20',[],False),
        ('actions',['sz000001'],'2026-06-11','2026-06-15',['actions'],False),
        ('suspension',['sz300630'],'2025-01-06','2025-01-10',['suspensions'],False),
        ('pit',['bj920357'],'2026-05-18','2026-05-22',[],True),
        ('delisted',['sh600200'],'2025-12-22','2025-12-31',['actions'],False),
        ('index_etf',['sh000888','sz159037'],'2026-06-11','2026-06-15',[],False),
        ('multiple',['sz001914','sz000001','sh600000'],'2025-01-01','2025-01-10',
         ['actions','suspensions','availability'],True),
    ]
    reports=[]
    snapshots=ResearchSnapshots(a.snapshot_dir) if a.snapshot_dir else None
    if snapshots and any(snapshots.root.is_relative_to(p) or p.is_relative_to(snapshots.root)
                         for p in (a.raw_root.resolve(),a.candidates.resolve(),
                                   Path(__file__).resolve().parents[2])):
        raise ValueError('SNAPSHOT_DIRECTORY_OVERLAP')
    for label,symbols,start,end,required,pit in cases:
        from datetime import timedelta
        until=(date.fromisoformat(end)+timedelta(days=1)).isoformat()
        definition=dict(universe=dict(kind='CUSTOM',members=[dict(symbol=s,**{'from':start,'until':until}) for s in symbols]),
            start=start,end=end,markets=['XSHG','XSHE','XBSE'],security_types=['EQUITY','ETF','INDEX','FUND','OTHER'],
            frequency='DAY',fields=['open','high','low','close'],price_basis='RAW',pit=pit,
            data_version=version,dependencies=dict(mode='ANALYSIS',required=required,optional=[],conditional={}))
        observed={}
        for s in symbols:
            try:rows=read_raw_symbol(a.raw_root,version,s)
            except ValueError as e:
                if str(e)!='TDX_SYMBOL_NOT_IN_VERSION':raise
                rows=[]
            dates=[str(r['trade_date']) for r in rows if start.replace('-','')<=str(r['trade_date'])<=end.replace('-','')]
            observed[s+'|'+start+'|'+end]=dict(records_in_range=len(dates),first=min(dates) if dates else None,
                last=max(dates) if dates else None,completeness='NOT VERIFIED')
        report=evaluate(definition,scope=scope,observed=observed)
        candidate_counts={}
        for s in symbols:
            exchange={'sh':'XSHG','sz':'XSHE','bj':'XBSE'}[s[:2]]
            candidate_counts[s]=len(candidate_view(notices,exchange,s[2:],start,end))
        snapshot=snapshots.put(report)["snapshot_id"] if snapshots else None
        reports.append(dict(case=label,report=report,candidate_counts=candidate_counts,snapshot_id=snapshot))
    body=dict(scope='REAL_RAW_DIAGNOSTIC',authorization='UNKNOWN',signed_evidence='NOT VERIFIED',reports=reports)
    fd=os.open(out,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'w') as f:json.dump(body,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(cases=len(reports),statuses=dict(Counter(r['report']['status'] for r in reports)),
        gaps=dict(Counter(g['dependency']+':'+g['reason'] for r in reports for g in r['report']['gaps'])))))


if __name__=='__main__':main()
