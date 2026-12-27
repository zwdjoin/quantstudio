"""Read-only experimental market routes. No Raw or Standard access is exposed."""
from datetime import date
from fastapi import HTTPException
from fastapi.responses import JSONResponse
from pfrt.datasets.experimental_real import ExperimentalStore, SCOPE, day, SYMBOL
from pfrt.indicators import calc
from .contracts import ExperimentalBarsResponse
from pfrt.datasets.validation_evidence import matrix, assess


def install(app, root, work, evidence_registry=None, source_registry=None, research_catalog=None,
            historical_event_dir=None, research_snapshot_dir=None):
    store = ExperimentalStore(root) if root is not None else None

    def require():
        if store is None:
            raise HTTPException(403, 'LOCAL_REAL_DISABLED')
        return store

    async def read(fn, version=None):
        require()
        def safe():
            try:
                if version is not None:
                    from pfrt.datasets.evidence_registry import Scope
                    require().manifest(version)
                    scope = Scope('TDX_LOCAL', 'experimental', version)
                    if not source_registry or 'TDX_LOCAL' not in source_registry.authorized_sources(scope, 'personal_local'):
                        raise PermissionError('LOCAL_REAL_AUTHORIZATION_UNKNOWN')
                return fn()
            except (ValueError, PermissionError, HTTPException): raise
            except Exception: raise RuntimeError('LOCAL_REAL_UNAVAILABLE') from None
        try: result = await work(safe)
        except PermissionError: raise HTTPException(403,'LOCAL_REAL_AUTHORIZATION_UNKNOWN') from None
        except RuntimeError: raise HTTPException(503,'LOCAL_REAL_UNAVAILABLE') from None
        return JSONResponse(result, headers={'Cache-Control':'no-store'})

    from .research_scopes import install as install_research_scopes
    install_research_scopes(app,read=read,require=require,registry=evidence_registry,
        sources=source_registry,catalog=research_catalog,snapshot_dir=research_snapshot_dir)

    @app.get('/api/v1/experimental/versions')
    async def versions():
        def load():
            s = require()
            return {'scope':SCOPE,'active':s.active(),'versions':[
                {k:m[k] for k in ('version','source','quality_status','pit_status','scope','imported_at','parent')} | {'symbols':sorted(m['identities'])}
                for m in s.versions()]}
        return await read(load)

    @app.get('/api/v1/experimental/securities')
    async def securities(version:str, q:str=''):
        if len(q)>100: raise HTTPException(422,'QUERY_INVALID')
        return await read(lambda: {'scope':SCOPE,'version':version,'rows':require().search(version,q)}, version)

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
        return await read(load, version)

    @app.get('/api/v1/experimental/quality')
    async def quality(version:str):
        def load():
            m=require().manifest(version)
            reports={s:{'input':r['input'],'accepted':r['accepted'],'rejected':len(r['rejected']),
                        'raw_version':r.get('raw_version',m['raw_version']),'source_file':r.get('source_file',s+'.day'),'reasons':r['rejected'],'zero_volume':r['zero_volume'],'zero_volume_runs':r.get('zero_volume_runs',[]),
                        'terminal_evidence':{k:v for k,v in r.get('terminal_evidence',{}).items() if k!='report_digest'}} for s,r in m['reports'].items()}
            return {'scope':SCOPE,'version':version,'source':m['source'],'raw_version':m['raw_version'],'raw_versions':m.get('raw_versions',[m['raw_version']]),
                    'quality_status':m['quality_status'],'pit_status':m['pit_status'],
                    'semantics':m['semantics'],'hypotheses':m['hypotheses'],'reports':reports,
                    'imported_at':m['imported_at'],'file_count':len(reports),
                    'input_records':sum(r['input'] for r in reports.values()),
                    'valid_records':sum(r['accepted'] for r in reports.values()),
                    'anomaly_records':sum(r['rejected'] for r in reports.values()),'missing_dates':'UNKNOWN'}
        return await read(load, version)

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
            return {k:m[k] for k in ('version','scope','source','format','raw_version','semantics','hypotheses','pit_status')} | {'raw_versions':m.get('raw_versions',[m['raw_version']]), 'symbols':{s:r.get('raw_version',m['raw_version']) for s,r in m['reports'].items()}}
        return await read(load, version)

    @app.get('/api/v1/experimental/trace')
    async def trace(version:str, symbol:str, trade_date:str):
        def load():
            d=day(trade_date)
            rows=require().query(version,symbol,d,d)
            if not rows: raise ValueError('RECORD_NOT_FOUND')
            return rows[0]
        return await read(load, version)

    @app.get('/api/v1/experimental/overview')
    async def overview(version:str):
        def load():
            m=require().manifest(version)
            rows=[]
            for symbol,r in m['reports'].items():
                bars=require().query(version,symbol)
                rows.append({'symbol':symbol,'name':m['identities'].get(symbol,{}).get('name',symbol),
                    'input':r['input'],'valid':r['accepted'],'anomalies':len(r['rejected']),
                    'duplicates':r.get('duplicates',sum(x['reason']=='DUPLICATE_DATE' for x in r['rejected'])),
                    'first_date':bars[0]['trade_date'] if bars else None,
                    'last_date':bars[-1]['trade_date'] if bars else None,'missing_dates':'UNKNOWN',
                    'source':m['source'],'source_file':r.get('source_file',symbol+'.day'),'raw_version':r.get('raw_version',m['raw_version']),
                    'version':version,'quality_status':'EXPERIMENTAL'})
            return {'scope':SCOPE,'version':version,'rows':rows,'total':len(rows),
                    'input':sum(r['input'] for r in rows),'valid':sum(r['valid'] for r in rows),
                    'anomalies':sum(r['anomalies'] for r in rows),'import_failures':m.get('import_failures',{})}
        return await read(load, version)

    @app.get('/api/v1/experimental/semantics')
    async def semantics(version:str):
        return await read(lambda: {'version':version,'fields':matrix(require().manifest(version))}, version)

    @app.get('/api/v1/experimental/admission')
    async def admission(version:str):
        return await read(lambda: assess(require().manifest(version)), version)

    @app.get('/api/v1/experimental/evidence-center')
    async def evidence_center(version:str, symbol:str|None=None, market:str|None=None, source:str|None=None):
        from pfrt.datasets.validation_evidence import assess_standardization
        return await read(lambda: assess_standardization(require().manifest(version), symbol=symbol, market=market,
                                               source=source, registry=evidence_registry, sources=source_registry, research=research_catalog))

    @app.get('/api/v1/experimental/calendar-coverage')
    async def calendar_coverage(version:str, symbol:str):
        from pfrt.datasets.evidence_registry import Scope
        def load():
            if not SYMBOL.fullmatch(symbol): raise ValueError('QUERY_INVALID')
            manifest = require().manifest(version)
            rows = require().query(version, symbol)
            scope = Scope('TDX_LOCAL', 'experimental', version)
            # Listing dates require separate verified identity evidence.
            allowed = source_registry.authorized_sources(scope, 'personal_local') if source_registry else {}
            reports = research_catalog.calendar_coverage(scope, rows, symbol, None,
                        authorized_sources=allowed) if research_catalog else []
            return {'version': version, 'symbol': symbol, 'reports': reports,
                    'listing_status': reports[0]['listing_status'] if reports else 'UNKNOWN'}
        return await read(load, version)

    @app.get('/api/v1/experimental/security-history')
    async def security_history(version:str, symbol:str, start:str, end:str,
                               fields:str='open,close', price_basis:str='RAW', require_pit:bool=False,
                               previous_version:str|None=None):
        from pfrt.datasets.evidence_registry import Scope
        from pfrt.datasets.security_history import evaluate_security_history
        from pfrt.datasets.official_event_sources import load_candidates, candidate_view
        if not SYMBOL.fullmatch(symbol) or len(fields)>100:
            raise HTTPException(422,'QUERY_INVALID')
        exchange={'sh':'XSHG','sz':'XSHE','bj':'XBSE'}[symbol[:2]]
        def review(v):
            require().manifest(v)
            scope=Scope('TDX_LOCAL','experimental',v)
            if not source_registry or 'TDX_LOCAL' not in source_registry.authorized_sources(scope,'personal_local'):
                raise PermissionError('LOCAL_REAL_AUTHORIZATION_UNKNOWN')
            allowed=source_registry.authorized_sources(scope,'research_backtest') if source_registry else {}
            events,coverages=research_catalog.security_history_evidence(scope) if research_catalog else ([],[])
            return evaluate_security_history(instrument=symbol,exchange=exchange,version=v,start=start,end=end,
                fields=fields.split(','),price_basis=price_basis,events=events,coverages=coverages,
                scope=scope,registry=evidence_registry,sources=allowed,require_pit=require_pit)
        def load():
            current=review(version)
            candidates=candidate_view(load_candidates(historical_event_dir),exchange,symbol[2:],start,end) if historical_event_dir else []
            comparison=None
            if previous_version:
                previous=review(previous_version)
                comparison={'previous_sha256':previous['sha256'],'current_sha256':current['sha256'],
                    'changes':{k:{'previous':previous['dimensions'][k],'current':v}
                        for k,v in current['dimensions'].items() if previous['dimensions'][k]!=v}}
            return {'review':current,'candidate_notices':candidates,'comparison':comparison,
                    'candidate_identity_binding':'SOURCE_CODE_ONLY'}
        try:return await read(load,version)
        except (ValueError,TypeError):raise HTTPException(422,'HISTORY_QUERY_INVALID') from None

    def replay_version(version, as_of, business_date, pool_id):
        from pfrt.datasets.evidence_registry import Scope
        from pfrt.datasets.pit_replay import replay
        require().manifest(version)
        if not evidence_registry or not source_registry or not research_catalog:
            raise PermissionError('REPLAY_AUTHORIZATION_UNKNOWN')
        scope = Scope('TDX_LOCAL', 'experimental', version)
        allowed = source_registry.authorized_sources(scope, 'research_backtest')
        if not allowed:
            raise PermissionError('REPLAY_AUTHORIZATION_UNKNOWN')
        return replay(research_catalog.replay_records(scope), scope=scope, registry=evidence_registry,
                      authorized_sources=allowed, as_of=as_of, business_date=business_date,
                      pool_id=pool_id, formula_version='ma-close-v1', factor_runs=research_catalog.factor_runs(scope))

    async def replay_read(fn):
        try:
            return await read(fn)
        except PermissionError:
            raise HTTPException(403, 'REPLAY_AUTHORIZATION_UNKNOWN') from None

    @app.get('/api/v1/experimental/historical-backtest')
    async def historical_backtest(version: str, run_id: str):
        from pfrt.datasets.evidence_registry import Scope
        from pfrt.datasets.historical_backtest import historical_backtest as execute
        if not run_id or len(run_id) > 128:
            raise HTTPException(422, 'QUERY_INVALID')
        def load():
            require().manifest(version)
            if not evidence_registry or not source_registry or not research_catalog:
                raise PermissionError('REPLAY_AUTHORIZATION_UNKNOWN')
            scope = Scope('TDX_LOCAL', 'experimental', version)
            allowed = source_registry.authorized_sources(scope, 'research_backtest')
            if not allowed:
                raise PermissionError('REPLAY_AUTHORIZATION_UNKNOWN')
            spec = research_catalog.backtest_run(scope, run_id)
            return execute(spec=spec, records=research_catalog.replay_records(scope),
                scope=scope, registry=evidence_registry, authorized_sources=allowed)
        return await replay_read(load)

    @app.get('/api/v1/experimental/pit-replay')
    async def pit_replay(version:str, as_of:str, business_date:str, pool_id:str):
        return await replay_read(lambda: replay_version(version, as_of, business_date, pool_id))

    @app.get('/api/v1/experimental/pit-replay/compare')
    async def compare_pit_replay(version:str, previous_version:str, as_of:str, business_date:str, pool_id:str):
        from pfrt.datasets.pit_replay import compare_replays
        def load():
            previous = replay_version(previous_version, as_of, business_date, pool_id)
            current = replay_version(version, as_of, business_date, pool_id)
            return compare_replays(previous, current)
        return await replay_read(load)

    @app.get('/api/v1/experimental/standard-preview')
    async def standard_preview(version:str, record_id:str):
        from pfrt.datasets.evidence_registry import Scope
        from pfrt.datasets.standard_preview import preview_bar
        def load():
            require().manifest(version)
            if not evidence_registry or not source_registry or not research_catalog:
                raise PermissionError('PREVIEW_AUTHORIZATION')
            scope = Scope('TDX_LOCAL', 'experimental', version)
            allowed = source_registry.authorized_sources(scope, 'conversion')
            if not allowed:
                raise PermissionError('PREVIEW_AUTHORIZATION')
            records = [r for r in research_catalog.replay_records(scope) if r.get('record_id') == record_id]
            if len(records) != 1:
                raise ValueError('PREVIEW_RECORD_UNKNOWN')
            return preview_bar(records[0], scope=scope, registry=evidence_registry, authorized_sources=allowed)
        return await replay_read(load)
