"""Chunked review source fingerprint; excludes generated data, credentials and dependencies."""
from pathlib import Path
import hashlib
R=Path(__file__).resolve().parents[1]
def files():
 result=[]
 for base in ['backend/src','backend/tests','apps/web/src','apps/desktop/src','packages/contracts']:
  result += [p for p in (R/base).rglob('*') if p.is_file() and '__pycache__' not in p.parts]
 result += list((R/'scripts').glob('m12_*'))
 result += [R/name for name in ['scripts/financial_gate.py','scripts/financial_test_driver.py','scripts/quality/acceptance.py','FINANCIAL_GATE_POLICY.yaml']]
 result += [p for p in (R/'docs/quality/contracts/m12-v1').rglob('*') if p.is_file()]
 result += [R/p for p in ['M12_TEST_CONTRACT_V2.json','FINANCIAL_REQUIRED_TESTS.json','FINANCIAL_ASSERTION_CONTRACTS.json','M12_REQUIRED_TESTS.json','requirements.lock','requirements-quality.lock','apps/web/package.json','apps/web/package-lock.json','apps/desktop/Cargo.toml','apps/desktop/Cargo.lock','apps/desktop/tauri.conf.json']]
 return sorted(set(p for p in result if p.is_file()))
def digest(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
 return h.hexdigest()
def fingerprint():
 h=hashlib.sha256()
 for p in files():h.update(str(p.relative_to(R)).encode());h.update(digest(p).encode())
 return h.hexdigest()
if __name__=='__main__':print(fingerprint())
