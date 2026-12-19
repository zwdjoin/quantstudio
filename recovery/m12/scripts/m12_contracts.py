from pathlib import Path
import sys,json,tempfile
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'backend/src'));sys.path.insert(0,str(R/'fixtures/financial_golden'))
from pfrt.market.api import create_market_app,Login,Bars,MarketQuery,Save
from pfrt.market.configuration import Workspace
from pfrt.market.contracts import BootstrapResponse,BarsResponse,QueryResponse,MasterResponse,CalendarResponse,PreferenceResponse,DirectoryItem
from pfrt.datasets.center import Center
from center_fixture import fixture
classes=[Login,Bars,MarketQuery,Save,Workspace,BootstrapResponse,BarsResponse,QueryResponse,MasterResponse,CalendarResponse,PreferenceResponse,DirectoryItem]
schemas={c.__name__:c.model_json_schema() for c in classes};defs={**schemas}
for s in schemas.values():defs.update(s.get('$defs',{}))
def ts(s):
 if not isinstance(s,dict):return 'unknown'
 if '$ref' in s:return s['$ref'].split('/')[-1]
 if 'anyOf' in s:return ' | '.join(ts(x) for x in s['anyOf'])
 if 'const' in s:return json.dumps(s['const'])
 if 'enum' in s:return ' | '.join(json.dumps(x) for x in s['enum'])
 typ=s.get('type')
 if typ=='array':return '('+ts(s['items'])+')[]'
 if typ=='object':return 'Record<string, '+ts(s.get('additionalProperties',{}))+ '>'
 return {'null':'null','string':'string','integer':'number','number':'number','boolean':'boolean'}.get(typ,'unknown')
text='// Generated from formal Pydantic models. Backend enforces numeric/string bounds.\n'
for name,s in sorted(defs.items()):text+='export interface '+name+' {\n'+''.join('  '+k+('' if k in s.get('required',[]) else '?')+': '+ts(v)+';\n' for k,v in s['properties'].items())+'}\n'
with tempfile.TemporaryDirectory() as td:
 root=Path(td);v=Center(root/'data').publish_request(fixture(),'contracts');app=create_market_app(root/'data',v,root/'prefs.sqlite','n'*32,'w'*32);openapi=app.openapi()
files={'market-schema-v1.json':json.dumps(schemas,indent=2),'market-openapi-v1.json':json.dumps(openapi,indent=2),'market.ts':text.rstrip()}
for name,content in files.items():
 p=R/'packages/contracts'/name
 if '--write' in sys.argv:p.write_text(content+'\n')
 else:assert p.read_text().rstrip()==content.rstrip(),('MARKET_CONTRACT_DRIFT',name)
print('PASS: market Pydantic / JSON Schema / OpenAPI / TypeScript exact generation agreement')
