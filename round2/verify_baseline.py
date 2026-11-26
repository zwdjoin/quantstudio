import hashlib,json,sys
from pathlib import Path
r=Path(__file__).resolve().parent.parent
base=json.loads((r/"round2/results/BASELINE_SHA256.json").read_text())
bad=[k for k,v in base.items() if not (r/k).is_file() or hashlib.sha256((r/k).read_bytes()).hexdigest()!=v]
print(json.dumps({"checked":len(base),"changed_or_missing":bad})); sys.exit(bool(bad))
