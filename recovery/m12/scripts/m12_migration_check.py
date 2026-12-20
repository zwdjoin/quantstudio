"""Verify the approved single-statement fixture migration; never rewrite historical evidence."""
from pathlib import Path
import ast,json,hashlib,subprocess
R=Path(__file__).resolve().parents[1];old_path=R/'docs/quality/contracts/m12-v1/backend/tests/center/test_center.py';current=R/'backend/tests/center/test_center.py'
baseline='865408a'
if subprocess.run(['git','cat-file','-e',baseline+'^{commit}'],cwd=R,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0:
 assert old_path.read_bytes()==subprocess.check_output(['git','show',baseline+':backend/tests/center/test_center.py'],cwd=R)
 changes=subprocess.check_output(['git','diff','--name-only',baseline,'--','backend/tests/center'],cwd=R,text=True).splitlines();assert set(changes)<={'backend/tests/center/test_center.py','backend/tests/center/test_m12_contract.py'}
else:
 # The review archive has no original Git objects. Bind both source copies to
 # its verified file manifest instead of inventing a replacement Git base.
 manifest={}
 for line in (R/'MANIFEST.sha256').read_text().splitlines():
  digest,path=line.split('  ',1);manifest[path]=digest
 for path in [old_path,current,R/'backend/tests/center/test_m12_contract.py']:
  rel=str(path.relative_to(R));assert rel in manifest and hashlib.sha256(path.read_bytes()).hexdigest()==manifest[rel],rel
old=ast.parse(old_path.read_text());new=ast.parse(current.read_text())
cls=lambda tree:next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='CenterTests')
methods=lambda tree:{n.name:n for n in cls(tree).body if isinstance(n,ast.FunctionDef)}
a,b=methods(old),methods(new);assert a.keys()==b.keys();name='test_alias_history_and_delisting'
for key in a:
 if key!=name:assert ast.dump(a[key],include_attributes=False)==ast.dump(b[key],include_attributes=False),key
assertions=lambda n:[ast.dump(x,include_attributes=False) for x in ast.walk(n) if isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and x.func.attr.startswith('assert')]
assert assertions(a[name])==assertions(b[name]) and len(assertions(b[name]))==3
before=old_path.read_text();after=current.read_text();statement=";d['factors']=[r for r in d['factors'] if not(r['instrument_id']==x['instrument_id'] and r['trade_date']>='2024-01-08')]";assert after.replace(statement,'',1)==before
v1=json.loads((R/'docs/quality/contracts/m12-v1/FINANCIAL_REQUIRED_TESTS.json').read_text());v2=json.loads((R/'FINANCIAL_REQUIRED_TESTS.json').read_text())
assert all(set(ids)<=set(v2[g]) for g,ids in v1.items());assert len(v1['FIN-DATA'])==39
old_contract=json.loads((R/'docs/quality/contracts/m12-v1/FINANCIAL_ASSERTION_CONTRACTS.json').read_text());contracts=json.loads((R/'FINANCIAL_ASSERTION_CONTRACTS.json').read_text())
for key,value in old_contract.items():
 assert contracts[key]['min_assertions']>=value['min_assertions']
 if key!='test_center.CenterTests.'+name:assert contracts[key]==value
print('PASS: source copies are hash-bound to the review package, original 39 bindings preserved, only approved fixture statement added, all financial assertions and thresholds retained')
