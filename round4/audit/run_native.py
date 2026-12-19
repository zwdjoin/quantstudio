from pathlib import Path
import os,subprocess,json,time,psutil,platform
root=Path(__file__).resolve().parents[2];run=Path(os.environ['PFRT_M04_RUN']);env=os.environ.copy();output=run/'native_metrics.json';env['PFRT_M04_METRICS']=str(output)
p=subprocess.Popen([str(root/'round4/native-target/release/pfrt-poc-shell')],env=env);samples=[]
try:
 process=psutil.Process(p.pid);process.cpu_percent();start=time.monotonic()
 while time.monotonic()-start<35 and p.poll() is None:
  time.sleep(.5);samples.append(dict(elapsed=time.monotonic()-start,cpu_percent=process.cpu_percent(),rss=process.memory_info().rss))
  if output.exists():break
 assert output.exists(),'no telemetry from this run'
 actual=json.loads(output.read_text());assert actual['rows']==10000 and actual['fields']==31 and len(actual['samples'])>=10,actual
 (run/'native_resources.json').write_text(json.dumps(dict(environment=platform.platform(),cpu_count=psutil.cpu_count(),memory_bytes=psutil.virtual_memory().total,samples=samples,peak_rss=max(s['rss'] for s in samples),scope='owned native process; CPU percent per 0.5s; RSS excludes separate WebKit child processes'),indent=2))
finally:
 if p.poll() is None:p.terminate();p.wait(timeout=10)
