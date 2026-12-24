# Level 2B 5m isolated synthetic prototype benchmark

## Scope

This benchmark ran the deterministic Level 2B package generator, physical
schema/hash/row validation, global external-sort uniqueness validation, a
1,000-row PIT query, and SQLite group publication in isolated `/tmp` test
directories. It did not import the 5m package through the Center application
API. The result is prototype evidence only and does not pass Center ingestion
acceptance.

The data was generated independently with fixed seed `320054`, with five
1,000,000-row Parquet partitions. Partitions cover non-overlapping date ranges
so date pruning can skip files. All three runs produced the same
`package_id` (`2d2b256114febaa7ed10c0dc`) and verified exactly 5,000,000 rows.
Unknown unit and PIT status remained `unknown` in the global metadata.

## Environment and command

- Implementation commit: `549c36dc0ec9980a66a008f41d1de1ac0cc1cbc5`
- Python: 3.12.14
- DuckDB: 1.4.2
- Platform: Linux x86_64, glibc 2.41
- Parameters: 3 runs, 5,000,000 rows, 1,000,000 rows per partition, seed 320054

```sh
PYTHONPATH=backend/src python scripts/level2b_benchmark.py \
  --work-dir /tmp/qs-l2b-benchmark-final --runs 3 \
  --rows 5000000 --seed 320054 --partition-rows 1000000 \
  --output docs/quality/cloud-validation/level2b-5m-benchmark.json
```

## Results

| Metric | Median | Min–max |
|---|---:|---:|
| Generation | 55.628 s | 55.486–56.675 s |
| Full hash/schema/row/global uniqueness validation | 5.848 s | 5.701–6.013 s |
| PIT query P50 for one security and one date | 17.39 ms | 16.71–18.32 ms |
| PIT query P95 for one security and one date | 18.14 ms | 17.14–27.55 ms |
| SQLite group publication transaction | 1.27 ms | 1.17–1.29 ms |
| Idempotent republish | 0.20 ms | 0.19–0.21 ms |
| Parquet bytes | 28,039,431 | same in all runs |
| Package bytes (Parquet plus manifest) | 28,044,333 | same in all runs |
| CSV to Parquet compression ratio | 27.19:1 | same in all runs |
| Estimated peak staging bytes | 180,533,796 | same in all runs |
| Peak process RSS | 470,892 KiB | 442,040–488,752 KiB |

RSS is the high-water mark for each benchmark process. The staging estimate
adds previously completed Parquet partitions, the current CSV partition and
its resulting Parquet file. CSV-to-Parquet ratio compares serialized staging
CSV bytes with compressed Parquet bytes; it is not a storage ratio against a
production format. The JSON report contains all runs and median/min/max values.

## Acceptance gaps

This benchmark does not exercise `Center.publish_request`, Center metadata
registration, preview, per-partition application import, Center version
queries, Center recovery, backup/restore, task cancellation, restart recovery,
or concurrent workers against the full end-to-end coordinator. The isolated
catalog stores safe relative partition references, but it does not write or
restore the Parquet objects. The current Center API validates one in-memory
dataset at a time and has a 1,000,000-row limit; a Center-compatible streaming
partition adapter plus a unified global publication/query/backup path has not
yet been integrated. Those are outstanding gates, so these prototype results
do not establish Level 2B completion or production capacity.
