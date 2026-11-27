import concurrent.futures,time,threading,json,urllib.error,traceback
from common import C,http,session,start_backend,stop,record
p=None;outcomes=[];errors=[];stop_event=threading.Event()
def reader():
 count=0
 try:
  while not stop_event.is_set():
   old=session()['token'];time.sleep(.03);value=http(token=old);assert value['synthetic'];count+=1
 except Exception as ex:errors.append(type(ex).__name__)
 return count
if __name__=='__main__':
 try:
  p=start_backend()
  with concurrent.futures.ThreadPoolExecutor(4) as pool:
   futures=[pool.submit(reader) for _ in range(4)]
   for _ in range(60):http('/test/control',{'auto_rotate':True});time.sleep(.02)
   stop_event.set();counts=[f.result(timeout=5) for f in futures]
  assert not errors,errors
  old=session()['token'];http('/test/control',{'auto_rotate':True});assert http(token=old)['synthetic'];time.sleep(2.2)
  try:http(token=old);raise AssertionError('automatic handoff exceeds2s')
  except urllib.error.HTTPError as ex:assert ex.code==401
  old=session()['token'];http('/session/rotate',{})
  try:http(token=old);raise AssertionError('explicit revoke accepted')
  except urllib.error.HTTPError as ex:assert ex.code==401
  http('/test/control',{'expire':True});expired=session()['token']
  try:http(token=expired);raise AssertionError('expired accepted')
  except urllib.error.HTTPError as ex:assert ex.code==401
  result={'status':'PASS','automatic_rotations':60,'concurrent_readers':4,'successful_stale_read_delay_requests':sum(counts),'per_reader':counts,'unexpected_errors':errors,'auto_overlap_max_seconds':2,'old_token_after_overlap':401,'explicit_revocation':401,'expired_session':401,'scope':'synthetic nonce handoff under deliberate30ms read/request delay; auto overlap never beyond original expiry; no security mechanism disabled'}
 except Exception as ex:result={'status':'FAIL','error':type(ex).__name__,'traceback':traceback.format_exc(),'errors':errors}
 finally:
  stop_event.set()
  if p:stop(p)
  record(C/'results/SESSION_RACE_TEST.json',result)
 print({k:v for k,v in result.items() if k!='traceback'});raise SystemExit(0 if result['status']=='PASS' else 1)
