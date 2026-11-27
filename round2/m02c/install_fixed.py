from pathlib import Path
import shutil,json,hashlib,sys
from common import C,record
from install_test import install
source=C.parent/'desktop/target/release/bundle/dmg/PFRT Round2 POC_0.0.1_aarch64.dmg';dest=C/'artifacts/v1-fixed.dmg';assert not dest.exists();shutil.copyfile(source,dest)
try:
 value=install('v1-fixed','0.0.1');record(C/'results/INSTALL_FIXED.json',value);assert value['codesign']['exit_code']==0,'signature integrity still failing';print('DMG installed; codesign integrity PASS; Gatekeeper assessment exit',value['gatekeeper_assessment']['exit_code'])
except Exception as ex:record(C/'results/INSTALL_FIXED_FAILURE.json',{'error':type(ex).__name__});raise
