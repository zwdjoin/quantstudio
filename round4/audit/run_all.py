from pathlib import Path
import os,sys,uuid,datetime,json,subprocess,time,traceback,secrets,socket
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT));RUN=ROOT/'round4/runs'/('M04-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8]);RUN.mkdir();env=os.environ.copy();env['PYTHONPYCACHEPREFIX']=str(RUN/'pycache');env['PFRT_M04_RUN']=str(RUN);env['PFRT_M04_TOKEN']=secrets.token_hex(32);env['PFRT_M04_DATA']=str(RUN/'data');cases=[];procs=[]
def command(id,args,cwd=ROOT,timeout=120):
 with (RUN/(id+'.log')).open('w') as out:
  try:p=subprocess.run(args,cwd=cwd,env=env,stdout=out,stderr=subprocess.STDOUT,timeout=timeout);status='PASS' if p.returncode==0 else 'FAIL';code=p.returncode
  except Exception as e:out.write(str(e));status='FAIL';code=None
 cases.append(dict(id=id,status=status,exit_code=code,log=id+'.log'));print(id,status,flush=True);return status=='PASS'
try:
 if not command('core',[sys.executable,'-m','unittest','discover','-s','round4/tests','-v']):raise RuntimeError('core gate')
 command('indicator_benchmark',[sys.executable,'-m','round4.audit.benchmark'])
 command('m03_regression',[sys.executable,'-m','unittest','discover','-s','round3/core','-v'])
 command('ui_build',['npm','run','build','--prefix','round4/ui'])
 # Fail on occupied test ports, never reuse an unrelated backend.
 for port in [8784,5184]:
  s=socket.socket();s.bind(('127.0.0.1',port));s.close()
 for id,args,cwd in [('api',[sys.executable,'-m','uvicorn','round4.api:app','--host','127.0.0.1','--port','8784'],ROOT),('vite',['node','node_modules/vite/bin/vite.js','--host','127.0.0.1','--port','5184'],ROOT/'round4/ui')]:
  f=(RUN/(id+'.log')).open('w');procs.append((subprocess.Popen(args,cwd=cwd,env=env,stdout=f,stderr=subprocess.STDOUT),f))
 time.sleep(2)
 command('api_contract',[sys.executable,str(ROOT/'round4/audit/test_api.py')])
 command('browser',['node',str(ROOT/'round4/ui/test.mjs')])
 command('native_build',[sys.executable,str(ROOT/'round4/audit/build_native.py')],timeout=600)
 if cases[-1]['status']=='PASS':command('native_run',[sys.executable,str(ROOT/'round4/audit/run_native.py')],timeout=60)
except Exception as e:cases.append(dict(id='harness',status='FAIL',error=str(e),traceback=traceback.format_exc()))
finally:
 for p,f in procs:
  if p.poll() is None:p.terminate();p.wait(timeout=10)
  f.close()
 (RUN/'result.json').write_text(json.dumps(dict(run_id=RUN.name,cases=cases,environment=dict(platform=sys.platform,python=sys.version)),indent=2))
 print(RUN)
