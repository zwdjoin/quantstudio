from pathlib import Path
import sys,os,json,time,statistics,resource,tempfile,hashlib,subprocess
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'fixtures/financial_golden'));from center_fixture import fixture
from pfrt.datasets.center import Center,Query
run=Path(sys.argv[1]);run.mkdir(parents=True,exist_ok=False)
def samples(fn,n=20):
 times=[]
 for _ in range(n):start=time.perf_counter();fn();times.append((time.perf_counter()-start)*1000)
 ordered=sorted(times);return {'samples':times,'sample_count':len(times),'p50_ms':statistics.median(times),'p95_ms':ordered[int(.95*len(times))-1]}
with tempfile.TemporaryDirectory(prefix='pfrt-center-benchmark-') as td:
 data=fixture(100,1000);c=Center(td);start=time.perf_counter();v=c.publish_request(data,'scaled');publish=time.perf_counter()-start
 q=Query(version=v,dataset='market_bar',as_of='2030-01-01T00:00:00Z',instruments=[data['instruments'][0]])
 start=time.perf_counter();first=c.fetch(q);cold=(time.perf_counter()-start)*1000;assert len(first)==1000;hashes=c.hash_reads
 single=samples(lambda:c.fetch(q));multi=samples(lambda:c.fetch(q.model_copy(update={'instruments':data['instruments'][:10]})));facts=samples(lambda:c.fetch(Query(version=v,dataset='facts',as_of='2030-01-01T00:00:00Z')))
 assert c.hash_reads==hashes,'warm reads rehashed data'
 cache_reads=c.hash_reads
 modified=dict(data['market_bar'][0],revision=2,available_at='2028-01-01T00:00:00Z',close=data['market_bar'][0]['close']);start=time.perf_counter();new=c.append(v,'market_bar',[modified],'scaled-increment');increment=time.perf_counter()-start
 disk=sum(p.stat().st_size for p in Path(td).rglob('*') if p.is_file());rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*(1 if sys.platform=='darwin' else 1024)
 result={'code_hashes':{str(p.relative_to(R)):hashlib.sha256(p.read_bytes()).hexdigest() for p in list((R/'backend/src/pfrt/datasets').glob('*.py'))+list((R/'backend/src/pfrt/master').glob('*.py'))+[Path(__file__),R/'fixtures/financial_golden/center_fixture.py']},'git_base':subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip(),'status':'PASS','scale':{'instruments':100,'days':1000,'bars':100000,'factors':100000,'financial_rows':200,'actions':1,'published_versions':2},'publish_seconds':publish,'cold_single_ms':cold,'single':single,'multi_10_instruments':multi,'financial_pit':facts,'increment_one_revision_seconds':increment,'increment_strategy':'immutable full snapshot rebuild; no claim of delta-partition optimization','integrity_cache':{'cold_hash_reads':hashes,'reads_after_60_warm_queries':cache_reads},'peak_process_rss_bytes':rss,'disk_bytes_two_versions':disk,'limits':'synthetic daily bars only, 100 instruments, 1000 weekday-shaped synthetic sessions (not real exchange holiday calendar); in-process ru_maxrss includes fixture and publication copies; no OS cold-page-cache reset; not all-market/real-provider performance','environment':{'python':sys.version,'platform':sys.platform,'cpu_count':os.cpu_count()}}
(run/'benchmark.json').write_text(json.dumps(result,indent=2));print(json.dumps({k:v for k,v in result.items() if k not in ['single','multi_10_instruments','financial_pit']}))
