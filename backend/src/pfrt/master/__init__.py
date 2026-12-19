"""Versioned security master, independent of vendor identifiers."""
import re
from datetime import datetime,time
from zoneinfo import ZoneInfo
from pfrt.datasets.model import ID,day

SESSION_TIME = re.compile(r"[0-9]{2}:[0-9]{2}(?::[0-9]{2}(?:[.][0-9]{1,6})?)?")


def validate_master(data):
 issuers=data['issuers'];master=data['master'];sessions=data['sessions']
 if len({x['issuer_id'] for x in issuers})!=len(issuers) or any(not ID.fullmatch(x['issuer_id']) for x in issuers):raise ValueError('ISSUER_KEY')
 if any(set(x)!={'issuer_id','name'} or type(x['name']) is not str or not x['name'] for x in issuers):raise ValueError('ISSUER_SCHEMA')
 issuer_ids={x['issuer_id'] for x in issuers};ids=set();aliases={}
 for x in master:
  if set(x)!={'instrument_id','issuer_id','exchange','market','asset_type','timezone','listed_on','delisted_on','aliases'}:raise ValueError('MASTER_SCHEMA')
  if not x['instrument_id'].startswith('INS_') or x['instrument_id'] in ids or x['issuer_id'] not in issuer_ids:raise ValueError('MASTER_KEY')
  ids.add(x['instrument_id'])
  if x['exchange'] not in ['XSHG','XSHE'] or x['market']!='CN' or x['asset_type']!='equity':raise ValueError('UNSUPPORTED_MARKET_ASSET')
  if x['timezone']!='Asia/Shanghai':raise ValueError('MARKET_TIMEZONE')
  day(x['listed_on'])
  if x['delisted_on'] is not None and day(x['delisted_on'])<=x['listed_on']:raise ValueError('LISTING_PERIOD')
  if not x['aliases']:raise ValueError('ALIASES_REQUIRED')
  for a in x['aliases']:
   if set(a)!={'code','name','valid_from','valid_to'}:raise ValueError('ALIAS_SCHEMA')
   day(a['valid_from'])
   if a['valid_to'] is not None and day(a['valid_to'])<=a['valid_from']:raise ValueError('ALIAS_PERIOD')
   if type(a['code']) is not str or type(a['name']) is not str or not a['code'] or not a['name']:raise ValueError('ALIAS_CODE_NAME')
   aliases.setdefault((x['exchange'],a['code']),[]).append((a['valid_from'],a['valid_to'] or '9999-12-31'))
 for intervals in aliases.values():
  ordered=sorted(intervals)
  if any(a[1]>b[0] for a,b in zip(ordered,ordered[1:])):raise ValueError('ALIAS_OVERLAP')
 if ids!=set(data['instruments']):raise ValueError('MASTER_INSTRUMENT_SET')
 if set(sessions)!=set(data['calendar']):raise ValueError('SESSION_CALENDAR')
 for d,parts in sessions.items():
  previous=None
  if not isinstance(parts, list):
   raise ValueError("SESSION_FORMAT")
  for pair in parts:
   if not isinstance(pair, list) or len(pair) != 2 or not all(
       isinstance(value, str) and SESSION_TIME.fullmatch(value) for value in pair
   ):
    raise ValueError("SESSION_FORMAT")
   opening, closing = pair
   o=time.fromisoformat(opening);c=time.fromisoformat(closing)
   if o.tzinfo is not None or c.tzinfo is not None or o>=c or previous is not None and o<previous:raise ValueError('SESSION_ORDER')
   previous=c
  if not parts:raise ValueError('EMPTY_SESSION')
 return data
class Master:
 def __init__(self,manifest):self.data=manifest
 def instruments(self,on):
  day(on);return [dict(x,status='NOT_LISTED' if on<x['listed_on'] else 'DELISTED' if x['delisted_on'] and on>=x['delisted_on'] else 'LISTED') for x in self.data['master']]
 def resolve(self,exchange,code,on):
  day(on);matches=[x['instrument_id'] for x in self.data['master'] for a in x['aliases'] if x['exchange']==exchange and a['code']==code and a['valid_from']<=on and (a['valid_to'] is None or on<a['valid_to'])]
  if len(matches)!=1:raise ValueError('UNKNOWN_OR_AMBIGUOUS_ALIAS')
  return matches[0]
 def adjacent(self,on,direction):
  day(on)
  if direction not in ['previous','next']:raise ValueError('DIRECTION')
  dates=[d for d in self.data['calendar'] if d<on] if direction=='previous' else [d for d in self.data['calendar'] if d>on]
  return (max(dates) if direction=='previous' else min(dates)) if dates else None
 def close_utc(self,on):
  return datetime.fromisoformat(on+'T'+self.data['sessions'][on][-1][1]).replace(tzinfo=ZoneInfo('Asia/Shanghai')).astimezone(ZoneInfo('UTC'))
