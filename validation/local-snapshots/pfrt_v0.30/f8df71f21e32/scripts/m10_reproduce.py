"""Isolated historical defect probes; never imported by formal application."""
from pathlib import Path
import sys,math,json,tempfile,random
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from round4.core.indicators import calc
from round4.core.data import Store,fixture
from round4.core.backtest import simulate
cases=[]
def case(id,fn):
    try:actual=fn();cases.append(dict(id=id,status='PASS',actual=actual))
    except Exception as e:cases.append(dict(id=id,status='FAIL',observed=str(e),type=type(e).__name__))
def ma():
    a=calc('MA',[1e16,1,1],2);assert a[-1]==1,{'actual':a[-1],'expected':1};return a
case('repro_ma_precision',ma)
for name in ['HHV','LLV']:
    def probe(name=name):
        x=calc(name,[1e308,1e308],2);assert x[-1]==1e308;return x
    case('repro_extrema_'+name,probe)
def random_probe():
    rng=random.Random(1729);x=[rng.choice([1e16,-1e16,1.,.001,2.]) for _ in range(10000)];a=calc('MA',x,11)
    errors=[abs(a[i]-math.fsum(x[i-10:i+1])/11) for i in range(10,len(x))];worst=max(errors);assert worst<=1e-10,{'max_abs_error':worst,'threshold':1e-10};return worst
case('repro_random',random_probe)
def bad_data(kind):
    with tempfile.TemporaryDirectory() as td:
        data=fixture()
        if kind=='calendar':data['calendar']=list(reversed(data['calendar']))+[data['calendar'][0]]
        if kind=='fact_source':data['facts'][0]['source']='UNVERIFIED'
        if kind=='action':data['corporate_actions'][0]['split_ratio']=-2
        try:Store(td).publish(data)
        except ValueError:return 'rejected'
        raise AssertionError('invalid '+kind+' was published')
for kind in ['calendar','fact_source','action']:case('repro_'+kind,lambda kind=kind:bad_data(kind))
def cache_probe():
    import round4.core.data as mod
    original=mod.sha256_file;calls=[]
    with tempfile.TemporaryDirectory() as td:
        s=Store(td);v=s.publish(fixture())
        def spy(p):calls.append(str(p));return original(p)
        mod.sha256_file=spy
        try:s.query(v,'bars');s.query(v,'bars')
        finally:mod.sha256_file=original
    assert len(calls)<=2,{'hash_file_reads':len(calls),'expected_at_most':2};return len(calls)
case('repro_integrity_cache',cache_probe)
def config(signals):return dict(initial_cash=10000,fee_rate=0,lot=1,rule_version='synthetic-long-only-v1',signals=signals)
def t1():
    with tempfile.TemporaryDirectory() as td:
        s=Store(td);v=s.publish(fixture());a=simulate(s,v,config([dict(date='2024-01-02',instrument_id='SYN00000',quantity=q) for q in [10,-10]]))
        assert len(a['fills'])==1 and a['rejects'],{'executed_quantities':[x['quantity'] for x in a['fills']],'expected':'same execution day sell rejected'}
case('repro_t_plus_one',t1)
def revision():
    with tempfile.TemporaryDirectory() as td:
        s=Store(td);data=fixture();row=dict(data['bars'][1]);row.update(open=99.,high=100.,revision=2,available_at='2024-01-03T20:00:00Z');data['bars'].append(row);v=s.publish(data)
        a=simulate(s,v,config([dict(date='2024-01-02',instrument_id='SYN00000',quantity=10)]));p=float(a['fills'][0]['price']);assert p==11.,{'actual_price':p,'expected':11.,'revision_available_after_fill':True}
case('repro_fill_revision',revision)
Path(sys.argv[1]).write_text(json.dumps(dict(scope='historical M0.4 defects; FAIL means open defect reproduced, not hidden by xfail',cases=cases),indent=2))
