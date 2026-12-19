"""Actual native review-feature process monitor; records family and newly spawned WebKit helpers."""
from pathlib import Path
import os,subprocess,time,json,datetime,uuid,platform,sys
from m12_fingerprint import fingerprint,digest
R=Path(__file__).resolve().parents[1];start_fingerprint=fingerprint();parent=Path(os.environ['PFRT_M12_RUN']);run=parent/('native-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:6]);run.mkdir();print(run,flush=True)
def processes():
 rows={}
 for line in subprocess.check_output(['ps','-axo','pid=,ppid=,%cpu=,rss=,comm='],text=True).splitlines():
  parts=line.strip().split(None,4)
  if len(parts)==5:
   pid,ppid,cpu,rss,name=parts;rows[int(pid)]=dict(pid=int(pid),ppid=int(ppid),cpu_percent=float(cpu),rss_kib=int(rss),name=name)
 return rows
baseline=set(processes());env=os.environ.copy();env['PFRT_M12_NATIVE_CAPTURE']=str(run.resolve());env['PFRT_NATIVE_TOKEN']=json.loads((R/'.m12/session.json').read_text())['native'];log=(run/'native.log').open('w');p=subprocess.Popen([str(R/'.m12/PFRT M12 Review.app/Contents/MacOS/pfrt-mvp-shell')],cwd=R,env=env,stdout=log,stderr=subprocess.STDOUT);(R/'.m12/native-pid.txt').write_text(str(p.pid));samples=[]
try:
 for i in range(80):
  table=processes();family={p.pid};changed=True
  while changed:
   new={pid for pid,v in table.items() if v['ppid'] in family};changed=bool(new-family);family|=new
  helpers={pid for pid,v in table.items() if pid not in baseline and 'WebKit' in v['name']}
  selected=[dict(v,attribution='descendant' if pid in family else 'new-WebKit-temporal') for pid,v in table.items() if pid in family|helpers]
  samples.append(dict(second=i,processes=selected,cpu_percent=sum(v['cpu_percent'] for v in selected),rss_kib=sum(v['rss_kib'] for v in selected)))
  if p.poll() is not None:break
  log.flush()
  if i>=29 and 'M12_OBSERVATION:' in (run/'native.log').read_text():break
  time.sleep(1)
 log.flush();
 if (run/'native-snapshot.tiff').exists():subprocess.run(['sips','-s','format','png',str(run/'native-snapshot.tiff'),'--out',str(run/'native.png')],stdout=subprocess.DEVNULL,check=True)
 text=(run/'native.log').read_text();events=[json.loads(line.split('M12_OBSERVATION:',1)[1]) for line in text.splitlines() if 'M12_OBSERVATION:' in line];report=dict(source_fingerprint=start_fingerprint,source_unchanged=start_fingerprint==fingerprint(),binary_sha256=digest(R/'.m12/PFRT M12 Review.app/Contents/MacOS/pfrt-mvp-shell'),pid=p.pid,alive=p.poll() is None,environment=platform.platform(),machine=platform.machine(),cpu_count=os.cpu_count(),samples=samples,sample_count=len(samples),observation=events[-1] if events else None,resource_attribution='All descendants plus newly appearing WebKit processes; temporally attributed non-child XPC helpers are not proven exclusive. ps %CPU is OS reported decayed CPU, not interval CPU.',status=events[-1]['status'] if events else 'NOT_RUN');(run/'native.json').write_text(json.dumps(report,indent=2));(R/'.m12/latest-native.txt').write_text(str(run));print(json.dumps(dict(status=report['status'],sample_count=len(samples),pid=p.pid)),flush=True)
 # Keep native window available for independent screenshot only when asked by runtime flag.
 if os.environ.get('PFRT_M12_KEEP_NATIVE')=='1':sys.exit(0)
finally:
 log.close()
 if os.environ.get('PFRT_M12_KEEP_NATIVE')!='1' and p.poll() is None:p.terminate();p.wait(timeout=10)
