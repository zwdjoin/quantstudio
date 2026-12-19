from pathlib import Path
import os,subprocess
r=Path(__file__).resolve().parents[2];d=r/'round2';env=os.environ.copy();env.update(CARGO_HOME=str(d/'.cargo'),RUSTUP_HOME=str(d/'.rustup'),CARGO_TARGET_DIR=str(r/'round3/native-target'),CARGO_NET_OFFLINE='true',CARGO_BUILD_JOBS='2');env['PATH']=str(d/'.cargo/bin')+os.pathsep+env['PATH']
# Reuse compiler cache without modifying historical source or binaries.
env['CARGO_TARGET_DIR']=str(d/'desktop/target')
with (r/'round3/results/native-build.log').open('w') as log:
 p=subprocess.run(['node',str(d/'node_modules/@tauri-apps/cli/tauri.js'),'build','--ci','--no-bundle'],cwd=r/'round3/ui/desktop',env=env,stdout=log,stderr=subprocess.STDOUT)
raise SystemExit(p.returncode)
