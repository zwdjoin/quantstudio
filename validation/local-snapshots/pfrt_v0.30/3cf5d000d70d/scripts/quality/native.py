from pathlib import Path
import os,subprocess,sys,time,json,platform
R=Path(__file__).resolve().parents[2];run=Path(sys.argv[1]);env=os.environ.copy();env.update(CARGO_HOME=str(R/'round2/.cargo'),RUSTUP_HOME=str(R/'round2/.rustup'),CARGO_TARGET_DIR=str(R/'.m101/target'),CARGO_NET_OFFLINE='true',CARGO_BUILD_JOBS='2');env['PATH']=str(R/'round2/.cargo/bin')+os.pathsep+env['PATH']
# Historical Cargo download cache only; independent formal target and formal locked source.
p=subprocess.run([str(R/'round2/.cargo/bin/cargo'),'build','--locked','--release'],cwd=R/'apps/desktop',env=env);assert p.returncode==0,'native build failed'
if platform.system()!='Darwin':raise RuntimeError('macOS native runtime unavailable')
p=subprocess.Popen([str(R/'.m101/target/release/pfrt-mvp-shell')],stdout=subprocess.PIPE,stderr=subprocess.PIPE);start=time.monotonic()
try:
 for _ in range(20):time.sleep(.5);assert p.poll() is None,'native shell exited before observation'
 (run/'native_observation.json').write_text(json.dumps(dict(pid=p.pid,seconds=time.monotonic()-start,alive=True,environment=platform.platform(),scope='actual formal Tauri process; no browser substitution; startup only, business interactions NOT_RUN'),indent=2))
finally:
 if p.poll() is None:p.terminate()
 out,err=p.communicate(timeout=10);(run/'native_runtime.log').write_bytes(out+err)
