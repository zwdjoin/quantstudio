# M2.4 Analyzer engineering validation (synthetic only)

This validation snapshot applies to the uncommitted Analyzer implementation in the `codex/m24-anomaly-engineering` worktree at base commit `302413405f347ccda4ba9207a8a8756a7482cc1d`. No real TDX file was opened in this validation run.

Environment: macOS ARM64, Python 3.9.6, worktree-local `.venv-m23`. Tests used `PYTHONPATH=backend/src:fixtures/financial_golden`.

## Test evidence

- Analyzer suite: **22/22 passed**.
- M2.3 day audit suite: **4/4 passed**.
- Center suite: **131/131 passed** (`/tmp/m24-center-v4.log`).
- Financial regression driver: **154/154 passed** (`/tmp/m24-financial-v4.json`). This driver includes overlapping Center and Analyzer tests; do not sum the suite counts.
- CLI `--help`: passed; CLI accepts a source directory, required `--output`, JSON format and `all` scope. Partial analysis exits 2 and still emits an accurately marked private report.
- `git diff --check`: passed.
- Independent MAEF-style review: latest review found no code-level blocker; it did request this validation record be brought current. This document records the current evidence and limits.

Commands:

```text
PYTHONPATH="$PWD/backend/src:$PWD/fixtures/financial_golden" .venv-m23/bin/python -m unittest backend.tests.center.test_day_anomaly -v
PYTHONPATH="$PWD/backend/src:$PWD/fixtures/financial_golden" .venv-m23/bin/python -m unittest backend.tests.center.test_day_audit -v
PYTHONPATH="$PWD/backend/src:$PWD/fixtures/financial_golden" .venv-m23/bin/python -m unittest discover -s backend/tests/center -v
PYTHONPATH="$PWD/backend/src:$PWD/fixtures/financial_golden" .venv-m23/bin/python scripts/financial_test_driver.py /tmp/m24-financial-v4.json
PYTHONPATH="$PWD/backend/src" .venv-m23/bin/python -m pfrt.datasets.day_anomaly --help
git diff --check
```

## Synthetic streaming benchmark

Separate Python processes, two files each, deterministic varied uint32 opaque-tail values and repeated dates. All data was generated in temporary directories; the benchmark accepts no external source path.

```json
[
  {
    "files": 2,
    "peak_rss_native_units": 15155200,
    "records": 10000,
    "records_per_second": 319870.77220802795,
    "rss_units": "bytes on macOS; KiB on Linux",
    "seconds": 0.031262625,
    "synthetic": true,
    "tail_counts": {"nonzero": 9998, "zero": 2}
  },
  {
    "files": 2,
    "peak_rss_native_units": 15204352,
    "records": 1000000,
    "records_per_second": 397041.35360475397,
    "rss_units": "bytes on macOS; KiB on Linux",
    "seconds": 2.518629334,
    "synthetic": true,
    "tail_counts": {"nonzero": 999998, "zero": 2}
  }
]
```

Peak RSS increased by 49,152 bytes for 100x record count in this two-file run. This is measured evidence for bounded record/statistics memory in this workload, not a guarantee for arbitrarily many files: the output retains one summary per file. It also does not establish real TDX performance.

## Safety and semantic limits

- The implementation reuses M2.3's candidate `DAY` parser and secure report writer. File reads use root-relative directory descriptors with `O_NOFOLLOW` at each component and compare device/inode/size/mtime after scanning.
- File mutations and read errors quarantine the entire file from global totals. If discovery itself errors, the file count is only a lower bound and `source_directory_total_known=false`.
- Alignment is not header, truncation, or historical-format evidence. These remain unverified; the report explicitly says no header contract is available.
- Interruptions leave no partial report. Recovery is a full restart; resumable checkpoints are not implemented.
- Negative price fields cannot be represented by this candidate unsigned binary layout. The Standard Model's rejection path is tested with a synthetic object instead.
- Unit, precision, tail meaning, byte-order applicability, exchange-session continuity, authorization, and PIT availability remain `UNKNOWN`. Zero activity does not establish suspension. TDX Adapter remains `NOT_ADMITTED`.

This engineering evidence permits only the next separately authorized local read-only analysis stage. It does not authorize publication, standardization, PIT use, or an adapter admission change.
