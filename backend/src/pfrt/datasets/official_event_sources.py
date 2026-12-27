"""Public notice locators for a bounded historical evidence collection.

Transcriptions are candidates. Dates describe the event stated in the notice.
"""
SOURCES = (
 dict(id="sse-688605-listing",url="https://www.sse.com.cn/disclosure/announcement/listing/ipo/c/c_20241211_10765616.shtml",
      exchange="XSHG",code="688605",events=[
      dict(type="LISTING",effective_date="2024-12-12",announcement_date="2024-12-11",
           name="先锋精科",instrument_type="EQUITY",fragments=["先锋精科","688605","2024年12月12日起上市交易"])]),
 dict(id="szse-159037-listing",url="https://www.szse.cn/disclosure/notice/fund/t20260608_620917.html",
      exchange="XSHE",code="159037",events=[
      dict(type="LISTING",effective_date="2026-06-11",announcement_date="2026-06-08",
           name="价值ETF鹏华",instrument_type="ETF",fragments=["价值ETF鹏华","159037","2026年6月11日起"])]),
 dict(id="sse-000888-index",url="https://big5.sse.com.cn/site/cht/www.sse.com.cn/market/sseindex/diclosure/c/c_20240715_10759849.shtml",
      exchange="XSHG",code="000888",events=[
      dict(type="INDEX_PUBLICATION",effective_date="2024-07-29",announcement_date="2024-07-15",
           name="上证收益",instrument_type="INDEX",fragments=["2024年7月29日起","000888","上证收益"])]),
 dict(id="sse-600200-delisting",url="https://www.sse.com.cn/disclosure/announcement/listing/stock/c/c_20251229_10803360.shtml",
      exchange="XSHG",code="600200",events=[
      dict(type="DELISTING",effective_date="2025-12-31",announcement_date="2025-12-29",
           fragments=["退市苏吴","600200","2025年12月31日"])]),
 dict(id="sse-600200-termination",url="https://www.sse.com.cn/disclosure/announcement/listing/stock/c/c_20251201_10800406.shtml",
      exchange="XSHG",code="600200",events=[
      dict(type="TERMINATION_DECISION",effective_date=None,announcement_date="2025-12-01",
           fragments=["江苏吴中医药发展股份有限公司","终止上市"])]),
 dict(id="szse-300630-suspension",url="https://www.szse.cn/disclosure/notice/temp/t20250106_611420.html",
      exchange="XSHE",code="300630",events=[
      dict(type="SUSPENDED",effective_date="2025-01-06",announcement_date="2025-01-06",
           fragments=["300630","于2025年1月6日开市起停牌"]),
      dict(type="RESUMED",effective_date="2025-01-07",announcement_date="2025-01-06",
           fragments=["300630","于2025年1月7日开市起复牌"]),
      dict(type="NAME_CHANGE",effective_date="2025-01-07",announcement_date="2025-01-06",
           old_name="普利制药",new_name="*ST普利",fragments=["简称将由“普利制药”变更为“*ST普利”"])]),
 dict(id="szse-001914-name",url="https://www.szse.cn/aboutus/trends/news/t20191216_572639.html",
      exchange="XSHE",code="001914",events=[
      dict(type="NAME_CHANGE",effective_date="2019-12-16",announcement_date="2019-12-16",
           old_name="中航善达",new_name="招商积余",fragments=["证券简称正式由“中航善达”变更为“招商积余”","001914"])]),
 dict(id="szse-000001-suspension",url="https://www.szse.cn/disclosure/notice/t20091225_503270.html",
      exchange="XSHE",code="000001",events=[
      dict(type="SUSPENDED",effective_date="2009-12-25",announcement_date="2009-12-25",
           fragments=["证券代码为000001","自2009年12月25日开市起停牌"])]),
)


def load_candidates(directory):
    """Read private captured candidates. Hashes establish local integrity only."""
    import hashlib
    import json
    from pathlib import Path
    root=Path(directory).resolve()
    catalog={s['id']:s for s in SOURCES}
    seen=set(); result=[]
    import re
    for path in sorted(root.glob('*.json')):
        if not re.fullmatch('[a-f0-9]{64}',path.stem):continue
        if path.is_symlink() or path.stat().st_size>1_000_000:raise ValueError('CANDIDATE_FILE')
        raw=path.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=path.stem:raise ValueError('CANDIDATE_HASH')
        r=json.loads(raw); source=catalog.get(r.get('source_id'))
        if (not source or r.get('source_url')!=source['url'] or r.get('exchange')!=source['exchange']
                or r.get('code')!=source['code'] or r.get('events')!=source['events']
                or r.get('verification_status')!='CANDIDATE'):
            raise ValueError('CANDIDATE_SCOPE')
        sha=r.get('source_sha256','')
        if not re.fullmatch('[a-f0-9]{64}',sha):raise ValueError('CANDIDATE_HASH')
        original=root/(sha+'.html')
        if original.is_symlink() or not original.is_file() or original.stat().st_size>2_000_000:
            raise ValueError('CANDIDATE_DOCUMENT')
        if hashlib.sha256(original.read_bytes()).hexdigest()!=sha:raise ValueError('CANDIDATE_HASH')
        key=(r['source_id'],sha)
        if key not in seen:result.append(r);seen.add(key)
    return result


def candidate_view(records, exchange, code, start, end):
    from .model import day
    if day(start)>day(end):raise ValueError('CANDIDATE_RANGE')
    result=[]
    for record in records:
        if (record['exchange'],record['code'])!=(exchange,code):continue
        for event in record['events']:
            effective=event.get('effective_date')
            if not start<=(effective or event.get('announcement_date',''))<=end:continue
            result.append(dict(type=event['type'],effective_date=effective,
                announcement_date=event.get('announcement_date'),source=record['source_url'],
                retrieved_at=record['retrieved_at'],published_at=None,available_at=None,status='CANDIDATE'))
    return result
