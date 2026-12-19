"""Million/ten-million integration using the exact fault-tested publisher."""
from pathlib import Path
import subprocess,sys,tempfile,time,json,datetime,shutil,statistics
import duckdb,psutil
from publication import publish,inspect,sha
R=Path(__file__).resolve().parent

def read(p,n):
 d=duckdb.connect();d.execute("set memory_limit='128MB'");d.execute('set threads=1');out=[]
 for _ in range(5):
  t=time.perf_counter();v=d.execute('select count(*),sum(value) from read_parquet(?)',[str(p)]).fetchone();out.append((time.perf_counter()-t)*1000);assert v==(n,n*(n-1)),v
 return {'pid':__import__('os').getpid(),'count_sum':v,'query_ms':out}
def experiment(n):
 assert shutil.disk_usage(R).free>24*1024**3
 with tempfile.TemporaryDirectory(dir=R/'data',prefix='integrated-') as td:
  root=Path(td);publish(root,'v1',rows=n);h=sha(root/'v1.parquet');procs=[subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),'read',str(root/'v1.parquet'),str(n)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) for _ in range(4)];acq=subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),'publish',td,str(n)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True);peak=0;readers=[];parent=psutil.Process()
  try:
   while any(p.poll() is None for p in procs+[acq]):
    rss=0
    for p in [parent]+parent.children(recursive=True):
     try:rss+=p.memory_info().rss
     except psutil.NoSuchProcess:pass
    peak=max(peak,rss);time.sleep(.01)
   for p in procs:
    out,err=p.communicate(timeout=10);assert p.returncode==0,err;readers.append(json.loads(out))
   out,err=acq.communicate(timeout=10);assert acq.returncode==0,err;actual=inspect(root);assert len(actual['manifest'])==2 and not actual['errors'];assert sha(root/'v1.parquet')==h
   disk=sum(p.stat().st_size for p in root.rglob('*') if p.is_file());assert disk<4*1024**3;times=sorted(t for x in readers for t in x['query_ms']);return {'rows':n,'status':'PASS','publisher':'publication.py same code as 12-stage fault matrix','expected_count_sum':[n,n*(n-1)],'readers':readers,'manifest':actual,'query_p50_ms':statistics.median(times),'query_p95_ms':times[int(.95*len(times))-1],'peak_sampled_process_tree_rss_bytes':peak,'disk_bytes':disk,'v1_immutable':True,'sampling':'10ms, shared pages counted, misses short peaks'}
  finally:
   for p in procs+[acq]:
    if p.poll() is None:p.kill();p.wait(timeout=5)
if __name__=='__main__':
 if len(sys.argv)>1:
  if sys.argv[1]=='read':print(json.dumps(read(Path(sys.argv[2]),int(sys.argv[3]))))
  else:publish(Path(sys.argv[2]),'v2',rows=int(sys.argv[3]))
 else:
  results=[];stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
  for n in [1000000,10000000]:
   try:results.append(experiment(n))
   except Exception as ex:
    import traceback;results.append({'rows':n,'status':'FAIL','error':repr(ex),'traceback':traceback.format_exc()})
   (R/'results'/('PROTOCOL_SCALE_'+stamp+'.json')).write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n');print(n,results[-1]['status'],flush=True)
   if results[-1]['status']!='PASS':sys.exit(1)
