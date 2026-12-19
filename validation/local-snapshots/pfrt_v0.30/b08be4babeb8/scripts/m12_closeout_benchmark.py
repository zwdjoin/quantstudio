"""Comparable old Python/full-read and new DuckDB aggregation, separate processes for RSS."""
from pathlib import Path
import json,sys,subprocess,os,time,resource,statistics,hashlib
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'backend/src'))
from pfrt.datasets.center import Center,Query
from pfrt.market.quotes import aggregate_quotes
from m12_fingerprint import fingerprint
prepared=json.loads((R/'.m12/prepared.json').read_text())
def measure(mode):
 c=Center(Path(prepared['root'])/'data');times=[];answer=None
 for i in range(15):
  start=time.perf_counter()
  if mode=='baseline':
   history=c.fetch(Query(version=prepared['version'],dataset='market_bar',as_of='2025-01-01T00:00:00Z',limit=1000000));counts={};quotes={}
   for row in history:
    ident=row['instrument_id'];counts[ident]=counts.get(ident,0)+1
    if ident not in quotes or row['trade_date']>quotes[ident]['trade_date']:quotes[ident]=row
   rows=[dict(instrument_id=k,**{key:q[key] for key in ['close','volume','turnover','trade_date','status']},history_count=counts[k]) for k,q in sorted(quotes.items())]
  else:rows=aggregate_quotes(c,prepared['version'],'2025-01-01T00:00:00Z')
  times.append((time.perf_counter()-start)*1000);answer=hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()
 return dict(mode=mode,rows=len(rows),history_rows=sum(r['history_count'] for r in rows),answer_sha256=answer,samples_ms=times,p50_ms=statistics.median(times),p95_ms=sorted(times)[14],peak_rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
if len(sys.argv)>1:print(json.dumps(measure(sys.argv[1])))
else:
 run=Path(os.environ['PFRT_M12_RUN']);results={}
 for mode in ['baseline','optimized']:
  p=subprocess.run([sys.executable,__file__,mode],cwd=R,capture_output=True,text=True);(run/(mode+'-aggregate.log')).write_text(p.stdout+p.stderr);p.check_returncode();results[mode]=json.loads(p.stdout)
 assert results['baseline']['answer_sha256']==results['optimized']['answer_sha256'];report=dict(status='PASS',source_fingerprint=fingerprint(),same_input=prepared,aggregation=results,scope='same persisted synthetic version, 15 sequential samples per isolated process; not full-market ingestion');(run/'aggregation-benchmark.json').write_text(json.dumps(report,indent=2));print(json.dumps({k:{a:v[a] for a in ['p50_ms','p95_ms','peak_rss_bytes']} for k,v in results.items()}))
