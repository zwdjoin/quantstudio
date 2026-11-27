from pathlib import Path
r=Path(__file__).resolve().parents[2];d=r/'round2/m02c'
# One legacy-compatible shared hash owner for migrated M0.2 harnesses.
(d/'file_hash.py').write_text("import sys\nfrom pathlib import Path\nsys.path.insert(0,str(Path(__file__).resolve().parents[2]))\nfrom round3.core.hashing import sha256_file\n")
for name in ['mixed_store.py','real_backup_validation.py','storage_extended.py']:
 p=d/name;s=p.read_text();s=s.replace('def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()','from file_hash import sha256_file as sha');p.write_text(s)
p=d/'common.py';s=p.read_text().replace('hashlib.sha256(p.read_bytes()).hexdigest()','sha256_file(p)');p.write_text('from file_hash import sha256_file\n'+s)
p=d/'install_test.py';s=p.read_text().replace("hashlib.sha256(dmg.read_bytes()).hexdigest()","sha256_file(dmg)");s=s.replace("old=(C/'artifacts/v1.dmg').read_bytes()","old=sha256_file(C/'artifacts/v1.dmg')").replace('old!=source.read_bytes()','old!=sha256_file(source)').replace('hashlib.sha256(old).hexdigest()','old').replace('hashlib.sha256(source.read_bytes()).hexdigest()','sha256_file(source)');p.write_text('from file_hash import sha256_file\n'+s)
