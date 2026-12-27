"""Read-only bounded Raw evidence audit. Detailed results stay in a private directory."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import stat

from pfrt.datasets.catalog import external_root
from pfrt.datasets.evidence_registry import Scope, load_local_evidence
from pfrt.datasets.financial_evidence_audit import audit_scope
from pfrt.datasets.official_event_sources import load_candidates
from pfrt.datasets.trust_registry import digest


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorized-local",action="store_true",required=True)
    parser.add_argument("--raw-root",type=Path,required=True)
    parser.add_argument("--version",required=True)
    parser.add_argument("--private-output",type=Path,required=True,help="New file in a private directory")
    parser.add_argument("--case",action="append",required=True,metavar="SYMBOL,START,END")
    parser.add_argument("--pit",action="store_true",help="Require PIT evidence in the review")
    parser.add_argument("--decision-time",help="Required with --pit, exchange-local HH:MM:SS")
    parser.add_argument("--candidate-directory",type=Path,help="Private captured official notices; candidates only")
    for option in ("evidence-bundle","evidence-policy","evidence-root"):
        parser.add_argument("--"+option,type=Path)
    args=parser.parse_args()
    root=external_root(args.raw_root)
    out=args.private_output.absolute()
    try:
        parent=external_root(out.parent)
    except ValueError:
        parser.error("PRIVATE_OUTPUT_REQUIRED")
    if (out.is_symlink() or parent.is_relative_to(root) or root.is_relative_to(parent)):
        parser.error("PRIVATE_OUTPUT_REQUIRED")
    st=parent.stat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
        parser.error("PRIVATE_DIRECTORY_REQUIRED")
    if not re.fullmatch("[a-f0-9]{64}",args.version) or len(args.case)>100:
        parser.error("AUDIT_SCOPE")
    if bool(args.pit) != (args.decision_time is not None):
        parser.error("AUDIT_DECISION_TIME")
    options=(args.evidence_bundle,args.evidence_policy,args.evidence_root)
    if any(options) and not all(options):
        parser.error("EVIDENCE_CONFIG_INCOMPLETE")
    for protected in (args.candidate_directory, args.evidence_root, args.evidence_bundle, args.evidence_policy):
        if protected is not None:
            protected=external_root(protected)
            if (parent/out.name).is_relative_to(protected):
                parser.error("OUTPUT_OVERLAPS_EVIDENCE")
    registry=catalog=None;sources={}
    candidates=load_candidates(args.candidate_directory) if args.candidate_directory else ()
    if all(options):
        registry,source_registry,catalog=load_local_evidence(*options)
        sources=source_registry.authorized_sources(Scope("TDX_LOCAL","raw",args.version),"research_backtest")
    results=[]
    for case in args.case:
        parts=case.split(",")
        if len(parts)!=3:
            parser.error("AUDIT_CASE")
        results.append(audit_scope(root,args.version,*parts,registry=registry,sources=sources,
                                   catalog=catalog,pit=args.pit,decision_time=args.decision_time,candidates=candidates))
    body=dict(classification="LOCAL_PRIVATE_DIAGNOSTIC",results=results,
              research_execution_allowed=False)
    body["output_sha256"]=digest(body)
    fd=os.open(out,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"w",encoding="utf-8") as f:
        json.dump(body,f,ensure_ascii=False,indent=2,allow_nan=False)
    print(json.dumps(dict(cases=len(results),eligibility=dict(Counter(r["eligibility"] for r in results)),
        authorization=dict(Counter(r["authorization"] for r in results)),
        fields=dict(Counter(state for r in results for state in r["field_semantics"].values())))))


if __name__=="__main__":
    main()
