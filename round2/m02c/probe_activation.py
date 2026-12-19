import time,json
from common import C,start_backend,launch,stop,record,http
from activation import activate
p=None;n=None
try:
 p=start_backend();n=launch(C/'install/v3/PFRT Round2 POC.app',background=True);record(C/'results/ACTIVATION_PROBE_PIDS.json',{'backend_pid':p.pid,'native_pid':n.pid});result=activate(n.pid);time.sleep(1);events=http('/events');result['last_visibility']=events[-1].get('visibility') if events else None;record(C/'results/ACTIVATION_PROBE.json',result);print(result)
finally:
 if n:stop(n)
 if p:stop(p)
