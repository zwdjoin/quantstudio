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
