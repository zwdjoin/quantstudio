# Level 2A synthetic Center benchmark

Status: run pending. This harness uses the application `Center.publish_request`, `Center.fetch` PIT query, idempotent reimport, and `Center.recover` APIs. It does not use a DuckDB-only stand-in.

Run serially with three isolated temporary Center roots per scale:

```sh
PYTHONPATH=backend/src:/workspace/.python-deps python -m pfrt.cloud_validation_benchmark --rows 100000 --repeats 3 --seed 320032 --output docs/quality/cloud-validation/level2a-100k.json
PYTHONPATH=backend/src:/workspace/.python-deps python -m pfrt.cloud_validation_benchmark --rows 1000000 --repeats 3 --seed 320032 --output docs/quality/cloud-validation/level2a-1m.json
```

Each run builds and validates the synthetic package, then reports package ID/bytes/read time, generation, first Center import, idempotent reimport, PIT query, recovery, process peak RSS, Center disk bytes, Parquet file count and Parquet bytes. Summaries include median, min/max/range and interpolated P50/P95. Process peak RSS uses `ru_maxrss` in a fresh subprocess for each repetition. Compression ratio is not reported because no exact uncompressed stream is measured.

## Results

Runner: Python 3.12.14, Linux x86_64, 3 CPUs, DuckDB 1.4.2, PyArrow unavailable. Seed 320032; generator `center-scale-v1`. Benchmark implementation commit: `946ac4d6b1058045e221cb794cf2a679291cbe9d`. Scale packages were written and read back through `write_scale_package` / `read_scale_package`; each report records package ID and bytes. Package IDs: 100k `b86bd6669265ecaa5fb49265`; 1m `3fdaefc189d99499e76b1e84`. Full per-run measurements are in the adjacent JSON files: [100k JSON](level2a-100k.json), [1m JSON](level2a-1m.json).

| Rows | Generation median | Package read median | Center import median | PIT query median | Reimport median | Recovery median | Peak RSS median | Parquet bytes |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 100,000 | 0.223 s | 0.538 s | 7.172 s | 0.921 s | 3.263 s | 0.0053 s | 537 MB | 2,800,378 |
| 1,000,000 | 2.115 s | 6.900 s | 67.654 s | 10.815 s | 36.046 s | 0.0251 s | 3.74 GB | 28,003,254 |

Synthetic performance does not establish real financial data acceptance. This report records Level 2A only; it does not imply 5 million or Level 3 results.
