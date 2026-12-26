"""Local independent byte and indicator checks. Reports are created exclusively outside the repo."""
import argparse
from decimal import Decimal
import hashlib
import json
import math
import os
from pathlib import Path
import struct
from datetime import date, datetime, timezone
from .day_store import manifest_at
from .tdx_real import read_raw_symbol
from .experimental_real import ExperimentalStore
from pfrt.indicators import calc


def validate_symbol(symbol, source, store=None, version=None):
    root, raw_version = source['raw_root'], source['raw_version']
    _, manifest = manifest_at(root,raw_version)
    raw = read_raw_symbol(root,raw_version,symbol)
    # Independent decoder intentionally uses byte offsets rather than the TDX parser.
    data=Path(source['original_path']).read_bytes()
    fingerprint=hashlib.sha256(data).hexdigest()
    if fingerprint!=manifest['hashes'][symbol]: raise ValueError('ORIGINAL_FINGERPRINT')
    if len(data)%32: raise ValueError('TRUNCATED_RECORD')
    mismatches=[]
    count=len(data)//32
    if count!=len(raw): mismatches.append({'reason':'ROW_COUNT','original':count,'raw':len(raw)})
    previous=None
    duplicates=0
    invalid=0
    dates=set()
    closes=[]
    for i in range(count):
        block=data[i*32:(i+1)*32]
        words=struct.unpack_from('<5I',block,0)
        amount=struct.unpack_from('<f',block,20)[0]
        volume=struct.unpack_from('<I',block,24)[0]
        tail=struct.unpack_from('<I',block,28)[0]
        day,o,h,lo,c=words
        try: d=date(day//10000,day//100%100,day%100).isoformat()
        except ValueError: d=None;invalid+=1
        if day in dates: duplicates+=1
        dates.add(day)
        if previous is not None and day<=previous: mismatches.append({'row':i,'reason':'ORDER'})
        previous=day
        if not (0<lo<=min(o,c)<=max(o,c)<=h) or not math.isfinite(amount) or amount<0:
            invalid+=1
        if i<len(raw):
            r=raw[i]
            expected=(day,o,h,lo,c,amount,volume,tail)
            actual=(r['trade_date'],r['open_raw'],r['high_raw'],r['low_raw'],r['close_raw'],
                    r['amount_raw'],r['volume_raw'],r['tail_raw'])
            if expected!=actual or r['source_row']!=i:
                mismatches.append({'row':i,'reason':'RAW_FIELD_MISMATCH'})
    bars=store.query(version,symbol) if store and version else []
    index={r['raw']['source_row']:r for r in bars}
    if store and version:
        if len(index)!=len(bars): mismatches.append({'reason':'DUPLICATE_CANDIDATE_ROW'})
        # Independently derive eligible source rows from stored quality and dates.
        eligible={}
        seen=set()
        last=None
        for r in raw:
            value=r['trade_date']
            try: d=date(value//10000,value//100%100,value%100).isoformat()
            except ValueError: continue
            ordered=last is None or d>=last
            last=max(last or d,d)
            if d in seen:
                eligible.pop(d,None)
                continue
            seen.add(d)
            o,h,l,c=(r[k+'_raw'] for k in ('open','high','low','close'))
            if ordered and 0<l<=min(o,c)<=max(o,c)<=h and r['quality'] in ('VALID','UNCHECKED_UNITS') and math.isfinite(r['amount_raw']) and r['amount_raw']>=0:
                eligible[d]=r['source_row']
        m=store.manifest(version)
        for d in list(eligible):
            if (m.get('start') and d<m['start']) or (m.get('end') and d>m['end']): eligible.pop(d)
        if set(index)!=set(eligible.values()): mismatches.append({'reason':'CANDIDATE_COVERAGE'})
    for i,r in index.items():
        if i>=len(raw):
            mismatches.append({'row':i,'reason':'CANDIDATE_ROW'});continue
        orig=raw[i]
        value=orig['trade_date']
        try: expected_date=date(value//10000,value//100%100,value%100).isoformat()
        except ValueError: expected_date=None
        if r.get('trade_date')!=expected_date or r.get('symbol')!=symbol[2:] or r.get('exchange')!=symbol[:2].upper():
            mismatches.append({'row':i,'reason':'CANDIDATE_IDENTITY_DATE'})
        if any(Decimal(r[k])!=Decimal(orig[k+'_raw'])/100 for k in ('open','high','low','close')):
            mismatches.append({'row':i,'reason':'PRICE_CANDIDATE'})
        if Decimal(r['volume'])!=orig['volume_raw'] or Decimal(r['turnover'])!=Decimal.from_float(orig['amount_raw']):
            mismatches.append({'row':i,'reason':'VOLUME_AMOUNT_CANDIDATE'})
    closes=[Decimal(r['close']) for r in bars]
    for n in (5,10,20):
        calculated=calc('MA',[float(c) for c in closes],n)
        for i,value in enumerate(calculated):
            expected=None if i<n-1 else sum(closes[i-n+1:i+1])/n
            if (expected is None and value is not None) or (expected is not None and
                    (value is None or not math.isclose(value,float(expected),rel_tol=1e-10,abs_tol=1e-10))):
                mismatches.append({'row':i,'reason':'MA'+str(n)})
    return {'symbol':symbol,'exchange':symbol[:2].upper(),'raw_version':raw_version,
            'fingerprint':fingerprint,'records':count,'raw_records':len(raw),'candidate_records':len(bars),
            'duplicates':duplicates,'invalid':invalid,'mismatches':mismatches,
            'first_raw_date':min(dates) if dates else None,'last_raw_date':max(dates) if dates else None,
            'unit_semantics':'UNKNOWN','status':'PASS' if not mismatches and not invalid and not duplicates else 'REVIEW'}


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--sources',type=Path,required=True)
    p.add_argument('--store',type=Path)
    p.add_argument('--version')
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--evidence-bundle',type=Path)
    p.add_argument('--evidence-trust-policy',type=Path)
    p.add_argument('--evidence-root',type=Path)
    a=p.parse_args()
    sources=json.loads(a.sources.read_text())
    store=ExperimentalStore(a.store) if a.store else None
    if bool(store)!=bool(a.version): raise SystemExit('Store and version required together')
    evidence_args = (a.evidence_bundle, a.evidence_trust_policy, a.evidence_root)
    if any(evidence_args) and (not all(evidence_args) or not store):
        raise SystemExit('Evidence configuration and store/version required together')
    results={}
    for symbol,source in sources.items():
        try: results[symbol]=validate_symbol(symbol,source,store,a.version)
        except (ValueError,OSError,KeyError,struct.error):
            results[symbol]={'symbol':symbol,'status':'FAILED','reason':'SOURCE_VALIDATION_FAILED'}
    report={'evaluated_at':datetime.now(timezone.utc).isoformat(),'version':a.version,
            'results':results,'scope':'LOCAL_REAL_NON_PIT','standard_allowed':False}
    if all(evidence_args):
        from .evidence_registry import load_local_evidence
        from .validation_evidence import assess_standardization
        evidence, sources_registry, research = load_local_evidence(*evidence_args)
        report['standardization'] = assess_standardization(store.manifest(a.version), registry=evidence,
                                                          sources=sources_registry, research=research)
    fd=os.open(a.output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w') as f: json.dump(report,f,indent=2,ensure_ascii=False)
    print(json.dumps({'securities':len(results),'statuses':{s:r['status'] for s,r in results.items()}}))
    if any(r['status']!='PASS' for r in results.values()): raise SystemExit(1)


if __name__=='__main__': main()
