"""Read-only experimental market routes. No Raw or Standard access is exposed."""
from datetime import date
from fastapi import HTTPException
from fastapi.responses import JSONResponse
from pfrt.datasets.experimental_real import ExperimentalStore, SCOPE, day, SYMBOL
from pfrt.indicators import calc
from .contracts import ExperimentalBarsResponse


def install(app, root, work):
    store = ExperimentalStore(root) if root is not None else None

    def require():
        if store is None:
            raise HTTPException(403, 'LOCAL_REAL_DISABLED')
        return store

    async def read(fn):
        require()
        def safe():
            try: return fn()
            except ValueError: raise
            except Exception: raise RuntimeError('LOCAL_REAL_UNAVAILABLE') from None
        try: result = await work(safe)
        except RuntimeError: raise HTTPException(503,'LOCAL_REAL_UNAVAILABLE') from None
        return JSONResponse(result, headers={'Cache-Control':'no-store'})

    @app.get('/api/v1/experimental/versions')
    async def versions():
        def load():
            s = require()
            return {'scope':SCOPE,'active':s.active(),'versions':[
                {k:m[k] for k in ('version','source','quality_status','pit_status','scope','imported_at','parent')}
                for m in s.versions()]}
        return await read(load)

    @app.get('/api/v1/experimental/securities')
    async def securities(version:str, q:str=''):
        if len(q)>100: raise HTTPException(422,'QUERY_INVALID')
        return await read(lambda: {'scope':SCOPE,'version':version,'rows':require().search(version,q)})

    @app.get('/api/v1/experimental/bars',response_model=ExperimentalBarsResponse)
    async def bars(version:str, symbol:str, start:str='0001-01-01', end:str='9999-12-31'):
        def load():
            s = require()
            if day(start)>day(end) or not SYMBOL.fullmatch(symbol): raise ValueError('QUERY_INVALID')
            # Warm up causal windows before the requested start. Future rows are never read.
            rows = s.query(version,symbol,end=end)
            closes = [float(r['close']) for r in rows]
            averages = {f'ma{n}':calc('MA',closes,n) for n in (5,10,20)}
            result = []
            for i,r in enumerate(rows):
                if r['trade_date'] < start: continue
                result.append({k:v for k,v in r.items() if k!='raw'} | {'source_row':r['raw']['source_row'],
                    } | {k:values[i] for k,values in averages.items()})
            m=s.manifest(version)
            return {'scope':SCOPE,'version':version,'source':m['source'],'quality_status':'EXPERIMENTAL',
                    'pit_status':'UNKNOWN','semantics':m['semantics'],'hypotheses':m['hypotheses'],
                    'window':'observed daily bars; full window required','rows':result}
        return await read(load)

    @app.get('/api/v1/experimental/quality')
    async def quality(version:str):
        def load():
            m=require().manifest(version)
            reports={s:{'input':r['input'],'accepted':r['accepted'],'rejected':len(r['rejected']),
                        'raw_version':r.get('raw_version',m['raw_version']),'reasons':r['rejected'],'zero_volume':r['zero_volume'],'zero_volume_runs':r.get('zero_volume_runs',[]),
                        'terminal_evidence':{k:v for k,v in r.get('terminal_evidence',{}).items() if k!='report_digest'}} for s,r in m['reports'].items()}
            return {'scope':SCOPE,'version':version,'source':m['source'],'raw_version':m['raw_version'],
                    'quality_status':m['quality_status'],'pit_status':m['pit_status'],
                    'semantics':m['semantics'],'hypotheses':m['hypotheses'],'reports':reports,
                    'imported_at':m['imported_at'],'file_count':len(reports),
                    'input_records':sum(r['input'] for r in reports.values()),
                    'valid_records':sum(r['accepted'] for r in reports.values()),
                    'anomaly_records':sum(r['rejected'] for r in reports.values()),'missing_dates':'UNKNOWN'}
        return await read(load)

    @app.get('/api/v1/experimental/latest',response_model=ExperimentalBarsResponse)
    async def latest(version:str, symbol:str):
        # Reuse the same admitted store and causal indicator calculation.
        response = await bars(version,symbol)
        import json
        result=json.loads(response.body)
        result['rows']=result['rows'][-1:]
        return JSONResponse(result,headers={'Cache-Control':'no-store'})

    @app.get('/api/v1/experimental/source')
    async def source(version:str):
        def load():
            m=require().manifest(version)
            return {k:m[k] for k in ('version','scope','source','format','raw_version','semantics','hypotheses','pit_status')}
        return await read(load)

    @app.get('/api/v1/experimental/trace')
    async def trace(version:str, symbol:str, trade_date:str):
        def load():
            d=day(trade_date)
            rows=require().query(version,symbol,d,d)
            if not rows: raise ValueError('RECORD_NOT_FOUND')
            return rows[0]
        return await read(load)
