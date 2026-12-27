import importlib.util
from pathlib import Path
import sqlite3
import pytest

from pfrt.datasets.official_calendar import NOTICES, get_notice, compare_observations
from pfrt.datasets.historical_identity import import_notice, query_observations, parse_notice


def capture_module():
    path=Path(__file__).resolve().parents[3]/'scripts/acceptance/capture_calendar_notices.py'
    spec=importlib.util.spec_from_file_location('capture_calendar_notices',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def test_plans_are_scoped_and_never_observed():
    assert len(NOTICES)==6
    for exchange in ('XSHG','XSHE','XBSE'):
        n=get_notice(exchange,2025)
        assert [r['state'] for r in n.query('2025-01-27','2025-02-05')]==[
            'PLANNED_OPEN']+['PLANNED_HOLIDAY']*8+['PLANNED_OPEN']
        assert n.query('2024-12-31','2024-12-31')[0]['state']=='UNKNOWN'
        assert n.summary()['status']=='CANDIDATE'
    assert get_notice('UNKNOWN',2025) is None
    with pytest.raises(ValueError):n.query('2025-02-01','2025-01-01')


def test_missing_does_not_mean_suspended():
    n=get_notice('XSHE',2025)
    rows=compare_observations(n,'2025-01-02','2025-01-05',['2025-01-04'])
    assert [r['outcome'] for r in rows]==[
        'UNEXPLAINED_MISSING','UNEXPLAINED_MISSING','OBSERVED_ON_PLANNED_CLOSURE','PLANNED_CLOSED']
    assert compare_observations(n,'2025-01-02','2025-01-02',[],suspension_dates=['2025-01-02'])[0]['outcome']=='EVIDENCED_SUSPENSION'


def test_notice_parser_and_point_identity(tmp_path):
    tmp_path.chmod(0o700)
    body=('本所于2010年7月1日起调整融资融券标的证券名单'
          '<table><tr><th>证券代码</th><th>证券简称</th></tr>'
          '<tr><td>000099</td><td>示例证券</td><td>Y</td><td>Y</td><td>Y</td><td>Y</td></tr></table>').encode()
    path=tmp_path/'identity.sqlite'
    assert parse_notice(body)==(('000099','示例证券'),)
    assert import_notice(path,body)['observations']==1
    import_notice(path,body)
    result=query_observations(path,'XSHE','000099','2010-07-01')
    assert len(result['observations'])==1 and result['instrument_type']=='UNKNOWN'
    assert query_observations(path,'XSHE','000099','2010-07-02')['status']=='UNKNOWN'
    assert query_observations(path,'XSHG','000099','2010-07-01')['status']=='UNKNOWN'
    with sqlite3.connect(path) as db:assert db.execute('select count(*) from notices').fetchone()[0]==1
    assert path.stat().st_mode & 0o077==0
    with pytest.raises(ValueError):import_notice(path,body.replace(b'000099',b'bad'))


def test_transcription_parser_synthetic():
    parse=capture_module().extract_intervals
    body='一、休市安排（一）元旦：1月1日（星期三）休市。（二）春节：1月28日（星期二）至2月4日（星期二）休市。二、清算'.encode()
    assert parse(body,2025)==(('01-01','01-01'),('01-28','02-04'))
    with pytest.raises(ValueError):parse(b'no notice',2025)


def test_action_staging_never_admits(tmp_path):
    from pfrt.datasets.action_notice import stage_notice
    import json
    tmp_path.chmod(0o700)
    fields=dict(exchange='XSHE',code='000001',record_date='2025-01-02',
        ex_date='2025-01-03',cash_per_share='0.1',capitalization_per_share=None,
        published_date=None,evidence_fragments=['test notice'])
    args=dict(source='https://disc.static.szse.cn/test.pdf',pdf=b'%PDF-test',
              text='test notice',fields=fields,output=tmp_path/'candidate.json')
    assert stage_notice(**args)['admission'] is False
    record=json.loads(args['output'].read_text())
    assert record['available_at'] is None and record['instrument_id'] is None
    with pytest.raises(FileExistsError):stage_notice(**args)
    with pytest.raises(ValueError,match='ACTION_TEXT_EVIDENCE'):
        stage_notice(**(args|{'text':'different'}))
    with pytest.raises(ValueError,match='ACTION_SOURCE'):
        stage_notice(**(args|{'source':'https://example.com/test.pdf'}))


def test_dependency_proofs_fail_closed():
    from pfrt.datasets.historical_backtest import evaluate_dependencies
    class Registry:
        def verified(self,scope,kind,subject):
            if subject=='good':
                return {'details':dict(complete=True,instrument='i',start='2025-01-01',
                    end='2025-01-03',source_id='s',source_version='v')}
    args=dict(instrument='i',start='2025-01-01',end='2025-01-03',
              scope=None,registry=Registry(),authorized_sources={'s':'v'})
    assert evaluate_dependencies({'CALENDAR':'good','ACTION':'missing'},**args)=={
        'CALENDAR':True,'ACTION':False}
    assert not evaluate_dependencies({'CALENDAR':'good'},**(args|{'instrument':'other'}))['CALENDAR']
    with pytest.raises(ValueError):evaluate_dependencies({'UNKNOWN':'good'},**args)


def test_calendar_api_auth_and_bounds():
    import asyncio
    path=Path(__file__).resolve().parents[1]/'market/test_api.py'
    spec=importlib.util.spec_from_file_location('market_api_fixture',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    async def check():
        case=module.MarketAPI('test_native_web_authentication_boundaries')
        await case.asyncSetUp()
        try:
            path='/api/v1/data-center/calendar-plans'
            assert (await case.request(path,auth=''))[0]==401
            status,body,_=await case.request(path)
            assert status==200 and len(body['items'])==6
            status,body,_=await case.request(path+'/XBSE/2025?start=2025-01-27&end=2025-02-05')
            assert status==200 and not body['actual_sessions_verified']
            assert body['coverage']['PLANNED_HOLIDAY']==8
            assert (await case.request(path+'/XBSE/2025?start=2025-02-05&end=2025-01-27'))[0]==422
            assert (await case.request(path+'/XBSE/2000?start=2000-01-01&end=2000-01-02'))[0]==404
            assert (await case.request('/api/v1/data-center/historical-identity?exchange=XSHE&code=000001&on=2010-07-01'))[0]==404
        finally:
            await case.asyncTearDown()
    asyncio.run(check())


def test_suspension_staging_is_not_a_verified_interval(tmp_path):
    from pfrt.datasets.suspension_notice import stage_suspension
    import json
    tmp_path.chmod(0o700)
    fields=dict(exchange='XSHE',code='000099',state='SUSPENDED',effective_date='2025-01-02',
                reason='test',evidence_fragments=['test notice'])
    args=dict(source='https://www.szse.cn/test',document=b'test',text='test notice',
              fields=fields,output=tmp_path/'candidate.json')
    assert stage_suspension(**args)['admission'] is False
    record=json.loads(args['output'].read_text())
    assert record['available_at'] is None and record['instrument_id'] is None
    with pytest.raises(ValueError):stage_suspension(**(args|{'text':'other'}))
