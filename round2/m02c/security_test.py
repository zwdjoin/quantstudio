import os,stat,json,asyncio,secrets,subprocess,time,hashlib,traceback
from pathlib import Path
import websockets
from common import C,D,PY,LIVE,session,http,start_backend,launch,wait_native,stop,record,app_exe
from redaction import redact
CASES=[];TOKENS=[]
def add(id,fn):
 try:CASES.append({'id':id,'status':'PASS','actual':fn()})
 except Exception as ex:CASES.append({'id':id,'status':'FAIL','error':type(ex).__name__,'traceback':traceback.format_exc()})
 record(C/'results/SECURITY.json',{'cases':CASES})
def code(fn,expected):
 try:fn();raise AssertionError('unexpected access')
 except __import__('urllib.error',fromlist=['HTTPError']).HTTPError as ex:assert ex.code==expected,(ex.code,expected)
 return expected
async def ws(token,origin=None):
 async with websockets.connect('ws://127.0.0.1:8766/api/v1/ws',subprotocols=['pfrt',token],origin=origin) as w:return json.loads(await w.recv())
def permissions():
 p=LIVE/'session.json';s=session();TOKENS.append(s['token']);assert stat.S_IMODE(p.stat().st_mode)==0o600 and stat.S_IMODE(LIVE.stat().st_mode)==0o700;assert len(s['token'])>=40 and s['token']!='synthetic-only';return {'file_mode':'0600','directory_mode':'0700','random_session':True,'expires_in_seconds':round(s['expires_at']-time.time(),1)}
def auth_negative():
 return {'missing':code(lambda:http(token='',headers={'Authorization':''}),401),'wrong':code(lambda:http(token='invalid-'+secrets.token_hex(8)),401),'host':code(lambda:http(headers={'Host':'evil.invalid'}),403),'origin':code(lambda:http(headers={'Origin':'https://evil.invalid'}),403),'simple_form':code(lambda:http('/session/rotate',{},headers={'Content-Type':'application/x-www-form-urlencoded'}),415),'oversized_json':code(lambda:http('/client-event',{'padding':'x'*20000}),413)}
def rotate_expire():
 old=session()['token'];TOKENS.append(old);http('/session/rotate',{});new=session()['token'];TOKENS.append(new);assert old!=new;code(lambda:http(token=old),401);assert http(token=new)['synthetic']
 http('/test/control',{'expire':True});code(lambda:http(token=new),401)
 deadline=time.monotonic()+3
 while session()['token']==new and time.monotonic()<deadline:time.sleep(.1)
 renewed=session()['token'];TOKENS.append(renewed);assert renewed!=new and http()['synthetic'];return {'revoked_token':401,'expired_token':401,'auto_renewed':True}
def websocket_auth():
 token=session()['token'];TOKENS.append(token);assert asyncio.run(ws(token))['sequence']==0
 for tok,origin in [('wrong',None),(token,'https://evil.invalid')]:
  try:asyncio.run(ws(tok,origin));raise AssertionError('unauthorized websocket')
  except websockets.exceptions.InvalidStatus as ex:assert ex.response.status_code==403
 return {'valid_stream':True,'bad_token':403,'bad_origin':403}
def paths():
 root=LIVE/'files';root.mkdir(exist_ok=True);(root/'ok.txt').write_text('synthetic allowed');outside=LIVE/'forbidden.txt';outside.write_text('synthetic forbidden');link=root/'outside-link'
 if not link.exists():link.symlink_to(outside)
 assert http('/files/ok.txt')['text']=='synthetic allowed';code(lambda:http('/files/%2e%2e/forbidden.txt'),403);code(lambda:http('/files/outside-link'),403);return {'normal':200,'traversal':403,'symlink':403}
def redaction():
 marker='fixture-'+secrets.token_hex(16)
 for text in ['Authorization: Bearer '+marker,'{"api_key":"'+marker+'"}','https://fixture.invalid/?token='+marker,'password='+marker]:assert marker not in redact(text),text
 assert 'synthetic-only' not in ''.join(p.read_text() for p in (C/'dist').rglob('*.js'))
 return {'header_json_query_password_samples':4,'static_fixture_token_absent_from_frontend':True}
def log_git():
 logs='\n'.join(p.read_text(errors='replace') for p in (C/'results').glob('*.log'))
 assert all(t not in logs for t in TOKENS)
 for p in ['round2/m02c/runtime/live/session.json','round2/m02c/install/v1-fixed/PFRT Round2 POC.app/Contents/MacOS/pfrt-poc-shell']:
  q=subprocess.run(['git','check-ignore',p],cwd=C.parent.parent,capture_output=True,text=True);assert q.returncode==0,p
 return {'known_runtime_tokens_absent_from_logs':len(set(TOKENS)),'credential_and_install_paths_ignored':True,'scope':'known-token scan plus explicit redaction samples, not a proof of arbitrary-secret detection'}
def native_ipc():
 pfile=LIVE/'session.json';pfile.chmod(0o644);app=C/'install/v3/PFRT Round2 POC.app';native=None
 try:
  native=launch(app);time.sleep(2);assert not [x for x in http('/events') if x.get('native') and x.get('kind')=='connected'];pfile.chmod(0o600);event=wait_native();assert native.is_running()
  env=os.environ.copy();env['PFRT_RUNTIME_DIR']=str(LIVE);q=subprocess.run([str(app_exe(app))],env=env,capture_output=True,text=True,timeout=10);assert q.returncode==73;assert native.is_running()
  start_lines=(LIVE/'window-events.jsonl').read_text().count('\n') if (LIVE/'window-events.jsonl').exists() else 0;http('/test/control',{'close':True});deadline=time.monotonic()+8
  while time.monotonic()<deadline:
   count=(LIVE/'window-events.jsonl').read_text().count('\n') if (LIVE/'window-events.jsonl').exists() else 0
   if count>start_lines:break
   time.sleep(.1)
  assert count>start_lines;http('/test/control',{'close':False});assert http()['synthetic'];return {'world_readable_session_denied':True,'permission_restored_connected':True,'forced_duplicate_exit':q.returncode,'original_native_pid':native.pid,'window_destroyed_audit':True,'backend_alive':True}
 finally:
  pfile.chmod(0o600)
  if native:stop(native)
if __name__=='__main__':
 backend=None
 try:
  backend=start_backend();add('random_session_permissions',permissions);add('http_auth_origin_body',auth_negative);add('session_revocation_expiry',rotate_expire);add('websocket_auth_origin',websocket_auth);add('file_traversal_symlink',paths);add('redaction_and_static_token',redaction);add('native_ipc_permission_singleinstance_close',native_ipc);add('known_token_logs_git_exclusion',log_git)
 finally:
  if backend:stop(backend)
 print([(c['id'],c['status']) for c in CASES]);raise SystemExit(1 if any(c['status']=='FAIL' for c in CASES) else 0)
