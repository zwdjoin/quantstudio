import importlib
import sys

import pytest
from fastapi.testclient import TestClient

from round4.core.data import Store, fixture
from round4.core.backtest import simulate
from round4.core.research import screen


def test_sellable_shares(tmp_path):
    store = Store(tmp_path)
    version = store.publish(fixture())
    signals = [dict(date='2024-01-02', instrument_id='SYN00000', quantity=q)
               for q in (10, -10)]
    config = dict(signals=signals, fee_rate=0, initial_cash=1000, lot=1,
                  rule_version='synthetic-long-only-v1')
    result = simulate(store, version, config)
    assert [f['quantity'] for f in result['fills']] == [10]
    assert result['rejects'][0]['reason'] == 'INSUFFICIENT_POSITION'
    assert result['curve'][2]['stale_prices'] == ['SYN00000']
    assert result['curve'][2]['nav'] == '1000.00'


def test_screen_cutoff_and_gaps(tmp_path):
    store = Store(tmp_path)
    data = fixture()
    day = '2024-01-05'
    bar = next(r for r in data['bars'] if r['instrument_id']=='SYN00002' and r['date']==day)
    data['bars'].append(dict(bar, available_at='2024-01-08T16:00:00Z',
                             revision=2, close=10, low=10))
    version = store.publish(data)
    assert screen(store, version, day, 3)['matches'] == [
        dict(instrument_id='SYN00002', close=15, ma=14)]
    assert screen(store, version, '2024-01-08', 3)['matches'] == [
        dict(instrument_id='SYN00002', close=16, ma=(14 + 10 + 16) / 3)]
    with pytest.raises(ValueError):
        screen(store, version, day, 0)


def test_session_and_recovery(tmp_path, monkeypatch):
    monkeypatch.setenv('PFRT_M04_DATA', str(tmp_path))
    monkeypatch.setenv('PFRT_M04_TOKEN', 'test-session')
    headers = {'origin':'http://127.0.0.1:5184', 'authorization':'Bearer test-session'}

    def start():
        monkeypatch.delitem(sys.modules, 'round4.api', raising=False)
        api = importlib.import_module('round4.api')
        return TestClient(api.app, base_url='http://127.0.0.1:8784',
                          headers=headers), api.version

    client, version = start()
    indicator = client.post('/api/v1/indicators/evaluate', json=dict(
        version=version, instrument_id='SYN00000', formula='MA(C,3)'))
    assert indicator.status_code == 200
    assert indicator.json()['values'] == [None, None, 11, 12, 13, 14]
    assert indicator.json()['indicator_version'] == 'm04.2'
    assert client.post('/api/v1/indicators/evaluate', json=dict(
        version=version, instrument_id='SYN00000', formula='REFX(C,1)')
    ).json()['code'] == 'FUTURE_FUNCTION_DETECTED:REFX'
    assert client.post('/api/v1/indicators/evaluate', json=dict(
        version='stale', instrument_id='SYN00000', formula='MA(C,3)')
    ).status_code == 409
    assert client.post('/api/v1/indicators/evaluate', json=dict(
        version=version, instrument_id='NOT-FOUND', formula='MA(C,3)')
    ).status_code == 404
    path = '/api/v1/research'
    args = dict(version=version, date='2024-01-05', window=3, instrument_id='SYN00002',
                quantity=10, fee_bps=10, initial_cash=1000)
    assert client.post(path,json=dict(args,instrument_id='SYN00001')).status_code == 422
    assert client.post(path,json=dict(args,quantity=True)).status_code == 422
    assert client.get('/api/v1/runs').json() == []
    run = client.post(path,json=args).json()
    result = run['result']
    assert result['final_nav'] == '999.84'
    assert result['curve'][-1]['stale_prices'] == ['SYN00002']
    assert result['fills'][0]['fee'] == '0.16'
    assert result['fills'][0]['date'] == '2024-01-08'
    other, new_version = start()
    assert new_version != version
    assert other.post(path,json=args).status_code == 409
    url = '/api/v1/runs/'+run['run_id']
    assert other.get(url,headers={'authorization':''}).status_code == 401
    assert other.get(url,headers={'origin':'https://example.org'}).status_code == 401
    assert other.get(url).json() == run
