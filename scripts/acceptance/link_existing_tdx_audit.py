"""Link existing PR #99 TDX audit reports into a new private audit batch."""
import argparse
import json
from pathlib import Path
import sys

from pfrt.datasets.audit_batch import create_existing_tdx_batch


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--import-report", type=Path, required=True)
    parser.add_argument("--row-audit-report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--audit-commit", required=True)
    args = parser.parse_args()
    try:
        record = create_existing_tdx_batch(
            args.import_report, args.row_audit_report, args.output,
            repo_root=Path(__file__).resolve().parents[2], audit_commit=args.audit_commit)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"status": "FAIL", "reason": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps({"status": record["independent_row_audit"]["status"],
                      "audit_batch_id": record["audit_batch_id"],
                      "records_compared": record["independent_row_audit"]["records_compared"],
                      "row_differences": record["independent_row_audit"]["row_differences"]},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
