from pathlib import Path
import json,re,hashlib,shutil,subprocess
R=Path('/Users/zwd/work/project/qc/qc技术验证/pfrt_v0.30');T=Path('/private/tmp/quantstudio-inventory');result=json.loads((T/'ARCHIVE_RESULT.json').read_text());works={'A_VALIDATION':R/'review_exports/git-archive-a','B_UI':R/'review_exports/git-archive-b','C_DESIGN_ENGINEERING':R/'review_exports/git-archive-c'};issues=[]
for item in result['copied']:
 p=works[item['category']]/item['archive_path'];data=p.read_bytes();assert hashlib.sha256(data).hexdigest()==item['sha256']
 if re.search(rb'(?i)(?:token|credential|session)["\s]*[:=]["\s]*[A-Za-z0-9_+/=-]{28,}',data) or re.search(r'(?:银行卡|身份证)\s*[:：]?\s*[0-9]{8,}'.encode(),data):issues.append(item)
print('additional findings:',len(issues))
(T/'ADDITIONAL_REVIEW.json').write_text(json.dumps(issues,indent=2))
# Full metadata-only inventory stays local. No source or valuable evidence is deleted.
shutil.copy2(T/'INVENTORY.csv',R/'review_exports/QuantStudio-full-local-inventory.csv')
for category,work in works.items():
 meta=work/('validation' if category=='A_VALIDATION' else 'prototypes/ui' if category=='B_UI' else 'development_snapshots')
 p=meta/'ARCHIVE_INDEX.json';items=json.loads(p.read_text())
 for item in items:item.pop('candidate',None)
 p.write_text(json.dumps(items,indent=2))
 (meta/'MANIFEST.sha256').write_text(''.join(x['sha256']+'  '+x['archive_path']+'\n' for x in items))
