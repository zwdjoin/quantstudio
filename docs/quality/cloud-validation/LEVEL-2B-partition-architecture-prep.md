# Level 2B 5m partition architecture validation prep

Status: design preparation only. Level 2A passed its synthetic Center gates; this document starts the isolated 5m architecture study. It does not implement or enable 5m imports, change Center behavior, or raise the existing 1,000,000-row per-dataset limit.

## Current baseline

Center publishes one immutable version at a time with a SQLite catalog, file hashes, request idempotency and a single set of dataset files. Its validator enforces a maximum of 1,000,000 rows for each dataset list. Level 2A demonstrated up to 1,000,000 synthetic bars through the actual Center application APIs. A 5m dataset must therefore be five or more independently validated physical partitions; five successful local imports alone cannot expose a globally published version.

## Proposed isolated manifest contract

Keep a single global package identity and a single global logical version. Add a group manifest that names every physical partition and has an explicit state transition from `PREPARING` to `VALIDATED` to `PUBLISHED` (or `FAILED`/`ABORTED`). A global version becomes visible only after the complete group is committed atomically in the catalog.

| Field | Meaning and validation |
|---|---|
| `package_id` | One deterministic ID for the entire 5m package; derived from the canonical group manifest and ordered partition identities. |
| `version_id` | One global immutable version ID referenced by Center queries and rollback. |
| `partition_id` | Stable ID derived from `package_id` plus partition sequence; globally unique. |
| `partition_sequence`, `partition_count` | Contiguous sequence `1..N`; all partitions agree on the same `N`. |
| `row_count` | Exact count, `1..1,000,000` per partition; total equals the declared global row count. |
| `primary_key_min/max` | Canonical encoded key bounds, used for diagnostics and overlap detection, never as the only proof of uniqueness. |
| `schema_fingerprint` | Hash of canonical schema field order, type, nullability and semantic version; all partitions must match. |
| `sha256`, `bytes` | Hash and byte count of each immutable Parquet object, checked before validation and again before publication/restore. |
| `quality_summary` | Per-partition counts plus global totals for valid, quarantined, missing, duplicate, conflict, unknown-unit and unknown-PIT outcomes. |
| `state` | Durable state plus attempt/error code; only global `PUBLISHED` versions may be queried. |

Unknown unit and unknown PIT availability stay unknown or fail closed. They cannot be counted as validated by global aggregation.

## Validation and publication protocol

1. Reserve a global `package_id` and `version_id` with a deterministic idempotency key. Persist the expected partition count and manifest digest.
2. Generate or resume each partition independently. Verify its package allowlist, fixed-seed provenance, schema fingerprint, row bound, SHA-256, exact row count and local key uniqueness before marking it validated.
3. Require the set of validated partition sequences to equal exactly `1..N`; reject duplicates, gaps, conflicting metadata and unexpected partitions.
4. Prove global primary-key uniqueness across partition boundaries. Use a sorted external merge or a temporary SQLite/DuckDB index on synthetic data; do not rely solely on key ranges, which can overlap or be malformed.
5. Aggregate quality counts from partition manifests and independently reconcile them to the global row count and global validation result.
6. Stage a complete group manifest and all immutable partition references. In one catalog transaction, verify all preconditions and insert the global version plus partition references, then commit. Readers resolve only the global version row, so no in-progress partition can appear as a published version.
7. On process interruption before catalog commit, keep the global version invisible and resume validation from durable partition states. On interruption after commit but before response, idempotent retry returns the same global `version_id`.
8. For rollback, atomically move the active reference to a previously published global version. Never mutate the old version's manifest or partition contents.

## Failure isolation and recovery

- A failed partition is quarantined with its partition ID, attempt count and redacted error code. Its siblings remain private staged artifacts and do not create a visible global version.
- Restart rechecks every persisted partition hash/schema/count before continuing; stale or corrupted objects are invalidated and regenerated from the fixed seed.
- Cancellation stops new work and leaves staged artifacts unavailable to queries. Cleanup follows a grace period and requires no active/uncertain publication request.
- Concurrent workers may use the existing task queue's idempotency/lease facilities for assignment, but this does not yet prove stale-worker safety: the current queue does not reclaim expired running leases with fencing tokens. The prototype must establish a durable unique constraint or compare-and-swap/fencing check at both partition and global commit before claiming that a second worker cannot publish twice.
- Backup/restore includes the group manifest and all referenced partitions. Restore validates the complete reference closure, hashes, counts and uniqueness before publishing any restored global version.

## Level 2B acceptance matrix

The isolated prototype must demonstrate all of these cases without changing the Center limit:

- Five partitions, each at or below 1m rows, produce one global 5m version only after all pass validation.
- Missing, duplicate, reordered or mixed-package partitions prevent publication.
- Cross-partition duplicate keys prevent publication, including duplicates with identical row values.
- Schema fingerprint, partition hashes, row counts and global quality totals reconcile exactly.
- Failure on any partition, during global validation, during catalog commit and after commit/before acknowledgement leaves either no visible version or one complete visible version.
- Resume after process restart reuses only verified partitions and does not create duplicate versions.
- Queries resolve a global version consistently across all partitions; date/security filters can prune relevant partitions while preserving global ordering and PIT semantics.
- Backup and restore reproduce all partition hashes, global metadata, row counts, query results and version references.
- Rollback changes the active global reference atomically and preserves both old and new immutable versions.
- Peak RSS, generation/import/query/restore P50/P95, disk bytes, file count and package/Parquet compression are recorded from at least three isolated synthetic runs.

## Risks and design decision boundary

The current single-file publication transaction is not a proven global multi-partition transaction. Reusing it repeatedly per partition would expose partial versions and is unacceptable. The prototype must first establish whether a group manifest, references and final commit can be added compatibly to the existing SQLite catalog. If catalog changes cannot guarantee atomic visibility and crash recovery, propose a separate version-group coordinator/migration with rollback and compatibility analysis. Do not relax `DATASET_LIMIT`, create public databases, use real data, or publish to a local formal database as a shortcut.

No 5m result is claimed until the acceptance matrix is implemented and independently reviewed.
