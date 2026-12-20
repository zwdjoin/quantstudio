import copy
from datetime import datetime
from zoneinfo import ZoneInfo
from .model import validate as legacy_validate,utc,day,number,FIELDS,ID
from pfrt.master import validate_master,Master
FACT_KEY=['instrument_id','issuer_id','period_end','period_type','accounting','statement','scope','field','source','currency','unit']
KEYS={'facts':FACT_KEY,'actions':['action_id'],'market_bar':['instrument_id','period','trade_date','source'],'factors':['instrument_id','trade_date','source']}
class DataValidationError(ValueError):
 pass
def validate(data):
 try:return _validate(data)
 except DataValidationError:raise
 except (ValueError,TypeError,KeyError,AttributeError,OverflowError) as e:raise DataValidationError(str(e)) from e
def _validate(data):
 data=copy.deepcopy(data)
 required={'calendar','instruments','source','license','facts','actions','master','issuers','sessions','market_bar','factors'}
 corrections=data.get('action_corrections',[])
 if set(data)-{'action_corrections'}!=required:raise ValueError('CENTER_SCHEMA')
 # Common calendar/ID/source validation has one owner; validate financial enrichment below.
 common={k:data[k] for k in ['calendar','instruments','source','license']};common.update(facts=[],actions=[]);legacy_validate(common);validate_master(data);master={x['instrument_id']:x for x in data['master']};m=Master(data)
 schemas={
  'facts':set(FACT_KEY+['value','event_time','published_at','available_at','revision']),
  'market_bar':set(['instrument_id','period','trade_date','open','high','low','close','volume','turnover','status','source','currency','quality','event_time','available_at','revision']),
  'factors':set(['instrument_id','trade_date','value','source','event_time','available_at','revision']),
  'actions':set(['action_id','instrument_id','type','announced_at','record_date','ex_date','effective_date','pay_date','split_ratio','cash_per_share','source','currency','event_time','available_at','revision'])}
 seen={};timelines={}
 for kind in KEYS:
  if not isinstance(data[kind],list) or len(data[kind])>1000000:raise ValueError('DATASET_LIMIT')
  for r in data[kind]:
   if not isinstance(r,dict) or set(r)!=schemas[kind]:raise ValueError('DATASET_SCHEMA_'+kind)
   if r['instrument_id'] not in master or r['source']!=data['source']:raise ValueError('UNKNOWN_INSTRUMENT_SOURCE')
   x=master[r['instrument_id']]
   if type(r['revision']) is not int or r['revision']<1:raise ValueError('REVISION')
   r['available_at']=utc(r['available_at']);r['event_time']=utc(r['event_time'])
   if r['available_at']<r['event_time']:raise ValueError('AVAILABILITY_BEFORE_EVENT')
   key=(kind,)+tuple(r[k] for k in KEYS[kind]);version=key+(r['revision'],)
   if version in seen:raise ValueError('DUPLICATE_BUSINESS_REVISION')
   seen[version]=True;timelines.setdefault(key,[]).append((r['revision'],r['available_at']))
   if kind=='facts':
    expected=set(FACT_KEY+['value','event_time','published_at','available_at','revision'])
    if set(r)!=expected or r['issuer_id']!=x['issuer_id'] or r['scope'] not in ['consolidated','parent'] or r['accounting']!='CAS' or r['period_type'] not in ['annual','quarterly','semiannual']:raise ValueError('FINANCIAL_DIMENSIONS')
    if r['currency']!='CNY' or r['unit'] not in ['CNY','CNY_1000'] or r['field'] not in FIELDS.get(r['statement'],set()):raise ValueError('FINANCIAL_FIELD_UNIT')
    if r['value'] is not None:number(r['value'])
    day(r['period_end']);r['published_at']=utc(r['published_at'])
    # Period labels are market-local dates, never compared to a UTC date substring.
    published_local=datetime.fromisoformat(r['published_at']).astimezone(ZoneInfo(x['timezone'])).date().isoformat()
    if r['published_at']<r['event_time'] or published_local<r['period_end'] or r['available_at']<r['published_at']:raise ValueError('REPORT_PERIOD_TIME')
   elif kind=='market_bar':
    if set(r)!=set(['instrument_id','period','trade_date','open','high','low','close','volume','turnover','status','source','currency','quality','event_time','available_at','revision']):raise ValueError('BAR_SCHEMA')
    volume=number(r['volume'])
    if volume!=volume.to_integral_value():raise ValueError('VOLUME_MUST_BE_INTEGER_SHARES')
    if r['period']!='1d' or r['currency']!='CNY' or r['quality'] not in ['VALID','QUARANTINED'] or r['status'] not in ['TRADING','SUSPENDED']:raise ValueError('BAR_FLAGS')
    d=day(r['trade_date'])
    if d not in data['calendar'] or d<x['listed_on'] or x['delisted_on'] and d>=x['delisted_on']:raise ValueError('BAR_LISTING_CALENDAR')
    if datetime.fromisoformat(r['event_time'])!=m.close_utc(d):raise ValueError('DAILY_EVENT_CLOSE')
    prices=[r[k] for k in ['open','high','low','close']]
    if r['status']=='SUSPENDED':
     if any(v is not None for v in prices) or number(r['volume'])!=0 or number(r['turnover'])!=0:raise ValueError('SUSPENDED_NOT_TRADE')
    else:
     o,h,l,c=[number(v,True) for v in prices]
     if not l<=min(o,c)<=max(o,c)<=h or number(r['volume'])<0 or number(r['turnover'])<0:raise ValueError('OHLC_VOLUME')
   elif kind=='factors':
    if set(r)!=set(['instrument_id','trade_date','value','source','event_time','available_at','revision']):raise ValueError('FACTOR_SCHEMA')
    if day(r['trade_date']) not in data['calendar'] or datetime.fromisoformat(r['event_time'])!=m.close_utc(r['trade_date']):raise ValueError('FACTOR_CALENDAR_EVENT')
    if r['trade_date']<x['listed_on'] or x['delisted_on'] and r['trade_date']>=x['delisted_on']:raise ValueError('FACTOR_LISTING_PERIOD')
    number(r['value'],True)
   else:
    fields=['action_id','instrument_id','type','announced_at','record_date','ex_date','effective_date','pay_date','split_ratio','cash_per_share','source','currency','event_time','available_at','revision']
    if type(r['action_id']) is not str or not ID.fullmatch(r['action_id']):raise ValueError('ACTION_ID')
    if set(r)!=set(fields) or r['type'] not in ['SPLIT','CASH_DIVIDEND'] or r['currency']!='CNY':raise ValueError('UNSUPPORTED_ACTION')
    r['announced_at']=utc(r['announced_at'])
    for k in ['record_date','ex_date','effective_date','pay_date']:day(r[k])
    if not r['record_date']<=r['ex_date']<=r['effective_date']<=r['pay_date'] or r['effective_date'] not in data['calendar'] or r['available_at']<r['announced_at']:raise ValueError('ACTION_DATES')
    ratio=number(r['split_ratio'],True);cash=number(r['cash_per_share'])
    if cash<0 or r['type']=='SPLIT' and (cash!=0 or ratio==1) or r['type']=='CASH_DIVIDEND' and (ratio!=1 or cash<=0):raise ValueError('ACTION_PARAMETERS')
 identities={}
 for action in data['actions']:
  identity=(action['instrument_id'],action['type'],action['source'],action['currency'])
  if action['action_id'] in identities and identities[action['action_id']]!=identity:raise ValueError('ACTION_IDENTITY_IMMUTABLE_USE_NEW_ID_CORRECTION')
  identities[action['action_id']]=identity
 for items in timelines.values():
  pairs=sorted(items)
  if any(a[1]>=b[1] for a,b in zip(pairs,pairs[1:])):raise ValueError('REVISION_ORDER')
 if not isinstance(corrections,list):raise ValueError("CORRECTION_LIST")
 old_ids=set();new_ids=set()
 for correction in corrections:
  if set(correction)!={'old_id','new_id','available_at'}:raise ValueError('CORRECTION_SCHEMA')
  if correction['old_id'] in old_ids or correction['new_id'] in new_ids:raise ValueError('CORRECTION_AMBIGUOUS')
  old_ids.add(correction['old_id']);new_ids.add(correction['new_id'])
  correction['available_at']=utc(correction['available_at'])
  actions={a['action_id']:a for a in data['actions']}
  if correction['old_id'] not in actions or correction['new_id'] not in actions or correction['old_id']==correction['new_id'] or actions[correction['new_id']]['available_at']!=correction['available_at']:raise ValueError('EXPLICIT_CORRECTION')
 if old_ids & new_ids:raise ValueError("CORRECTION_CHAIN_UNSUPPORTED")
 return data
