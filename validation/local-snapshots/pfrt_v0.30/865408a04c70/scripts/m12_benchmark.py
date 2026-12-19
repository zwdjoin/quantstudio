"""Persisted synthetic scale; never described as real all-market history."""
from pathlib import Path
import os,sys,time,json,statistics,resource,platform,uuid,datetime
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'backend/src'));from m12_prepare import prepare
from pfrt.datasets.center import Center,Query
parent=Path(os.environ['PFRT_M12_RUN']);run=parent/('data-bench-'+uuid.uuid4().hex[:8]);run.mkdir();print(run,flush=True);root=R/'.m12/bench'/run.name
start=time.perf_counter();scale=prepare(root);publication=time.perf_counter()-start;c=Center(root/'data');v=scale['version'];samples={}
for name,kw in [('single_10000',dict(dataset='market_bar',instruments=['INS_SYN_00000'],limit=10001)),('multi_20000',dict(dataset='market_bar',instruments=['INS_SYN_00000','INS_SYN_00001'],limit=20001)),('financial_pit_20000',dict(dataset='facts',limit=20001)),('warm_integrity',None)]:
 times=[];count=None
 for i in range(15):
  start=time.perf_counter();rows=c.fetch(Query(version=v,as_of='2025-01-01T00:00:00Z',**kw)) if kw else c.verify(v);times.append((time.perf_counter()-start)*1000);count=len(rows) if kw else None
 samples[name]=dict(samples=15,p50_ms=statistics.median(times),p95_ms=sorted(times)[14],max_ms=max(times),rows=count,raw_ms=times)
q=Query(version=v,dataset='market_bar',instruments=['INS_SYN_00000'],as_of='2025-01-01T00:00:00Z');old=c.fetch(q)[0];revision=dict(old,revision=2,available_at='2024-01-05T00:00:00Z');start=time.perf_counter();new=c.append(v,'market_bar',[revision],'one-bar-revision');increment=time.perf_counter()-start
assert c.fetch(Query(version=new,dataset='market_bar',instruments=['INS_SYN_00000'],as_of='2025-01-01T00:00:00Z'))[0]['revision']==2
result=dict(status='PASS',scope='persisted synthetic only; two long histories and 9998 short histories',scale=scale,publication_seconds=publication,one_bar_full_snapshot_append_seconds=increment,measurements=samples,peak_rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,disk_bytes=sum(p.stat().st_size for p in root.rglob('*') if p.is_file()),environment=dict(platform=platform.platform(),python=sys.version,cpu_count=os.cpu_count()),limitations=['15 sequential samples per query, P95 nearest-rank=max for n15','Weekday-only synthetic calendar; not actual exchange trading calendar','Append still rebuilds full snapshot; no all-market ingestion/concurrency claim'])
(run/'benchmark.json').write_text(json.dumps(result,indent=2));print(json.dumps(dict(status=result['status'],publication_seconds=publication)),flush=True)
