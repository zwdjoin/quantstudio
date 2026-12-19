from pathlib import Path
import os,subprocess
root=Path(__file__).resolve().parents[2];run=Path(os.environ['PFRT_M04_RUN']);env=os.environ.copy();env.update(CARGO_HOME=str(root/'round2/.cargo'),RUSTUP_HOME=str(root/'round2/.rustup'),CARGO_TARGET_DIR=str(root/'round4/native-target'),CARGO_NET_OFFLINE='true',CARGO_BUILD_JOBS='2');env['PATH']=str(root/'round2/.cargo/bin')+os.pathsep+env['PATH']
# Dedicated M0.4 target, never overwrite M0.2/M0.3 binaries.
p=subprocess.run(['node',str(root/'round2/node_modules/@tauri-apps/cli/tauri.js'),'build','--ci','--no-bundle'],cwd=root/'round4/ui/desktop',env=env);raise SystemExit(p.returncode)
