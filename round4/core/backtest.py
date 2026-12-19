"""Configurable long-only next-session daily simulation; explicit synthetic rules."""
from decimal import Decimal as D, InvalidOperation
from pathlib import Path
from round3.core.hashing import sha256_file
import hashlib,json
from round4.core.indicators import VERSION
CODE_VERSION='m04-backtest-2'
def money(x):
 try:v=D(str(x))
 except InvalidOperation:raise ValueError('INVALID_MONEY')
 if not v.is_finite():raise ValueError('NONFINITE_MONEY')
 return v
def simulate(store,version,config):
 m=store.manifest(version);dates=m['calendar'];cash=money(config['initial_cash']);fee=money(config['fee_rate']);lot=config['lot'];hold={};last={};fills=[];rejects=[];curve=[];pending=[]
 if cash<=0 or not 0<=fee<=1 or type(lot) is not int or lot<=0:raise ValueError('INVALID_CONFIG')
 if config['rule_version']!='synthetic-long-only-v1':raise ValueError('UNSUPPORTED_RULES')
 signals=config['signals']
 for s in signals:
  if s['date'] not in dates or type(s['quantity']) is not int or s['quantity']==0 or s['quantity']%lot:raise ValueError('INVALID_SIGNAL')
 for index,date in enumerate(dates):
  # Raw executable prices. Same-day close is never used to fill earlier signals.
  bars={r['instrument_id']:r for r in store.query(version,'bars',date+'T23:59:59Z') if str(r['date'])==date}
  for a in m['corporate_actions']:
   if a['date']==date and a['instrument_id'] in hold:
    k=a['instrument_id'];cash+=hold[k]*money(a['dividend_per_share']);hold[k]*=money(a['split_ratio'])
    if k in last:last[k]/=money(a['split_ratio'])
  # Only shares held before the open are sellable under T+1.
  sellable=hold.copy()
  for s in pending:
   k=s['instrument_id'];r=bars.get(k);q=money(s['quantity']);reason=None
   if r is None:reason='MISSING_BAR'
   elif r['suspended']:reason='SUSPENDED'
   elif not r['listed'] or r['delisted']:reason='NOT_LISTED'
   elif q<0 and sellable.get(k,D(0)) < -q:reason='INSUFFICIENT_POSITION'
   # T+1 enforced by executing at most prior-date signals; no intraday generated orders.
   if reason is None:
    price=money(r['open']);value=q*price;cost=(abs(value)*fee).quantize(D("0.01"))
    if cash-value-cost<0:reason='INSUFFICIENT_CASH'
    else:
     if q<0:sellable[k]+=q
     cash-=value+cost;hold[k]=hold.get(k,D(0))+q;fills.append(dict(signal_date=s['date'],date=date,instrument_id=k,quantity=int(q),price=str(price),fee=str(cost),cash=format(cash,'.2f')))
   if reason:rejects.append(dict(signal=s,execution_date=date,reason=reason))
  for k,r in bars.items():
   if r['listed'] and not r['delisted'] and not r['suspended']:
    last[k]=money(r['close'])
  nav=cash+sum((q*last[k] for k,q in hold.items()),D(0));curve.append({'date':date,'cash':format(cash,'.2f'),'nav':format(nav,'.2f'),'positions':{k:str(q) for k,q in hold.items()},'stale_prices':[k for k,q in hold.items() if q and (k not in bars or bars[k]["delisted"] or bars[k]["suspended"] or not bars[k]["listed"])]})
  pending=[]
  for s in signals:
   if s['date']!=date:continue
   # signal data can only use records available at the signal cutoff.
   cutoff=date+'T23:59:59Z'
   available=store.query(version,'facts',cutoff,s['instrument_id'])
   if s.get('required_period') and not any(str(f['period_end'])==s['required_period'] for f in available):rejects.append(dict(signal=s,reason='PIT_FACT_UNAVAILABLE'));continue
   pending.append(s)
 for s in pending:rejects.append(dict(signal=s,reason='NO_NEXT_SESSION'))
 initial=money(config['initial_cash']);peak=initial;draw=D(0)
 for c in curve:
  v=money(c['nav']);peak=max(peak,v);draw=max(draw,(peak-v)/peak)
 return {'manifest':m,'config':config,'indicator_version':VERSION,'code_version':CODE_VERSION,'rule_version':config['rule_version'],'fills':fills,'rejects':rejects,'curve':curve,'final_nav':curve[-1]['nav'],'return':str(money(curve[-1]['nav'])/initial-1),'max_drawdown':str(draw),'code_hashes':{name:sha256_file(Path(__file__).with_name(name)) for name in ['backtest.py','indicators.py','data.py']},'config_hash':hashlib.sha256(json.dumps(config,sort_keys=True).encode()).hexdigest()}
