# Level 2B bounded synthetic partition generator

`pfrt.cloud_validation_partitions.generate_partition_package` creates an isolated,
fixed-seed package of synthetic daily bars. It writes each partition through a
single temporary CSV staging file and DuckDB `COPY` to ZSTD Parquet, then fsyncs
and atomically renames the Parquet object before including it in `manifest.json`.
The Python generator emits one row at a time; it never builds a whole dataset or
partition as Python dictionaries. Peak process memory also includes DuckDB's
Parquet writer buffers and is not a fixed byte ceiling. Disk staging temporarily
requires the current CSV partition plus its resulting Parquet object; the CSV
is removed once the partition is durable.

The output directory must be absent or empty. Each part is at most 1,000,000
rows. The default target is 5,000,000 rows (five partitions). The generator
accepts `expected_rows` for small tests, and `partition_rows` for boundary tests.
Each row is derived from a global ordinal and fixed seed, so a partition's
records can be regenerated independently. `request_id` is operational metadata
and does not affect package identity or Parquet content.

The package manifest contains a stable package/global-version identity,
generator and source commit, schema fingerprint, primary key, per-partition
ordinal bounds, row count, key bounds, byte count, SHA-256, and synthetic
classification. `validate_partition_package` enforces the file allowlist,
manifest identity, checksums, Parquet schema, row counts, and unknown unit/PIT
status. It does not publish a Center version or perform global cross-partition
deduplication; those remain responsibilities of the Level 2B coordinator and
global validator.

Focused tests:

```sh
PYTHONPATH=backend/src python -m pytest backend/tests/test_cloud_validation_partitions.py -q
```

The smoke tests use 17 rows and do not claim 5m scale, Center application
ingestion, global uniqueness, performance, or recovery acceptance.
