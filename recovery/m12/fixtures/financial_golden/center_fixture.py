"""Explicit synthetic A-share-shaped daily inputs, not actual prices/disclosures."""
from datetime import date,timedelta

def fixture(instruments=3,days=5):
 dates=[];d=date(2024,1,2)
 while len(dates)<days:
  if d.weekday()<5:dates.append(d.isoformat())
  d+=timedelta(days=1)
 data=dict(calendar=dates,instruments=[],source='synthetic-m11',license='project-test-only',facts=[],actions=[],master=[],issuers=[],sessions={d:[['09:30:00','11:30:00'],['13:00:00','15:00:00']] for d in dates},market_bar=[],factors=[])
 for i in range(instruments):
  ident='INS_SYN_%05d'%i;issuer='ISS_SYN_%05d'%i;data['instruments'].append(ident);data['issuers'].append(dict(issuer_id=issuer,name='Synthetic issuer '+str(i)))
  data['master'].append(dict(instrument_id=ident,issuer_id=issuer,exchange='XSHG',market='CN',asset_type='equity',timezone='Asia/Shanghai',listed_on=dates[0],delisted_on=None,aliases=[dict(code='SYN%05d'%i,name='Synthetic '+str(i),valid_from=dates[0],valid_to=None)]))
  for j,d in enumerate(dates):
   event=d+'T07:00:00Z';price=str(10+i+j)
   data['market_bar'].append(dict(instrument_id=ident,period='1d',trade_date=d,open=price,high=str(11+i+j),low=str(9+i+j),close=price,volume='100',turnover=str((10+i+j)*100),status='TRADING',source=data['source'],currency='CNY',quality='VALID',event_time=event,available_at=d+'T07:01:00Z',revision=1))
   data['factors'].append(dict(instrument_id=ident,trade_date=d,value='1' if j<2 else '2',source=data['source'],event_time=event,available_at=d+'T07:01:00Z',revision=1))
  for scope in ['consolidated','parent']:
   data['facts'].append(dict(instrument_id=ident,issuer_id=issuer,period_end='2023-12-31',period_type='annual',accounting='CAS',statement='income',scope=scope,field='revenue',value=None if i==1 else '1234.125',currency='CNY',unit='CNY_1000',source=data['source'],event_time='2023-12-31T15:59:59Z',published_at=dates[0]+'T00:00:00Z',available_at=dates[0]+'T00:01:00Z',revision=1))
 data['actions']=[dict(action_id='SYN_DIV',instrument_id=data['instruments'][0],type='CASH_DIVIDEND',announced_at=dates[0]+'T00:00:00Z',record_date=dates[0],ex_date=dates[1],effective_date=dates[1],pay_date=dates[2],split_ratio='1',cash_per_share='0.25',source=data['source'],currency='CNY',event_time=dates[0]+'T00:00:00Z',available_at=dates[0]+'T00:01:00Z',revision=1)]
 return data
