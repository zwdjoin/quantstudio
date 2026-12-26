"""Scoped evidence and admission assessment for experimental TDX snapshots.

Evidence describes observations. No result from this module grants publication.
"""
from datetime import datetime, timezone

STATUS = ('VERIFIED', 'PARTIALLY_VERIFIED', 'UNKNOWN', 'CONFLICTED')
LICENSE_USES = ('personal_local','research_backtest','persistence','conversion','backup',
                'device_sync','external_publication','commercial','third_party')
PIT_RISKS = ('historical_backfill','historical_revisions','first_available_time',
             'corporate_actions','survivorship_bias','historical_identity','adjustment_lookahead')


def matrix(manifest):
    result={}
    for symbol,report in manifest['reports'].items():
        terminal=report.get('terminal_evidence',{})
        checks=terminal.get('comparisons',[])
        identity=manifest['identities'].get(symbol,{})
        entries={}
        descriptions={
            'open':'候选日线开盘价格','high':'候选日线最高价格','low':'候选日线最低价格',
            'close':'候选日线收盘价格','volume':'候选日线成交量',
            'turnover':'候选日线成交额','trade_date':'候选交易日期',
            'price_adjustment':'价格复权及其他变换状态','timezone':'交易日时区及归属',
            'available_at':'历史首次可用时间'}
        for field,description in descriptions.items():
            field_checks=[c for c in checks if field in c.get('fields_match',{})]
            matches=[c['fields_match'][field] for c in field_checks]
            sample_dates=[c.get('trade_date',c.get('date')) for c in field_checks]
            status=('CONFLICTED' if False in matches else 'PARTIALLY_VERIFIED' if matches else 'UNKNOWN')
            entries[field]={'field':field,'description':description,'unit':'UNKNOWN',
                'precision':'UNKNOWN','market':symbol[:2].upper(),'security_type':'A_SHARE',
                'status':status,'sources':['THS display comparison; display mode not independently verified'] if matches else [],
                'sample_dates':sample_dates,
                'method':'display tolerance comparison' if matches else 'no sufficient evidence',
                # Import time is only the local recording time, not when THS evidence was observed.
                'recorded_at':manifest.get('imported_at'),
                'evidence_date':None,
                'unresolved':['historical and cross-market semantics','official specification and authorization']}
            refs=terminal.get('references',[])
            if matches and refs:
                entries[field]['display_decimals']=[r.get('display_decimals',{}).get(field) for r in refs]
                entries[field]['display_units']=terminal.get('display_units',{}).get(
                    'price' if field in ('open','high','low','close') else field,'UNKNOWN')
        result[symbol]=entries
    return result


def assess(manifest):
    fields=matrix(manifest)
    dimensions={}
    for symbol,entries in fields.items():
        report=manifest['reports'][symbol]
        conflicts=[k for k,v in entries.items() if v['status']=='CONFLICTED']
        dimensions[symbol]={
            'integrity':{'status':'PARTIALLY_VERIFIED','evidence':'Raw partition integrity and candidate checks',
                         'unresolved':['independent trading calendar','historical identity']},
            'semantics':{'status':'CONFLICTED' if conflicts else 'PARTIALLY_VERIFIED'
                         if any(v['status']=='PARTIALLY_VERIFIED' for v in entries.values()) else 'UNKNOWN',
                         'conflicts':conflicts,'unresolved':[k for k,v in entries.items() if v['status']!='VERIFIED']},
            'source':{'status':'PARTIALLY_VERIFIED','evidence':'Raw version and source fingerprint recorded',
                      'unresolved':['original acquisition and format authority']},
            'authorization':{'status':'UNKNOWN','uses':{u:'UNKNOWN' for u in LICENSE_USES},
                             'unresolved':['written scope of permitted use']},
            'availability':{'status':'UNKNOWN','unresolved':['publication time','first received time','historical revisions']}}
    blockers=[{'symbol':s,'dimension':k,'status':v['status'],'needed':v.get('unresolved',[])}
              for s,ds in dimensions.items() for k,v in ds.items() if v['status']!='VERIFIED']
    return {'version':manifest['version'],'scope':manifest['scope'],'evaluated_at':datetime.now(timezone.utc).isoformat(),
            'dimensions':dimensions,'blockers':blockers,'standard_allowed':False,
            'eligible_for_review':bool(dimensions) and not blockers,'strict_pit_allowed':False,
            'evidence_categories':{s:{
                'technical_format':{'status':'UNKNOWN','reason':'Official local binary specification not established'},
                'authenticity':{'status':'PARTIALLY_VERIFIED' if manifest['reports'][s].get('terminal_evidence',{}).get('matches') else
                                'CONFLICTED' if 'terminal_evidence' in manifest['reports'][s] else 'UNKNOWN',
                                'reason':'Scoped terminal comparison only'},
                'field_semantics':{'status':dimensions[s]['semantics']['status']},
                'provenance':{'status':dimensions[s]['source']['status']},
                'authorization':{'status':'UNKNOWN'}} for s in dimensions},
            'pit_risks':{r:'UNKNOWN' for r in PIT_RISKS},
            'adjustment':{'status':'UNKNOWN','corporate_actions':'UNKNOWN','effective_dates':'UNKNOWN',
                          'reason':'No verified historical corporate action and factor source'}}


def assess_standardization(manifest, **options):
    """Unified read-only evidence assessment; does not grant publication."""
    from .evidence_center import build_center
    return build_center(manifest, **options)
