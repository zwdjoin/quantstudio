"""Create owner-only per-record TDX byte fingerprints linked to an audit batch."""
import argparse
import json
from pathlib import Path
import sys

from pfrt.datasets.record_fingerprints import create_private_record_fingerprints


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--row-audit-report", type=Path, required=True)
    parser.add_argument("--output-gzip", type=Path, required=True)
    parser.add_argument("--output-manifest", type=Path, required=True)
    parser.add_argument("--audit-batch-id", required=True)
    args = parser.parse_args()
    try:
        result = create_private_record_fingerprints(
            args.source, args.row_audit_report, args.output_gzip, args.output_manifest,
            repo_root=Path(__file__).resolve().parents[2], audit_batch_id=args.audit_batch_id)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"status": "FAIL", "reason": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps({"status": "PASS", "audit_batch_id": result["audit_batch_id"],
                      "files": result["source_file_count"], "records": result["record_count"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
