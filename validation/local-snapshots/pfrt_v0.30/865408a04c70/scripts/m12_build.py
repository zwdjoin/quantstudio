"""Actual locked builds; only success exit codes generate PASS."""
from pathlib import Path
import os,sys,subprocess,datetime,uuid,json,shutil,plistlib
from m12_fingerprint import fingerprint,digest
R=Path(__file__).resolve().parents[1];run=Path(os.environ['PFRT_M12_RUN'])/('build-'+uuid.uuid4().hex[:8]);run.mkdir();start=fingerprint();env=os.environ.copy();env.update(CARGO_HOME=str(R/'round2/.cargo'),RUSTUP_HOME=str(R/'round2/.rustup'),CARGO_TARGET_DIR=str(R/'.m12/target'),CARGO_NET_OFFLINE='true',CARGO_BUILD_JOBS='2');env['PATH']=str(R/'round2/.cargo/bin')+os.pathsep+env['PATH'];checks=[]
for name,cmd in [('react',['npm','run','build','--prefix','apps/web']),('native-default',[str(R/'round2/.cargo/bin/cargo'),'build','--locked','--release','--manifest-path','apps/desktop/Cargo.toml']),('native-review',[str(R/'round2/.cargo/bin/cargo'),'build','--locked','--release','--features','review-probe','--manifest-path','apps/desktop/Cargo.toml'])]:
 with (run/(name+'.log')).open('w') as out:p=subprocess.run(cmd,cwd=R,env=env,stdout=out,stderr=subprocess.STDOUT,timeout=600)
 checks.append(dict(id=name,exit_code=p.returncode,status='PASS' if p.returncode==0 else 'FAIL'))
 if p.returncode:break
status='PASS' if len(checks)==3 and all(c['status']=='PASS' for c in checks) and start==fingerprint() else 'FAIL'
if status=='PASS':
 app=R/'.m12/PFRT M12 Review.app/Contents';(app/'MacOS').mkdir(parents=True,exist_ok=True);shutil.copy2(R/'.m12/target/release/pfrt-mvp-shell',app/'MacOS/pfrt-mvp-shell');(app/'Info.plist').write_bytes(plistlib.dumps(dict(CFBundleName='PFRT M12 Review',CFBundleDisplayName='PFRT M12 Review',CFBundleIdentifier='local.pfrt.mvp',CFBundleExecutable='pfrt-mvp-shell',CFBundlePackageType='APPL',CFBundleVersion='0.1.2',CFBundleShortVersionString='0.1.2',NSHighResolutionCapable=True)))
report=dict(status=status,source_fingerprint=start,source_unchanged=start==fingerprint(),checks=checks,binary_sha256=digest(R/'.m12/target/release/pfrt-mvp-shell'));(run/'build.json').write_text(json.dumps(report,indent=2));print(json.dumps(dict(run=str(run),status=status)));raise SystemExit(0 if status=='PASS' else 1)
