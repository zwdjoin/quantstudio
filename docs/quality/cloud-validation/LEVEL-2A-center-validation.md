# Level 2A Center synthetic validation

This report records software and capacity checks against the existing Center APIs. Inputs were generated independently with fixed seed `320032`; no real financial data, local database, database backup, credentials, or user path was read or used. Results are synthetic-only evidence and do not establish real financial-data acceptance.

## Method

- Scales: 100,000 and 1,000,000 `market_bar` rows, each in its own temporary synthetic package and Center root.
- Generator: `center-scale-v1`; each generated package is gzip JSON with a manifest, SHA-256, package ID, allowlisted path, exact schema and seed-regenerated content check.
- Import: package write, read/hash/content validation, then `Center.publish_request`; Center manifest strict verification and Parquet SHA validation follow.
- Query: full-row PIT query, single-security query, ten-security bounded date-range query, and bounded post-backup/post-restore verification are measured in three fresh processes per scale. Queries are through `Center.fetch`.
- Consistency: same-key reimport, recovery, full backup and restore are checked. Backup/restore checks version/manifest and bounded query equality. Small-package tests separately cover worker races, cancellation/retry, publish failpoints, quarantine, unknown-unit/PIT rejection and backup references.
- Preview: existing preflight validation uses a 100-row sample because the HTTP JSON ingress is capped at 64 KiB. Full-size import is exercised through the package reader and Center API; no claim is made that the full payload passed the current HTTP preview endpoint.
- The Center 1,000,000-row per-dataset limit remains unchanged.

## Environment

- Python 3.12.14, DuckDB 1.4.2, Linux x86_64, glibc 2.41, 3 CPUs.
- PyArrow is unavailable; Center uses DuckDB for Parquet writing and queries.
- Seed `320032`; package code commit `3a50d59b0ab972d202d0f40678759162e7faa3b0`.
- Full per-run package IDs, bytes, hashes, query timings, recovery, backup/restore, RSS and disk measurements are recorded in [100k JSON](level2a-100k.json) and [1m JSON](level2a-1m.json).

## Results

| Rows | Package write/read median | Center import | Full PIT query | Single security | Ten-security range | Reimport | Recovery | Backup / restore | Peak RSS | Parquet / Center disk |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 100,000 | 1.878 / 0.526 s | 6.913 s | 0.927 s | 0.034 s | 0.119 s | 3.231 s | 0.005 s | 0.126 / 0.011 s | 537 MB | 2.80 / 3.08 MB |
| 1,000,000 | 18.679 / 7.140 s | 71.104 s | 11.539 s | 0.060 s | 0.197 s | 36.635 s | 0.026 s | 0.330 / 0.059 s | 3.74 GB | 28.00 / 29.02 MB |

The gzip member compression ratios are 10.34x at both sizes. Each scale completed three serial, isolated repetitions. The benchmark JSON includes each observation and median, min/max/range and P50/P95 summaries. Peak RSS is a fresh-process high-water mark. Each scale produced one Parquet file and one published version per isolated run.

The 12 Level 2 tests passed after integration, including the two scale imports, package tampering and allowlist cases, Center query contract, idempotency, concurrent task claim, failure recovery and backup restore.

## Quality and safety results

- Synthetic OHLC/calendar/schema checks passed through Center validation.
- A quarantined row remains quarantined and cannot be queried.
- Unknown unit and missing PIT availability are rejected before request or version registration; they are not upgraded to validated data.
- Duplicate package/task keys, concurrent worker claiming, cancellation/retry/restart, publication interruptions and backup/restore integrity pass on isolated synthetic fixtures.
- The scale package rejects fake identifiers even after the attacker recomputes data SHA-256 and package ID. Unexpected files, including nested `manifest.json`, fail the allowlist.
- No upload path or formal database is used.

## Boundary

Level 2A's requested 100k/1m synthetic Center checks are complete. Level 2B's 5m partition prototype and Level 3 are not run. They must be reported separately; no result here should be interpreted as acceptance of real financial records.
