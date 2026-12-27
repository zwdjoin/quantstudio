"""Parse the BSE published code mapping table as historical candidates."""
import html
import re
from datetime import datetime


def parse_mapping(body):
    text=body.decode('utf-8')
    result=[]
    for table in re.findall(r'<table\b.*?</table>',text,re.I|re.S):
        rows=[]
        for row in re.findall(r'<tr\b.*?</tr>',table,re.I|re.S):
            cells=[re.sub(r'\s+','',html.unescape(re.sub(r'<[^>]+>','',v)))
                   for v in re.findall(r'<t[dh]\b[^>]*>(.*?)</t[dh]>',row,re.I|re.S)]
            rows.append(cells)
        if not rows or rows[0]!=['序号','证券简称','上市日期','旧代码','新代码']:continue
        for r in rows[1:]:
            if len(r)==1 and r[0].startswith('注：'):continue
            if len(r)!=5 or not all(re.fullmatch(r'\d{6}',v) for v in r[3:]) or not r[1]:
                raise ValueError('BSE_MAPPING_ROW')
            listed=datetime.strptime(r[2],'%Y/%m/%d').date().isoformat()
            result.append(dict(name=r[1],listing_date_as_labelled=listed,old_code=r[3],
                               new_code=r[4],code_effective_date=None))
    if not result:raise ValueError('BSE_MAPPING_TABLE')
    return result


def mapping_summary(rows):
    from collections import defaultdict
    old,new=defaultdict(set),defaultdict(set)
    for r in rows:
        old[r['old_code']].add(r['new_code'])
        new[r['new_code']].add(r['old_code'])
    return dict(rows=len(rows),unique_old=len(old),unique_new=len(new),
        conflicting_old=sum(len(v)>1 for v in old.values()),
        conflicting_new=sum(len(v)>1 for v in new.values()),
        duplicate_rows=len(rows)-len({tuple(sorted(r.items())) for r in rows}))
