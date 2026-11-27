"""Coordinator-owned checkpoint/cancel/restart prototype; no untrusted scripts."""
import sys,subprocess,sqlite3,json,time,select,tempfile,traceback
from pathlib import Path
from common import C,record

def worker(start):
 for i in range(start,20):print(i,flush=True);time.sleep(.03)
if __name__=='__main__':
 if len(sys.argv)>1:worker(int(sys.argv[1]));raise SystemExit(0)
 with tempfile.TemporaryDirectory(prefix='job-',dir=C/'data') as td:
  c=sqlite3.connect(str(Path(td)/'jobs.sqlite'));c.executescript('create table job(id text primary key,status text,checkpoint int);create table effect(job text,seq int,primary key(job,seq));');c.execute('insert into job values(?,?,?)',('synthetic','running',0));c.commit();p=subprocess.Popen([sys.executable,'-B',__file__,'0'],stdout=subprocess.PIPE,text=True);seen=[]
  try:
   for _ in range(5):
    assert select.select([p.stdout],[],[],5)[0];seq=int(p.stdout.readline());seen.append(seq);c.execute('insert into effect values(?,?)',('synthetic',seq));c.execute('update job set checkpoint=?',(seq+1,));c.commit()
   p.terminate();code=p.wait(timeout=5);c.execute("update job set status='cancelled'");c.commit();checkpoint=c.execute('select checkpoint from job').fetchone()[0];assert checkpoint==5
   # Resume replay intentionally overlaps the last checkpoint; coordinator deduplicates effects.
   c.execute("update job set status='running'");c.commit();q=subprocess.run([sys.executable,'-B',__file__,str(checkpoint-1)],capture_output=True,text=True,timeout=5);assert q.returncode==0
   for item in q.stdout.splitlines():c.execute('insert or ignore into effect values(?,?)',('synthetic',int(item)))
   c.execute("update job set status='succeeded',checkpoint=20");c.commit();values=[x[0] for x in c.execute('select seq from effect order by seq')];assert values==list(range(20));status=c.execute('select status,checkpoint from job').fetchone();assert status==('succeeded',20)
   result={'status':'PASS','cancelled_worker_exit':code,'checkpoint_on_cancel':checkpoint,'resume_from':checkpoint-1,'unique_effects':len(values),'final_job':status,'scope':'coordinator transaction effects only; not external exactly-once guarantee'}
  finally:
   if p.poll() is None:p.kill();p.wait(timeout=5)
   c.close()
  record(C/'results/JOBS_CANCEL_RESUME.json',result);print(result)
