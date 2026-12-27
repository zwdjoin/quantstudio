"""Diagnose a saved M2.2 private audit without reading Raw data."""
import argparse
import json
import os
from pathlib import Path
import stat

from pfrt.datasets.catalog import external_root
from pfrt.datasets.blocker_diagnostics import diagnose, public_summary


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--private-output",type=Path,required=True)
    a=p.parse_args()
    source=external_root(a.input)
    parent=external_root(a.private_output.parent)
    s=parent.stat()
    if s.st_uid!=os.getuid() or not stat.S_ISDIR(s.st_mode) or s.st_mode&0o077:
        p.error("PRIVATE_DIRECTORY_REQUIRED")
    if a.private_output.name in ("",".",".."):
        p.error("PRIVATE_OUTPUT_REQUIRED")
    with source.open(encoding="utf-8") as f:
        result=diagnose(json.load(f))
    fd=os.open(parent/a.private_output.name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"w",encoding="utf-8") as f:
        json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(public_summary(result),ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
