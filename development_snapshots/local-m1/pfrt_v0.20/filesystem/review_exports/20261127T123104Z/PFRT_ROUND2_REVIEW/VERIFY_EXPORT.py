from pathlib import Path
import hashlib,sys
root=Path(__file__).resolve().parent
bad=[];count=0
for line in (root/'SHA256SUMS.txt').read_text().splitlines():
 digest,name=line.split('  ',1);p=root/name
 if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=digest:bad.append(name)
 count+=1
print({'checked':count,'mismatches':bad})
sys.exit(bool(bad))
