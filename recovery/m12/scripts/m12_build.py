"""Build production without probes, then optimized review artifact with test-only observability."""
from pathlib import Path
import os,sys,subprocess,uuid,json,shutil,plistlib
from m12_fingerprint import fingerprint,digest
R=Path(__file__).resolve().parents[1];run=Path(os.environ['PFRT_M12_RUN'])/('build-'+uuid.uuid4().hex[:8]);run.mkdir();start=fingerprint();env=os.environ.copy();env.update(CARGO_HOME=str(R/'round2/.cargo'),RUSTUP_HOME=str(R/'round2/.rustup'),CARGO_TARGET_DIR=str(R/'.m12/target'),CARGO_NET_OFFLINE='true',CARGO_BUILD_JOBS='2');env['PATH']=str(R/'round2/.cargo/bin')+os.pathsep+env['PATH'];checks=[];binaries={}
def execute(name,command):
 with (run/(name+'.log')).open('w') as out:p=subprocess.run(command,cwd=R,env=env,stdout=out,stderr=subprocess.STDOUT,timeout=600)
 checks.append(dict(id=name,exit_code=p.returncode,status='PASS' if p.returncode==0 else 'FAIL'))
 if p.returncode:raise RuntimeError(name)
def package(name):
 app=R/'.m12'/name/'Contents';(app/'MacOS').mkdir(parents=True,exist_ok=True);shutil.copy2(R/'.m12/target/release/pfrt-mvp-shell',app/'MacOS/pfrt-mvp-shell');(app/'Info.plist').write_bytes(plistlib.dumps(dict(CFBundleName=name[:-4],CFBundleDisplayName=name[:-4],CFBundleIdentifier='local.pfrt.mvp',CFBundleExecutable='pfrt-mvp-shell',CFBundlePackageType='APPL',CFBundleVersion='0.1.2',CFBundleShortVersionString='0.1.2',NSHighResolutionCapable=True)));return digest(app/'MacOS/pfrt-mvp-shell')
try:
 execute('react-production',['npm','run','build','--prefix','apps/web']);production=R/'.m12/production-dist'
 if production.exists():shutil.rmtree(production)
 shutil.copytree(R/'apps/web/dist',production);assert not any('__PFRT' in p.read_text() for p in (production/'assets').glob('*.js'))
 execute('native-production',[str(R/'round2/.cargo/bin/cargo'),'build','--locked','--release','--manifest-path','apps/desktop/Cargo.toml']);binaries['production']=package('PFRT Market.app')
 execute('react-review',['npm','run','build','--prefix','apps/web','--','--mode','review']);assert any('__PFRT' in p.read_text() for p in (R/'apps/web/dist/assets').glob('*.js'))
 execute('native-review',[str(R/'round2/.cargo/bin/cargo'),'build','--locked','--release','--features','review-probe','--manifest-path','apps/desktop/Cargo.toml']);binaries['review']=package('PFRT M12 Review.app');status='PASS' if start==fingerprint() else 'ERROR'
except Exception as error:status='FAIL';(run/'error.txt').write_text(str(error))
report=dict(status=status,source_fingerprint=start,source_unchanged=start==fingerprint(),checks=checks,binary_sha256=binaries.get('review'),production_binary_sha256=binaries.get('production'),production_probe_absent=True if 'production' in binaries else None);(run/'build.json').write_text(json.dumps(report,indent=2));print(json.dumps(dict(run=str(run),status=status)));raise SystemExit(0 if status=='PASS' else 1)
