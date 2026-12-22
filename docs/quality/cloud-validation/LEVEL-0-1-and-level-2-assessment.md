# Cloud Validation Level 0/1 and Level 2 assessment

Issue #32 implementation increment. This evidence uses only checked-in structural contracts and generated synthetic rows. It is not real market-data acceptance.

## Level 0/1 implementation

- Package builder uses an explicit file allowlist. Package content outside that list is rejected by the read-only validator.
- Existing SQLite catalog DDL is exported from `datasets.store` and `datasets.day_store`; existing market schema JSON and synthetic M11 fixture are reused.
- Parquet validation publishes the allowlisted synthetic fixture through the existing `Store`, then inspects its resulting schema. The existing raw-day `SCHEMA` is independently used to create and inspect a temporary synthetic Parquet file.
- Level 1 case data is generated from fixed seed `320032`. It covers XSHG/XSHE/XBSE shapes, listed/delisted states, valid/quarantined OHLC, missing/duplicate observations, revision/version ordering, preserved source conflict, unknown-unit quarantine, and unknown-PIT exclusion. Validation requires exact equality with regeneration.
- The package includes data dictionary and Provider/DataBatch/Worker/publication contract snapshots, a migration inventory, a synthetic SQL smoke query, and expected results. The migration inventory records that the current runtime declares no migration files.
- Manifest SHA-256, byte sizes, safe paths, allowlist classifications, source commit, and package identity are checked. Secret/path scans include the manifest. Report output is outside the package; symlink output paths are rejected.
- No upload or synchronization code exists in this module.

## Verification

Environment: Linux x86_64, Python 3.12.14, DuckDB 1.4.2.

- `PYTHONPATH=/workspace/.python-deps:backend/src python -m unittest backend.tests.test_cloud_validation backend.tests.center.test_center -v`: 31/31 passed.
- `git diff --check`: passed.
- Existing raw-day store and quality test modules were attempted. Their temporary root resolves under `/tmp`, where this Cloud image has a protected `/tmp/.git` marker; the existing `external_root` safety guard rejects it. No repository behavior or guard was changed to bypass that check.
- Independent Level 2 generator/read check ran twice per size using deterministic DuckDB SQL and synthetic-only identifiers. Both Parquet SHA-256 and query aggregate matched on repeat:

| Rows | Parquet bytes | Build + count + average per run | Stable repeated SHA-256 |
|---:|---:|---:|:---:|
| 100,000 | 85,995 | 0.335s / 0.067s | yes |
| 1,000,000 | 709,691 | 0.407s / 0.399s | yes |
| 5,000,000 | 3,532,390 | 1.920s / 1.922s | yes |

The Level 2 check used deterministic columns (`instrument_id`, `trade_date`, `close`, `source`, `version`) and verified row count and average close `15.00`. Peak process RSS was 124,056 KiB. These are generator/Parquet read measurements on this Cloud instance, not Center import, PIT, quality, recovery, or application performance evidence.

## Level 2 follow-up boundary

The current Center validator caps each dataset list at 1,000,000 rows (`center_model.py`, `DATASET_LIMIT`). Therefore 100k and 1m fit the current per-dataset bound; 5m requires chunk/partition-level ingestion design or an explicitly authorized bound change. This increment does not change that financial data gate. A separate Level 2 application test should exercise idempotent import, quality, version consistency, and recovery at 100k/1m, then decide how 5m should be partitioned.

## Limitations

- The Level 1 package is intentionally small and synthetic (9 cases).
- The synthetic classifier is closed over exact allowlisted files and a fixed-seed regeneration contract; it is not a general-purpose classifier for arbitrary user files.
- ChatGPT Project file storage and Cloud Codex cross-surface visibility remain untested. No file was uploaded.
- Results do not accept real securities, real TDX files, local database copies, or any real financial data.
