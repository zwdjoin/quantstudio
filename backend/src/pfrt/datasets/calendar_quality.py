"""Deterministic daily quality checks. Never fills or mutates records."""
from collections import Counter
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import re
from .model import day, number, utc

RULE_VERSION='daily-quality-v1'


def evaluate_daily(rows, *, dataset_version, source, market, asset_type, start, end,
                   calendar, instrument_id, instrument_status, observed_through, checked_at, as_of,
                   status_evidence=None, watermark_evidence=None, synthetic=False):
    """Status is keyed by date for one instrument: ACTIVE, SUSPENDED or UNKNOWN.

    Caller supplies a single instrument and an independently verified update watermark.
    Calendar evidence and security status are separate inputs. Synthetic evidence is
    accepted only in explicitly synthetic evaluations.
    """
    day(start);day(end);day(observed_through);utc(checked_at)
    cutoff=datetime.fromisoformat(utc(as_of))
    a,b=date.fromisoformat(start),date.fromisoformat(end)
    if b<a or (b-a).days>3660:raise ValueError('QUALITY_RANGE')
    if not dataset_version or not source:raise ValueError('QUALITY_PROVENANCE')
    evidence_ok=lambda value:isinstance(value,str) and bool(re.fullmatch('[a-f0-9]{64}',value))
    status_verified=evidence_ok(status_evidence) or synthetic
    watermark_verified=evidence_ok(watermark_evidence) or synthetic
    issues=[];seen=Counter();issue_counts=Counter()
    trusted=(calendar is not None and (calendar.market,calendar.asset_type)==(market,asset_type)
             and (calendar.evidence_status=='OFFICIAL_VERIFIED' or synthetic and calendar.evidence_status=='SYNTHETIC'))
    def issue(kind,on=None,record=None):
        issue_counts[kind]+=1
        if len(issues)>=10000:return
        issues.append(dict(rule_version=RULE_VERSION,dataset_version=dataset_version,source=source,
                           checked_at=checked_at,kind=kind,date=on,record_index=record,status='OPEN'))
    for index,row in enumerate(rows):
        if index>=1000000:raise ValueError('QUALITY_ROW_LIMIT')
        on=row.get('trade_date')
        try:day(on)
        except (ValueError,TypeError):issue('TIMESTAMP_INVALID',record=index);continue
        if not start<=on<=end:issue('OUT_OF_RANGE',on,index);continue
        if not instrument_id or row.get('instrument_id')!=instrument_id:
            issue('INSTRUMENT_INVALID',on,index);continue
        seen[on]+=1
        if seen[on]>1:issue('DUPLICATE',on,index)
        try:
            o,h,l,c=(number(row[k]) for k in ('open','high','low','close'))
            if min(o,h,l,c)<=0 or h<l or not l<=o<=h or not l<=c<=h:issue('OHLC',on,index)
            volume=number(row['volume'])
            if volume<0:issue('VOLUME_NEGATIVE',on,index)
            elif volume==0:issue('ZERO_VOLUME',on,index)
        except (KeyError,ValueError,TypeError):issue('NUMERIC_INVALID',on,index)
        try:
            stamp=utc(row['event_time'])
            entry=calendar.lookup(on) if trusted else None
            if entry and entry.day.sessions:
                zone=ZoneInfo(entry.day.sessions[0].timezone)
                event=datetime.fromisoformat(stamp)
                if event.astimezone(zone).date().isoformat()!=on:
                    issue('TIMESTAMP_DATE_MISMATCH',on,index)
                elif event!=max(datetime.fromisoformat(s.end.replace('Z','+00:00')) for s in entry.day.sessions):
                    issue('TIMESTAMP_SESSION_MISMATCH',on,index)
        except (KeyError,ValueError,TypeError):issue('TIMESTAMP_INVALID',on,index)
        if trusted and calendar.lookup(on) and calendar.lookup(on).state!='UNKNOWN' and not calendar.lookup(on).day.is_trading_day:
            issue('NON_TRADING_DATE',on,index)
    expected=present=unknown=suspended=pending=0
    for i in range((b-a).days+1):
        on=(a+timedelta(days=i)).isoformat()
        entry=calendar.lookup(on) if trusted else None
        if entry is None or entry.state=='UNKNOWN':unknown+=1;continue
        if not entry.day.is_trading_day:continue
        close=max(datetime.fromisoformat(s.end.replace('Z','+00:00')) for s in entry.day.sessions)
        if close>cutoff:pending+=1;continue
        status=instrument_status.get(on,'UNKNOWN') if status_verified else 'UNKNOWN'
        if status=='SUSPENDED':suspended+=1;continue
        if status!='ACTIVE':unknown+=1;continue
        if not watermark_verified:unknown+=1;continue
        if on>observed_through:pending+=1;continue
        expected+=1
        if seen[on]:present+=1
        else:issue('MISSING_TRADING_DAY',on)
    return dict(rule_version=RULE_VERSION,dataset_version=dataset_version,source=source,checked_at=checked_at,as_of=as_of,
                status_evidence=status_evidence,watermark_evidence=watermark_evidence,
                calendar_version=calendar.version if trusted else None,calendar_status='EVIDENCED' if trusted else 'UNDETERMINED',
                expected=expected,present=present,coverage=present/expected if expected else None,
                undetermined_days=unknown,suspended_days=suspended,not_updated_days=pending,issues=issues,
                issue_counts=dict(issue_counts),issues_truncated=sum(issue_counts.values())>len(issues))


def evaluate_source_conflicts(rows, *, as_of, priority, dataset_version, checked_at):
    """Reuse the normalized revision resolver; callers must validate units and authorization."""
    from .reconcile import reconcile_daily
    utc(checked_at)
    if not dataset_version:raise ValueError('QUALITY_PROVENANCE')
    result=reconcile_daily(rows,as_of=as_of,priority=priority)
    return [dict(rule_version=RULE_VERSION,dataset_version=dataset_version,checked_at=checked_at,
                 kind='SOURCE_CONFLICT',sources=sorted(r['source'] for r in group),status='OPEN')
            for group in result['conflicts']]
