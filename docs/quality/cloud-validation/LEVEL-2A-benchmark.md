# Level 2A synthetic Center benchmark

Status: run pending. This harness uses the application `Center.publish_request`, `Center.fetch` PIT query, idempotent reimport, and `Center.recover` APIs. It does not use a DuckDB-only stand-in.

Run serially with three isolated temporary Center roots per scale:

```sh
PYTHONPATH=backend/src:/workspace/.python-deps python -m pfrt.cloud_validation_benchmark --rows 100000 --repeats 3 --seed 320032 --output docs/quality/cloud-validation/level2a-100k.json
PYTHONPATH=backend/src:/workspace/.python-deps python -m pfrt.cloud_validation_benchmark --rows 1000000 --repeats 3 --seed 320032 --output docs/quality/cloud-validation/level2a-1m.json
```

Each run builds and validates the synthetic package, then reports package ID/bytes/read time, generation, first Center import, idempotent reimport, PIT query, recovery, process peak RSS, Center disk bytes, Parquet file count and Parquet bytes. Summaries include median, min/max/range and interpolated P50/P95. Process peak RSS uses `ru_maxrss` in a fresh subprocess for each repetition. Compression ratio is not reported because no exact uncompressed stream is measured.

## Results

Runner: Python 3.12.14, Linux x86_64, 3 CPUs, DuckDB 1.4.2, PyArrow unavailable. Seed 320032; generator `center-scale-v1`. The run was performed before the final harness commit; exact sample records and per-run package IDs are in the adjacent JSON files. Build input source commit: 7ff8371ed4fa174b2c7f4c58fce477f519765a43. Package ID in the earlier Level 0/1 independent clean build: c45228621ae0fb8dd890bd62. Performance outputs: [100k JSON](level2a-100k.json), [1m JSON](level2a-1m.json).

| Rows | Generation median | Center import median | PIT query median | Reimport median | Recovery median | Peak RSS median | Parquet bytes |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 100,000 | 0.202 s | 6.845 s | 0.954 s | 3.080 s | 0.0047 s | 493 MB | 2,800,374 |
| 1,000,000 | 2.314 s | 66.138 s | 10.777 s | 36.917 s | 0.0273 s | 3.31 GB | 28,003,250 |

Synthetic performance does not establish real financial data acceptance. This report records Level 2A only; it does not imply 5 million or Level 3 results.
