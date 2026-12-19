"""Only explicit PASS for every required case can pass a full gate."""
import json,sys
from pathlib import Path
REQUIRED={"M0.2-A":{"baseline","git_branch","locks","ignore","redaction","gate_selftest","traceability"},"POC-01":{"native_launch","rest","websocket","auth","lifecycle","reconnect","crash","duplicate","package","resources"},"POC-03":{"1m","10m","process_readers","acquire_research","immutable_versions","crash_matrix","corrupt_missing_orphan","backup","metrics"}}
REQUIRED["POC-01-macOS"]=set(REQUIRED["POC-01"])
REQUIRED["POC-01"].update({"windows_native","linux_backend"})
def evaluate(cases,required):
 ids=[c.get("id") for c in cases]
 if len(ids)!=len(set(ids)) or any(c.get("status") not in {"PASS","FAIL","BLOCKED","NOT_RUN"} for c in cases): return 3
 if any(c["status"]=="FAIL" for c in cases): return 1
 if not required.issubset(set(ids)) or any(c["status"]!="PASS" for c in cases): return 2
 return 0
if __name__=="__main__":
 try:
  data=json.loads(Path(sys.argv[2]).read_text()); code=evaluate(data["cases"],REQUIRED[sys.argv[1]])
 except (OSError,ValueError,KeyError,IndexError): code=3
 sys.exit(code)
