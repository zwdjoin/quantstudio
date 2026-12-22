# Level 2A synthetic Center benchmark

Status: run pending. This harness uses the application `Center.publish_request`, `Center.fetch` PIT query, idempotent reimport, and `Center.recover` APIs. It does not use a DuckDB-only stand-in.

Run serially with three isolated temporary Center roots per scale:

```sh
PYTHONPATH=backend/src:/workspace/.python-deps python -m pfrt.cloud_validation_benchmark --rows 100000 --repeats 3 --seed 320032 --output docs/quality/cloud-validation/level2a-100k.json
PYTHONPATH=backend/src:/workspace/.python-deps python -m pfrt.cloud_validation_benchmark --rows 1000000 --repeats 3 --seed 320032 --output docs/quality/cloud-validation/level2a-1m.json
```

Each run builds and validates the synthetic package, then reports package ID/bytes/read time, generation, first Center import, idempotent reimport, PIT query, recovery, process peak RSS, Center disk bytes, Parquet file count and Parquet bytes. Summaries include median, min/max/range and interpolated P50/P95. Process peak RSS uses `ru_maxrss` in a fresh subprocess for each repetition. Compression ratio is not reported because no exact uncompressed stream is measured.

## Results

Runner: Python 3.12.14, Linux x86_64, 3 CPUs, DuckDB 1.4.2, PyArrow unavailable. Seed 320032; generator `center-scale-v1`. Benchmark implementation commit: `3a50d59b0ab972d202d0f40678759162e7faa3b0`. Scale packages were written and read back through `write_scale_package` / `read_scale_package`; each report records package ID and bytes. Package IDs: 100k `b86bd6669265ecaa5fb49265`; 1m `3fdaefc189d99499e76b1e84`. Full per-run measurements are in the adjacent JSON files: [100k JSON](level2a-100k.json), [1m JSON](level2a-1m.json).

| Rows | Package write/read median | Center import | Full PIT query | Single security | Multi security range | Reimport | Backup/restore | Peak RSS | Gzip / expanded bytes |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 100,000 | 1.878 / 0.526 s | 6.913 s | 0.927 s | 0.034 s | 0.119 s | 3.231 s | 0.126 / 0.011 s | 537 MB | 3,274,489 / 33,795,694 |
| 1,000,000 | see JSON | see JSON | see JSON | see JSON | see JSON | see JSON | see JSON | see JSON | see JSON |

Backup and restore verify version and manifest equality plus a bounded query against the copied data; full scale PIT queries are measured separately. Compression ratio is exact gzip member uncompressed bytes divided by compressed member bytes. Synthetic performance does not establish real financial data acceptance. This report records Level 2A only; it does not imply 5 million or Level 3 results.
