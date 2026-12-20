import sqlite3,json
from pathlib import Path
from pydantic import BaseModel,ConfigDict,Field
class Workspace(BaseModel):
 model_config=ConfigDict(extra='forbid')
 instrument_id:str
 start:str
 end:str
 as_of:str
 price_view:str='raw'
 anchor:str=''
 theme:str='dark'
 fields:list[str]=Field(default_factory=lambda:['code','name','close','volume'])
 groups:dict[str,list[str]]=Field(default_factory=lambda:{'我的自选':[]})
class Preferences:
 def __init__(self,path,known):
  self.path=Path(path);self.known=set(known)
  with sqlite3.connect(self.path) as c:c.execute('create table if not exists preferences(id integer primary key check(id=1),revision integer,body text)')
 def load(self):
  with sqlite3.connect(self.path) as c:r=c.execute('select revision,body from preferences where id=1').fetchone()
  return {'revision':r[0],'workspace':json.loads(r[1])} if r else {'revision':0,'workspace':None}
 def save(self,workspace,expected):
  from pfrt.datasets.model import day,utc
  day(workspace.start);day(workspace.end);utc(workspace.as_of)
  if workspace.start>workspace.end:raise ValueError("DATE_RANGE")
  if workspace.price_view=="adjusted":day(workspace.anchor)
  allowed={"code","name","close","volume","turnover","history_count","status","exchange"}
  if not workspace.fields or len(workspace.fields)!=len(set(workspace.fields)) or not set(workspace.fields)<=allowed:raise ValueError("FIELD_SELECTION")
  if not workspace.groups or any(not name.strip() or len(name)>40 for name in workspace.groups):raise ValueError("GROUP_NAME")
  if workspace.instrument_id not in self.known or any(i not in self.known for items in workspace.groups.values() for i in items):raise ValueError('UNKNOWN_INSTRUMENT')
  if len(workspace.groups)>20 or any(len(v)>1000 or len(v)!=len(set(v)) for v in workspace.groups.values()):raise ValueError('GROUP_LIMIT_OR_DUPLICATE')
  if workspace.price_view not in ['raw','adjusted'] or workspace.theme not in ['dark','light']:raise ValueError('PREFERENCE_ENUM')
  with sqlite3.connect(self.path) as c:
   c.execute('begin immediate');r=c.execute('select revision from preferences where id=1').fetchone();revision=r[0] if r else 0
   if revision!=expected:raise ValueError('PREFERENCE_CONFLICT')
   c.execute('insert or replace into preferences values(1,?,?)',(revision+1,workspace.model_dump_json()))
  return self.load()

class FormulaAssets:
 """Persist reusable formula definitions; evaluated series are never stored here."""
 def __init__(self,path):
  self.path=Path(path)
  with sqlite3.connect(self.path) as c:
   c.execute('create table if not exists saved_formulas(id text primary key,name text not null collate nocase unique,expression text not null,engine_version text not null,revision integer not null,created_at text not null,updated_at text not null)')
 def list(self):
  with sqlite3.connect(self.path) as c:
   c.row_factory=sqlite3.Row
   return [dict(r) for r in c.execute('select id,name,expression,engine_version,revision,created_at,updated_at from saved_formulas order by name collate nocase,id')]
 def get(self,formula_id):
  with sqlite3.connect(self.path) as c:
   c.row_factory=sqlite3.Row
   row=c.execute('select id,name,expression,engine_version,revision,created_at,updated_at from saved_formulas where id=?',(formula_id,)).fetchone()
   if row is None:raise ValueError('FORMULA_NOT_FOUND')
   return dict(row)
 def save(self,formula_id,name,expression,engine_version,expected_revision=None):
  import datetime,uuid
  if not name.strip() or len(name)>80:raise ValueError('FORMULA_NAME')
  if not expression.strip() or len(expression)>4096:raise ValueError('FORMULA_EXPRESSION')
  now=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')
  with sqlite3.connect(self.path) as c:
   c.execute('begin immediate')
   if formula_id is None:
    if c.execute('select 1 from saved_formulas where name=?',(name.strip(),)).fetchone():raise ValueError('FORMULA_NAME_CONFLICT')
    formula_id=uuid.uuid4().hex
    c.execute('insert into saved_formulas values(?,?,?,?,?,?,?)',(formula_id,name.strip(),expression.strip(),engine_version,1,now,now))
   else:
    row=c.execute('select revision from saved_formulas where id=?',(formula_id,)).fetchone()
    if row is None:raise ValueError('FORMULA_NOT_FOUND')
    if expected_revision is None or row[0]!=expected_revision:raise ValueError('FORMULA_CONFLICT')
    if c.execute('select 1 from saved_formulas where name=? and id<>?',(name.strip(),formula_id)).fetchone():raise ValueError('FORMULA_NAME_CONFLICT')
    c.execute('update saved_formulas set name=?,expression=?,engine_version=?,revision=revision+1,updated_at=? where id=?',(name.strip(),expression.strip(),engine_version,now,formula_id))
  return self.get(formula_id)
 def delete(self,formula_id,expected_revision):
  with sqlite3.connect(self.path) as c:
   c.execute('begin immediate');row=c.execute('select revision from saved_formulas where id=?',(formula_id,)).fetchone()
   if row is None:raise ValueError('FORMULA_NOT_FOUND')
   if row[0]!=expected_revision:raise ValueError('FORMULA_CONFLICT')
   c.execute('delete from saved_formulas where id=?',(formula_id,))

class ScreeningAssets:
 """Persist reusable criteria and their declared data context, never result rows."""
 def __init__(self,path):
  self.path=Path(path)
  with sqlite3.connect(self.path) as c:c.execute('create table if not exists saved_screens(id text primary key,name text not null collate nocase unique,definition text not null,revision integer not null,created_at text not null,updated_at text not null)')
 def list(self):
  with sqlite3.connect(self.path) as c:
   c.row_factory=sqlite3.Row
   return [dict(r,definition=json.loads(r['definition'])) for r in c.execute('select id,name,definition,revision,created_at,updated_at from saved_screens order by name collate nocase,id')]
 def save(self,screen_id,name,definition,expected_revision=None):
  import datetime,uuid
  if not name.strip() or len(name)>80:raise ValueError('SCREEN_NAME')
  now=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z');encoded=json.dumps(definition,sort_keys=True,separators=(',',':'))
  with sqlite3.connect(self.path) as c:
   c.execute('begin immediate')
   if screen_id is None:
    if c.execute('select 1 from saved_screens where name=?',(name.strip(),)).fetchone():raise ValueError('SCREEN_NAME_CONFLICT')
    screen_id=uuid.uuid4().hex;c.execute('insert into saved_screens values(?,?,?,?,?,?)',(screen_id,name.strip(),encoded,1,now,now))
   else:
    row=c.execute('select revision from saved_screens where id=?',(screen_id,)).fetchone()
    if row is None:raise ValueError('SCREEN_NOT_FOUND')
    if expected_revision is None or row[0]!=expected_revision:raise ValueError('SCREEN_CONFLICT')
    if c.execute('select 1 from saved_screens where name=? and id<>?',(name.strip(),screen_id)).fetchone():raise ValueError('SCREEN_NAME_CONFLICT')
    c.execute('update saved_screens set name=?,definition=?,revision=revision+1,updated_at=? where id=?',(name.strip(),encoded,now,screen_id))
  return next(r for r in self.list() if r['id']==screen_id)
 def delete(self,screen_id,expected_revision):
  with sqlite3.connect(self.path) as c:
   c.execute('begin immediate');row=c.execute('select revision from saved_screens where id=?',(screen_id,)).fetchone()
   if row is None:raise ValueError('SCREEN_NOT_FOUND')
   if row[0]!=expected_revision:raise ValueError('SCREEN_CONFLICT')
   c.execute('delete from saved_screens where id=?',(screen_id,))

class ResearchRuns:
 """Append-only synthetic research snapshots with explicit screen lineage."""
 def __init__(self,path):
  self.path=Path(path)
  with sqlite3.connect(self.path) as c:c.execute('create table if not exists research_runs(id text primary key,name text not null,definition text not null,result text not null,status text not null,started_at text not null,completed_at text not null,replay_of text)')
 def _row(self,row):
  if row is None:raise ValueError('RESEARCH_RUN_NOT_FOUND')
  result=dict(row);result['definition']=json.loads(result.pop('definition_json'));result['result']=json.loads(result.pop('result_json'));return result
 def list(self,limit=50,offset=0):
  if not isinstance(limit,int) or not 1<=limit<=100 or not isinstance(offset,int) or not 0<=offset<=10000:raise ValueError('RESEARCH_RUN_LIST_LIMIT')
  with sqlite3.connect(self.path) as c:
   c.row_factory=sqlite3.Row
   rows=c.execute("select id,name,status,started_at,completed_at,replay_of,json_extract(definition,'$.version') as version,json_extract(definition,'$.as_of') as as_of,json_extract(definition,'$.effective_on') as effective_on,json_extract(definition,'$.price_view') as price_view,json_extract(result,'$.source') as source,json_extract(result,'$.license') as license,json_extract(result,'$.coverage') as coverage,json_extract(result,'$.synthetic') as synthetic from research_runs order by started_at desc,id desc limit ? offset ?",(limit+1,offset)).fetchall()
   return {'runs':[dict(r) for r in rows[:limit]],'has_more':len(rows)>limit,'limit':limit,'offset':offset}
 def get(self,run_id):
  with sqlite3.connect(self.path) as c:
   c.row_factory=sqlite3.Row
   row=c.execute('select id,name,definition as definition_json,result as result_json,status,started_at,completed_at,replay_of from research_runs where id=?',(run_id,)).fetchone()
   return self._row(row)
 def create(self,name,definition,result,replay_of=None,started_at=None):
  import datetime,uuid
  cleaned=name.strip()
  if not cleaned or len(cleaned)>80:raise ValueError('RESEARCH_RUN_NAME')
  if result.get('synthetic') is not True or result.get('coverage')!='VERSIONED_SYNTHETIC_DATASET_ONLY' or result.get('license')!='project-test-only' or result.get('quality_status')!='VALIDATED_SYNTHETIC':raise ValueError('RESEARCH_RUN_DATA_SCOPE')
  now=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z');started_at=started_at or now;run_id=uuid.uuid4().hex
  encoded_definition=json.dumps(definition,sort_keys=True,separators=(',',':'));encoded_result=json.dumps(result,sort_keys=True,separators=(',',':'))
  if len(encoded_definition.encode())>65536 or len(encoded_result.encode())>5*1024*1024:raise ValueError('RESEARCH_RUN_SIZE')
  with sqlite3.connect(self.path) as c:
   c.execute('begin immediate')
   if replay_of is not None and c.execute('select 1 from research_runs where id=?',(replay_of,)).fetchone() is None:raise ValueError('RESEARCH_RUN_NOT_FOUND')
   c.execute('insert into research_runs values(?,?,?,?,?,?,?,?)',(run_id,cleaned,encoded_definition,encoded_result,'COMPLETED',started_at,now,replay_of))
  return self.get(run_id)


class BacktestRuns:
 """Append-only storage for explicitly scoped synthetic daily runs."""
 def __init__(self,path):
  self.path=Path(path)
  with sqlite3.connect(self.path) as c:c.execute('create table if not exists backtest_runs(id text primary key,name text not null,definition text not null,result text not null,status text not null,started_at text not null,completed_at text not null,replay_of text)')
 def _row(self,row):
  if row is None:raise ValueError('BACKTEST_RUN_NOT_FOUND')
  result=dict(row);result['definition']=json.loads(result.pop('definition_json'));result['result']=json.loads(result.pop('result_json'));return result
 def list(self,limit=50,offset=0):
  if type(limit) is not int or not 1<=limit<=100 or type(offset) is not int or not 0<=offset<=10000:raise ValueError('BACKTEST_RUN_LIST_LIMIT')
  with sqlite3.connect(self.path) as c:
   c.row_factory=sqlite3.Row
   rows=c.execute("select id,name,status,started_at,completed_at,replay_of,json_extract(definition,'$.version') as version,json_extract(definition,'$.as_of') as as_of,json_extract(definition,'$.instrument_id') as instrument_id,json_extract(result,'$.source') as source,json_extract(result,'$.license') as license from backtest_runs order by started_at desc,id desc limit ? offset ?",(limit+1,offset)).fetchall()
   return {'runs':[dict(r) for r in rows[:limit]],'has_more':len(rows)>limit,'limit':limit,'offset':offset}
 def get(self,run_id):
  with sqlite3.connect(self.path) as c:
   c.row_factory=sqlite3.Row
   row=c.execute('select id,name,definition as definition_json,result as result_json,status,started_at,completed_at,replay_of from backtest_runs where id=?',(run_id,)).fetchone()
   return self._row(row)
 def create(self,name,definition,result,replay_of=None,started_at=None):
  import datetime,uuid
  cleaned=name.strip()
  if not cleaned or len(cleaned)>80:raise ValueError('BACKTEST_RUN_NAME')
  if result.get('synthetic') is not True or result.get('coverage')!='VERSIONED_SYNTHETIC_DATASET_ONLY' or result.get('license')!='project-test-only' or result.get('quality_status')!='VALIDATED_SYNTHETIC':raise ValueError('BACKTEST_RUN_DATA_SCOPE')
  now=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z');started_at=started_at or now;run_id=uuid.uuid4().hex
  encoded_definition=json.dumps(definition,sort_keys=True,separators=(',',':'));encoded_result=json.dumps(result,sort_keys=True,separators=(',',':'))
  if len(encoded_definition.encode())>65536 or len(encoded_result.encode())>5*1024*1024:raise ValueError('BACKTEST_RUN_SIZE')
  with sqlite3.connect(self.path) as c:
   c.execute('begin immediate')
   if replay_of is not None and c.execute('select 1 from backtest_runs where id=?',(replay_of,)).fetchone() is None:raise ValueError('BACKTEST_RUN_NOT_FOUND')
   c.execute('insert into backtest_runs values(?,?,?,?,?,?,?,?)',(run_id,cleaned,encoded_definition,encoded_result,result.get('status','COMPLETED'),started_at,now,replay_of))
  return self.get(run_id)
