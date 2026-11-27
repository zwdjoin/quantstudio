from pathlib import Path
import subprocess,os,json,datetime,shutil
R=Path('/Users/zwd/work/project/qc/qc技术验证/pfrt_v0.20');D=R/'round2';C=D/'m02c';E=C/'results';stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ');env=os.environ.copy();env.update(CARGO_HOME=str(D/'.cargo'),RUSTUP_HOME=str(D/'.rustup'),CARGO_TARGET_DIR=str(D/'desktop/target'),CARGO_NET_OFFLINE='true',CARGO_BUILD_JOBS='2');env['PATH']=str(D/'.cargo/bin')+os.pathsep+env['PATH'];records=[]
commands=[(['node',str(D/'node_modules/typescript/bin/tsc'),'--noEmit','-p',str(C/'tsconfig.json')],C),(['node',str(D/'node_modules/vite/bin/vite.js'),'build','--config',str(D/'vite.config.js')],C),([str(D/'.cargo/bin/cargo'),'generate-lockfile','--offline','--manifest-path',str(C/'desktop/Cargo.toml')],C),(['node',str(D/'node_modules/@tauri-apps/cli/tauri.js'),'build','--ci','--bundles','app,dmg'],C/'desktop')]
for i,(args,cwd) in enumerate(commands):
 log=E/f'BUILD_{stamp}_{i}.log'
 with log.open('w') as f:p=subprocess.run(args,cwd=cwd,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=600)
 records.append({'command':args,'exit_code':p.returncode,'log':str(log.relative_to(R))});(E/f'BUILD_{stamp}.json').write_text(json.dumps(records,indent=2)+'\n');print(i,p.returncode,flush=True)
 if p.returncode:raise SystemExit(p.returncode)
version=json.loads((C/'desktop/tauri.conf.json').read_text())['version'];source=D/'desktop/target/release/bundle/dmg'/('PFRT Round2 POC_'+version+'_aarch64.dmg');dest=C/'artifacts'/('version-'+version+'-'+stamp+'.dmg');assert not dest.exists();shutil.copyfile(source,dest);(E/'LATEST_BUILT_MEDIA.json').write_text(json.dumps({'version':version,'path':str(dest)},indent=2)+'\n')
