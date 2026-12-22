# Level 2A synthetic Center benchmark

Status: complete for 100k and 1m synthetic Center runs. The harness uses the application `Center.publish_request`, `Center.fetch`, idempotent reimport, `Center.recover`, `Center.backup`, and `Center.restore_missing` APIs. It does not use a DuckDB-only stand-in.

Run serially with three isolated temporary Center roots per scale:

```sh
PYTHONPATH=backend/src:/workspace/.python-deps python -m pfrt.cloud_validation_benchmark --rows 100000 --repeats 3 --seed 320032 --output docs/quality/cloud-validation/level2a-100k.json
PYTHONPATH=backend/src:/workspace/.python-deps python -m pfrt.cloud_validation_benchmark --rows 1000000 --repeats 3 --seed 320032 --output docs/quality/cloud-validation/level2a-1m.json
```

Each fresh subprocess creates a fixed-seed scale package, writes and validates its manifest, discards the in-memory payload, reads and validates the package, then publishes the deserialized payload through Center. It records package write/read, full PIT, single-security and ten-security bounded range queries, idempotent reimport, recovery, backup, restore, Center disk, Parquet bytes/count, compression ratio and peak RSS. Backup/restore validates version and manifest equality plus a bounded query against copied data. Summaries include median, min/max/range and interpolated P50/P95.

## Results

Runner: Python 3.12.14, Linux x86_64, 3 CPUs, DuckDB 1.4.2, PyArrow unavailable. Seed `320032`, generator `center-scale-v1`. Package implementation commit: `3a50d59b0ab972d202d0f40678759162e7faa3b0`. Per-run package IDs and exact metrics are in [100k JSON](level2a-100k.json) and [1m JSON](level2a-1m.json).

| Rows | Package write/read | Center import | Full PIT query | Single security | Ten-security range | Reimport | Recovery | Backup / restore | Peak RSS | Gzip / expanded bytes | Ratio |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 100,000 | 1.878 / 0.526 s | 6.913 s | 0.927 s | 0.034 s | 0.119 s | 3.231 s | 0.005 s | 0.126 / 0.011 s | 537 MB | 3,273,790 / 33,863,768 | 10.34x |
| 1,000,000 | 18.679 / 7.140 s | 71.104 s | 11.539 s | 0.060 s | 0.197 s | 36.635 s | 0.026 s | 0.330 / 0.059 s | 3.74 GB | 32,681,638 / 337,956,694 | 10.34x |

All inputs are synthetic and were run three times per size in separate processes. These results do not establish acceptance of real financial records. This report does not claim 5m or Level 3 results.
