from pathlib import Path
import json,sys,subprocess,ast
from core import sha
R=Path(__file__).resolve().parents[2]
snapshot=json.loads((R/'docs/management/M04_END_SNAPSHOT.json').read_text())
for name,h in snapshot['files'].items():assert sha(R/name)==h,('history changed',name)
paths=subprocess.check_output(['git','ls-tree','-r','--name-only','f8df71f','docs/quality/m10-runs','M10_GATE.json','M10_MANIFEST.sha256','M10_REVIEW.tar.gz'],cwd=R,text=True).splitlines()
import hashlib
for name in paths:assert sha(R/name)==hashlib.sha256(subprocess.check_output(['git','show','f8df71f:'+name],cwd=R)).hexdigest(),name
print('PASS: M0.1-M0.4 snapshot and M1.0 execution evidence immutable')
