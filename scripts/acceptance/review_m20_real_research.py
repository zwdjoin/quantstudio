"""Local read-only RAW diagnostics and explicit blocked execution acceptance."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import sqlite3

from pfrt.datasets.evidence_registry import Scope
from pfrt.datasets.research_execution import execute_research
from pfrt.datasets.research_scope import ResearchSnapshots, evaluate
from pfrt.datasets.tdx_real import read_raw_symbol


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--authorized-local",action="store_true",required=True)
    p.add_argument("--raw-root",type=Path,required=True)
    p.add_argument("--private-dir",type=Path,required=True)
    a=p.parse_args()
    root=a.private_dir.resolve()
    repo=Path(__file__).resolve().parents[2]
    if root.is_relative_to(repo) or root.is_relative_to(a.raw_root.resolve()):
        raise ValueError("PRIVATE_OUTPUT_REQUIRED")
    st=root.stat()
    if st.st_uid!=os.getuid() or st.st_mode&0o077:
        raise ValueError("PRIVATE_DIRECTORY_REQUIRED")
    db=(a.raw_root/"tdx-raw"/"catalog.sqlite").resolve()
    with sqlite3.connect(db.as_uri()+"?mode=ro",uri=True) as conn:
        row=conn.execute("SELECT version FROM day_active_version WHERE id=1").fetchone()
        version=conn.execute("SELECT version FROM day_versions WHERE ? IS NULL OR version=? ORDER BY rowid DESC LIMIT 1",
            (row[0] if row else None,row[0] if row else None)).fetchone()[0]
    scope=Scope("TDX_LOCAL","raw",version)
    directory=root/"snapshots"
    directory.mkdir(mode=0o700,exist_ok=True)
    snapshots=ResearchSnapshots(directory)
    cases=[("sh600000","2025-01-02","2025-01-10","2025-01-11"),
           ("sz000001","2025-01-02","2025-01-10","2025-01-11"),
           ("bj920357","2026-05-18","2026-05-22","2026-05-23")]
    results=[]
    for symbol,start,end,until in cases:
        try:rows=read_raw_symbol(a.raw_root,version,symbol)
        except ValueError as e:
            if str(e)!="TDX_SYMBOL_NOT_IN_VERSION":raise
            rows=[]
        dates=[str(r["trade_date"]) for r in rows if start.replace("-","")<=str(r["trade_date"])<=end.replace("-","")]
        definition=dict(universe=dict(kind="CUSTOM",members=[{"symbol":symbol,"from":start,"until":until}]),
            start=start,end=end,markets=[{"sh":"XSHG","sz":"XSHE","bj":"XBSE"}[symbol[:2]]],
            security_types=["EQUITY"],frequency="DAY",fields=["open","high","low","close"],
            price_basis="RAW",pit=True,decision_time="16:00:00",data_version=version,
            dependencies=dict(mode="BACKTEST",required=["actions"],optional=[],conditional={}))
        observed={symbol+"|"+start+"|"+end:dict(records_in_range=len(dates),
            first=min(dates) if dates else None,last=max(dates) if dates else None,completeness="NOT VERIFIED")}
        report=evaluate(definition,scope=scope,observed=observed)
        snapshot=snapshots.put(report)
        execution=execute_research(snapshot=snapshot,run_id="unavailable",parameters=None,
            store=None,registry=None,sources=None,catalog=None)
        results.append(dict(symbol=symbol,report=report,execution=execution))
    body=dict(classification="REAL_RAW_DIAGNOSTIC_NO_AUTHORIZATION",results=results)
    fd=os.open(root/"m20-real-research-01.json",os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"w") as f:json.dump(body,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(cases=len(results),scope_status=dict(Counter(r["report"]["status"] for r in results)),
        execution_status=dict(Counter(r["execution"]["status"] for r in results)),
        gaps=dict(Counter(g["dependency"] for r in results for g in r["report"]["gaps"])))))


if __name__=="__main__":main()
