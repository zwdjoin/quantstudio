from file_hash import sha256_file
from pathlib import Path
import subprocess,json,shutil,plistlib,traceback,hashlib,os
from common import C,record,treehash
cases=[];mounts=[]
def command(args,timeout=90):
 p=subprocess.run(args,capture_output=True,text=True,errors='replace',timeout=timeout);return {'command':args,'exit_code':p.returncode,'stdout':p.stdout,'stderr':p.stderr}
def case(id,fn):
 try:cases.append({'id':id,'status':'PASS','actual':fn()})
 except Exception as ex:cases.append({'id':id,'status':'FAIL','error':repr(ex),'traceback':traceback.format_exc()})
 record(C/'results/INSTALL_MEDIA.json',{'cases':cases})
def install(v,expected):
 dmg=C/'artifacts'/f'{v}.dmg';mount=C/'mounts'/v;mount.mkdir(exist_ok=True)
 verify=command(['hdiutil','verify',str(dmg)]);assert verify['exit_code']==0,verify
 attach=command(['hdiutil','attach','-readonly','-nobrowse','-mountpoint',str(mount),str(dmg)]);assert attach['exit_code']==0,attach;mounts.append(mount)
 try:
  source=next(mount.glob('*.app'));dest=C/'install'/v/source.name;dest.parent.mkdir(exist_ok=True)
  assert not dest.exists(),'refuse overwrite installed history'
  cp=command(['ditto',str(source),str(dest)]);assert cp['exit_code']==0
  hashes=treehash(source);assert treehash(dest)==hashes
  info=plistlib.loads((dest/'Contents/Info.plist').read_bytes());assert info['CFBundleShortVersionString']==expected,info
  sign=command(['codesign','--verify','--deep','--strict','--verbose=2',str(dest)]);assess=command(['spctl','--assess','--type','execute','--verbose=4',str(dest)])
  return {'dmg':str(dmg),'sha256':sha256_file(dmg),'read_only_mount':True,'installed_app':str(dest),'version':expected,'files_hash_equal':len(hashes),'codesign':sign,'gatekeeper_assessment':assess,'scope':'project-local installation copied from actual DMG; no Applications or system settings change; assessments recorded as observed, no bypass'}
 finally:
  detached=command(['hdiutil','detach',str(mount)]);assert detached['exit_code']==0,detached;mounts.remove(mount)
if __name__=='__main__':
 # Correctly select the versioned output rather than an arbitrary first glob match.
 source=C.parent/'desktop/target/release/bundle/dmg/PFRT Round2 POC_0.0.1_aarch64.dmg';assert source.is_file();old=sha256_file(C/'artifacts/v1.dmg')
 if old!=sha256_file(source):record(C/'results/ARTIFACT_SELECTION_CORRECTION.json',{'reason':'initial build helper first-glob selected v0 when multiple versions present; corrected before any installation test','initial_sha256':old,'selected_sha256':sha256_file(source)})
 shutil.copyfile(source,C/'artifacts/v1.dmg')
 case('dmg_v0_install',lambda:install('v0','0.0.0'));case('dmg_v1_install',lambda:install('v1','0.0.1'))
 raise SystemExit(1 if any(c['status']=='FAIL' for c in cases) else 0)
