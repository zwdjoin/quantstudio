from pathlib import Path
import sys,json,datetime
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'fixtures/financial_golden'));from center_fixture import fixture
from pfrt.datasets.center import Center
from zoneinfo import ZoneInfo

def prepare(root,count=10000,history=10000):
 root=Path(root);root.mkdir(parents=True,exist_ok=True);data=fixture(count,3)
 dates=[];date=datetime.date(2024,1,4)
 while len(dates)<history:
  if date.weekday()<5:dates.append(date.isoformat())
  date-=datetime.timedelta(days=1)
 dates.reverse();data['calendar']=dates;data['sessions']={d:[['09:30:00','11:30:00'],['13:00:00','15:00:00']] for d in dates}
 for x in data['master']:x['listed_on']=dates[0]
 for i in range(min(2,count)):
  ident=data['instruments'][i]
  for j,date in enumerate(dates[:-3]):
   price=10+i+j%200;event=datetime.datetime.fromisoformat(date+'T15:00:00').replace(tzinfo=ZoneInfo('Asia/Shanghai')).astimezone(ZoneInfo('UTC')).isoformat();available=(datetime.datetime.fromisoformat(event)+datetime.timedelta(minutes=1)).isoformat();data['market_bar'].append(dict(instrument_id=ident,period='1d',trade_date=date,open=str(price),high=str(price+1),low=str(price-1),close=str(price),volume='100',turnover=str(price*100),status='TRADING',source=data['source'],currency='CNY',quality='VALID',event_time=event,available_at=available,revision=1));data['factors'].append(dict(instrument_id=ident,trade_date=date,value='1',source=data['source'],event_time=event,available_at=available,revision=1))
 center=Center(root/'data');version=center.publish_request(data,'m12-synthetic-input-v1');return dict(version=version,instruments=count,persisted_bars=len(data['market_bar']),persisted_factors=len(data['factors']),full_history_instruments=min(2,count),full_history_bars_each=history,other_instruments_bars_each=3,synthetic=True)
if __name__=='__main__':print(json.dumps(prepare(sys.argv[1]),indent=2))
