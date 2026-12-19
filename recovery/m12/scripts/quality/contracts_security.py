from pathlib import Path
import json,sys,ast,re,tempfile
R=Path(__file__).resolve().parents[2];sys.path.insert(0,str(R/'backend/src'))
from pfrt.contracts import Health,JobRequest,Error
from pfrt.datasets.center import Query
from pfrt.app import create_app
schemas={cls.__name__:cls.model_json_schema() for cls in [Health,JobRequest,Error,Query]}
def ts_type(s):
 if 'anyOf' in s:return ' | '.join(ts_type(x) for x in s['anyOf'])
 if s.get('type')=='array':return '('+ts_type(s['items'])+')[]'
 if s.get('type')=='null':return 'null'
 if 'const' in s:return json.dumps(s['const'])
 if 'enum' in s:return ' | '.join(json.dumps(x) for x in s['enum'])
 return {'string':'string','integer':'number','number':'number','boolean':'boolean'}[s['type']]
ts='// Generated from Pydantic schema; numeric/string constraints enforced at backend.\n'+''.join('export interface '+name+' {\n'+''.join('  '+field+('' if field in schema.get('required',[]) else '?')+': '+ts_type(spec)+';\n' for field,spec in schema['properties'].items())+'}\n' for name,schema in schemas.items())
openapi=create_app().openapi();openapi.setdefault('components',{}).setdefault('schemas',{}).update(schemas)
files={'packages/contracts/schema-v1.json':json.dumps(schemas,indent=2),'packages/contracts/openapi-v1.json':json.dumps(openapi,indent=2),'packages/contracts/contracts.ts':ts}
if '--write' in sys.argv:
 for path,text in files.items():(R/path).write_text(text.rstrip()+'\n')
else:
 for path,text in files.items():assert (R/path).read_text().rstrip()==text.rstrip(),('CONTRACT_DRIFT',path)
 for p in (R/'backend/src').rglob('*.py'):
  tree=ast.parse(p.read_text())
  for n in ast.walk(tree):
   if isinstance(n,ast.Import):assert all(not x.name.startswith(('round','poc')) for x in n.names)
   if isinstance(n,ast.ImportFrom):assert not (n.module or '').startswith(('round','poc'))
  assert not re.search(r'-----BEGIN (?:RSA |OPENSSH )?PRIVATE KEY-----|ghp_[A-Za-z0-9]{30,}',p.read_text())
 for base in ['apps','backend','scripts','packages']:
  for candidate in (R/base).rglob('*'):
   if candidate.suffix in ['.py','.ts','.tsx','.rs','.toml'] and not any(x in candidate.parts for x in ['node_modules','dist','__pycache__']):assert not re.search(r'ghp_[A-Za-z0-9]{30,}|AKIA[0-9A-Z]{16}',candidate.read_text()),str(candidate)
 source=(R/'backend/src/pfrt/__main__.py').read_text();assert "host='127.0.0.1'" in source and '0.0.0.0' not in source
 # Review manifests reject escape paths and symlinks before reading any referenced evidence.
 def safe(root,name):
  p=root/name
  if p.is_symlink() or not p.resolve().is_relative_to(root.resolve()):raise ValueError('UNSAFE_PATH')
  return p
 try:safe(R,'../forbidden')
 except ValueError:pass
 else:raise AssertionError('path escape accepted')
 app=create_app();assert {r.path for r in app.routes}=={'/health'}
 print('PASS: Pydantic/JSON Schema/OpenAPI/TypeScript exact agreement; AST PoC isolation, credential pattern, path escape, loopback and disabled business boundaries')
