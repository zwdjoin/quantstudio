import json,shutil
from common import C,record
from install_test import install
meta=json.loads((C/'results/LATEST_BUILT_MEDIA.json').read_text());assert meta['version']=='0.0.3';dest=C/'artifacts/v3.dmg';assert not dest.exists();shutil.copyfile(meta['path'],dest);value=install('v3','0.0.3');record(C/'results/INSTALL_V3.json',value);assert value['codesign']['exit_code']==0;print('v3 installed, integrity verified')
