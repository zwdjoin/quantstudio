from datetime import date,datetime,timezone
from decimal import Decimal,InvalidOperation
import re,json
from zoneinfo import ZoneInfo
ID=re.compile(r'^[A-Za-z0-9_-]{1,80}$')
FIELDS={'income':{'revenue','net_income'},'balance':{'assets','liabilities'},'cashflow':{'operating_cashflow'}}
def utc(s):
 if type(s) is not str:raise ValueError('TIME_REQUIRED')
 if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:[.][0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])",s):raise ValueError("INVALID_TIME")
 try:t=datetime.fromisoformat(s.replace('Z','+00:00'))
 except ValueError:raise ValueError('INVALID_TIME')
 if t.tzinfo is None:raise ValueError('TIMEZONE_REQUIRED')
 return t.astimezone(timezone.utc).isoformat(timespec='microseconds')
def day(s):
 if type(s) is not str or date.fromisoformat(s).isoformat()!=s:raise ValueError('INVALID_DATE')
 return s
def number(s,positive=False):
 if type(s) is not str or len(s)>64:raise ValueError('DECIMAL_STRING_REQUIRED')
 if not re.fullmatch(r"-?[0-9]+(?:[.][0-9]+)?",s):raise ValueError("INVALID_DECIMAL")
 try:v=Decimal(s)
 except InvalidOperation:raise ValueError('INVALID_DECIMAL')
 if not v.is_finite() or (positive and v<=0) or v.adjusted()>19 or v.as_tuple().exponent < -8:raise ValueError('DECIMAL_RANGE')
 return v
def validate(payload):
 data=json.loads(json.dumps(payload,allow_nan=False))
 if set(data)!={'calendar','instruments','source','license','facts','actions'}:raise ValueError('SNAPSHOT_SCHEMA')
 cal=data['calendar'];instruments=data['instruments']
 if any(type(data[k]) is not list for k in ['calendar','instruments','facts','actions']) or len(data['facts'])>100000 or len(data['actions'])>10000:raise ValueError('INPUT_SHAPE_OR_LIMIT')
 if any(type(d) is not str for d in cal) or any(type(k) is not str for k in instruments) or any(type(r) is not dict for r in data['facts']+data['actions']):raise ValueError('INPUT_TYPE')
 if not cal or cal!=sorted(set(cal)):raise ValueError('CALENDAR_ORDER_UNIQUENESS')
 for d in cal:day(d)
 if not instruments or len(instruments)!=len(set(instruments)) or any(not ID.fullmatch(k) for k in instruments):raise ValueError('INSTRUMENT_ID')
 if data['source']!='synthetic-m11' or data['license']!='project-test-only':raise ValueError('UNAUTHORIZED_SOURCE')
 seen=set();timelines={}
 for r in data['facts']:
  required={'instrument_id','period_end','statement','scope','field','value','currency','unit','source','published_at','available_at','revision'}
  if set(r)!=required:raise ValueError('FACT_SCHEMA')
  if r['instrument_id'] not in instruments or r['source']!=data['source'] or r['currency']!='CNY' or r['unit']!='CNY' or r['scope']!='consolidated':raise ValueError('FACT_PROVENANCE_UNIT')
  if r['field'] not in FIELDS.get(r['statement'],set()):raise ValueError('FIELD_STATEMENT')
  day(r['period_end']);number(r['value']) if r['value'] is not None else None
  r['available_at']=utc(r['available_at']);r['published_at']=utc(r['published_at'])
  if r['available_at']<r['published_at'] or datetime.fromisoformat(r['published_at']).astimezone(ZoneInfo('Asia/Shanghai')).date().isoformat()<r['period_end']:raise ValueError('PIT_ORDER')
  if type(r['revision']) is not int or r['revision']<1:raise ValueError('REVISION')
  key=tuple(r[k] for k in ['instrument_id','period_end','statement','scope','field','source','currency','unit'])
  version=key+(r['revision'],)
  if version in seen:raise ValueError('DUPLICATE_BUSINESS_REVISION')
  seen.add(version);timelines.setdefault(key,[]).append((r['revision'],r['available_at']))
 for values in timelines.values():
  ordered=sorted(values)
  if any(a[1]>=b[1] for a,b in zip(ordered,ordered[1:])):raise ValueError('REVISION_AVAILABILITY_ORDER')
 seen=set()
 for r in data['actions']:
  if set(r)!={'action_id','instrument_id','effective_date','available_at','source','currency','split_ratio','cash_per_share'}:raise ValueError('ACTION_SCHEMA')
  if not ID.fullmatch(r['action_id']) or r['action_id'] in seen or r['instrument_id'] not in instruments or r['source']!=data['source'] or r['currency']!='CNY':raise ValueError('ACTION_KEY_PROVENANCE')
  business_key=(r['instrument_id'],r['effective_date'],r['source'])
  if business_key in seen:raise ValueError('DUPLICATE_ACTION_BUSINESS_KEY')
  seen.add(business_key);seen.add(r['action_id']);day(r['effective_date']);r['available_at']=utc(r['available_at'])
  if r['effective_date'] not in cal or number(r['split_ratio'],True)>1000 or number(r['cash_per_share'])<0:raise ValueError('ACTION_PARAMETERS')
  # Late-disclosed actions remain valid with original availability, never backdated.
 return data
