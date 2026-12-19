from pathlib import Path
import os,subprocess,json,time
r=Path(__file__).resolve().parents[2];binary=r/'round2/desktop/target/release/pfrt-poc-shell';env=os.environ.copy();env['PFRT_M03_METRICS']=str(r/'round3/results/UI_NATIVE_METRICS.json')
with (r/'round3/results/native-runtime.log').open('w') as log:
 p=subprocess.Popen([str(binary)],env=env,stdout=log,stderr=subprocess.STDOUT)
 try:
  deadline=time.monotonic()+40
  while time.monotonic()<deadline and p.poll() is None:
   if Path(env['PFRT_M03_METRICS']).exists():break
   time.sleep(.5)
  out={'pid':p.pid,'alive_at_observation_end':p.poll() is None,'metrics_observed':Path(env['PFRT_M03_METRICS']).exists(),'scope':'native synthetic; no focus elevation; harness terminates owned process'}
  (r/'round3/results/UI_NATIVE_RUN.json').write_text(json.dumps(out,indent=2))
 finally:
  if p.poll() is None:p.terminate();p.wait(timeout=10)
