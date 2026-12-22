# Level 2B Center application adapter check

The new `pfrt.cloud_validation_center_partitions` adapter reads one synthetic
Parquet partition at a time, validates its declared row cap, converts only that
partition to Center's schema, and calls the existing `Center.publish_request`.
Its query adapter calls `Center.fetch` once per partition version, merges by the
Center market-bar key, and applies global pagination. No Center core files or
formal data roots are changed.

A small three-partition synthetic package (17 rows total, partition sizes
8/8/1) passed actual Center import, strict manifest verification, repeat
request idempotency, PIT-filtered Center fetch, Center backup/restore, and
SQLite global catalog backup/manifest comparison. Command:

```sh
PYTHONPATH=backend/src python -m pytest -q \
  backend/tests/level2b/test_center_partition_adapter.py
```

This is an API contract test, not a 5m Center import benchmark. The adapter
materializes at most one partition as Python rows at a time because the current
Center API accepts full lists. At 1m rows, that inherits the high memory cost
measured in Level 2A. It also creates ordinary individually visible Center
versions for each partition; a caller must gate group queries through the
separate published global manifest. The existing Center API has no hidden
partition staging primitive, so this adapter does not prove single-transaction
atomic visibility inside Center or complete closure backup/recovery for a
5m group. The 5m integrated Center path remains an architecture gap.

The Level 2B manifest retains `global_unit_status=unknown` and
`global_pit_status=unknown`. The adapter maps the synthetic package's source
tag to Center's existing `synthetic-m11` fixture allowlist solely to exercise
Center validation; the generated rows are synthetic and not sourced from
existing fixtures or financial records.
