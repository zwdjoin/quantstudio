"""Compare one explicitly authorized local file. Never modifies the source."""
import argparse
from pathlib import Path
from datetime import datetime, timezone
from pfrt.datasets.tdx_spec import compare_candidate
from pfrt.datasets.adjustment_research import save_research_report


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--sample", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    result = compare_candidate(a.sample.read_bytes())
    result["observed_at"] = datetime.now(timezone.utc).isoformat()
    save_research_report(a.output, result)
    print(result["status"])
    if result["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
