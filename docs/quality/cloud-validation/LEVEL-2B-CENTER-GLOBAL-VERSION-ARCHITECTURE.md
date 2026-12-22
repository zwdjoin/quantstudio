# Center multi-partition global version architecture proposal

## Phase 2 Center integration status

The implementation on `feature/32-level2b-partition-prototype` now places
partition-group metadata in Center's existing `catalog.sqlite`. Partition
files are written and fsynced as private immutable objects first. One
`BEGIN IMMEDIATE` transaction then inserts all child snapshots and membership
references, the complete global manifest, a single visible global version, and
the durable active-version pointer. A pre-commit failure leaves only private
orphan files; a lost acknowledgement after commit is resolved by the request
identity and returns the same global version.

Center's `latest_version`, `list_versions`, `catalog_summary`, `manifest`,
`verify`, `fetch`, `reference`, `recover`, backup, restore, and rollback paths
understand logical global versions. Child partition IDs are rejected by
ordinary Center reads and never appear in ordinary version enumeration. Group
queries bind one global version and use one DuckDB query across the referenced
Parquet set for PIT filtering, revision selection, ordering, and bounded
pagination. Rollback switches the durable active pointer without changing old
objects. The market API refreshes its cached active snapshot when another
Center instance changes that pointer.

Publication uses a SQLite reservation with a monotonic fencing token. Expired
workers cannot commit after a newer worker takes over. A per-Center-instance
reentrant lock protects the shared request metadata used by ordinary and group
publishes. The lease defaults to 120 seconds and is conditionally renewed every
at most 30 seconds while the publisher is alive. Renewal compares package,
request, token, and the still-unexpired lease, so an expired worker cannot
revive its old reservation. `recover()` removes expired reservations and keeps
live ones. A process-crash test exits inside the SQLite publication transaction,
then verifies rollback visibility, expiry cleanup after restart, stale-token
rejection, and one-version idempotent retry. A live slow publisher test proves
that heartbeat renewal extends beyond one lease interval.

Tests cover pre-commit visibility from a second Center connection, post-commit
idempotency, child hiding, multi-partition master identity, PIT revisions,
rollback, backup/restore, HTTP version/catalog/query routes, same-package
reservation/fencing, cross-instance active refresh, and concurrent packages
on one Center instance. The full three-run Center 5m results are recorded in
`level2b-center-5m-run-{1,2,3}.json` and summarized in the benchmark report.
Post-recovery full-scale evidence at the current lease implementation is
recorded separately in `level2b-center-5m-lease-recovery-run.json`; it is not
mixed into the earlier three-run timing distribution.

## Evidence from the isolated prototype

The following initial evidence describes the earlier adapter-only prototype,
before the Center-native group transaction above was added.

One fixed-seed 5m package was imported through five existing `Center.publish_request`
calls, each with 1,000,000 rows. Import took 431.579 seconds and the process
reached 3,749,048 KiB RSS. Center backup/restore preserved all five child
versions and an application query matched after restore.

The prototype's separate SQLite group catalog prevents its own group query API
from resolving the group until a single published group manifest exists.
However, `Center.list_versions()` exposes each child version as soon as its
individual `publish_request` commits. This is a direct counterexample to full
Center-level atomic visibility. The group adapter is suitable for isolated
architecture research only.

## Recommended design

Keep physical partition files immutable and preserve the current 1,000,000-row
per-dataset validation limit. Add a group namespace to Center's existing SQLite
catalog rather than creating a second user-facing data center.

### Catalog objects

- `partition_groups`: global package/version/request identity, expected row and
  partition counts, schema fingerprint, classification, group state, manifest
  digest, and fencing generation.
- `group_partitions`: group ID, partition ID/sequence, relative object path,
  row count, primary-key/date bounds, schema fingerprint, SHA-256, bytes, and
  per-partition quality status.
- `published_groups`: one logical global version, canonical global manifest,
  manifest digest, and publication timestamp.
- Optional `active_group_versions`: dataset-to-global-version pointer changed
  atomically for activation/rollback.

Unpublished group and partition rows are never included by ordinary version
listing or query methods. Existing `snapshots` remain unchanged for single-file
Center versions.

### Write and publish flow

1. Reserve the global request idempotency key and a fencing generation in one
   SQLite transaction.
2. Validate each <=1m partition through Center's shared schema/quality contract,
   write it under a group-scoped staging namespace, fsync it, hash it, and
   atomically promote it to an immutable relative object path.
3. Register partition metadata with a compare-and-swap check on group state and
   fencing generation. A reclaimed worker cannot register or publish with an
   old generation.
4. Run actual global uniqueness and quality validation across all partition
   objects using external sort. Verify package identity, partition sequence,
   row/schema/hash/date bounds, total rows, and unknown unit/PIT status.
5. In one `BEGIN IMMEDIATE` catalog transaction, recheck the complete partition
   set and hashes; insert the published global version, canonical manifest, and
   all partition references; transition the group to `PUBLISHED`.
6. Only `PUBLISHED` global versions are returned by `latest_version`,
   `list_versions`, query, backup, and rollback APIs. Child object paths are not
   listed as standalone versions.

A lost acknowledgement after commit is resolved by the request ID and returns
its original global version. A crash before commit leaves no visible global
version; durable partition files can be verified and reused. Stale workers are
fenced by generation compare-and-swap, not only lease time.

### Query and PIT behavior

`Center.fetch` accepts a global version ID and resolves exactly the immutable
partition reference set in its published manifest. It verifies references,
validates date bounds before pruning, and applies each filter and PIT cutoff.
A disk-backed global sort/merge selects the highest revision available by the
cutoff and emits a deterministic bounded page. Unknown `available_at` remains
excluded in strict PIT mode. Duplicate business-key/revision rows fail closed
across partitions.

### Backup, restore, and rollback

A backup captures a complete global-version closure: catalog manifest, every
referenced partition, schema fingerprint, quality summary, and digest. Restore
copies to an isolated staging root, verifies every file and global key/quality
constraint, and publishes the restored logical version in one catalog
transaction. Rollback atomically switches the active global-version pointer;
old partition objects and manifests remain immutable.

## Failure and migration risks

| Area | Risk | Required control |
|---|---|---|
| Catalog migration | Existing Center versions may be misread as group versions | Additive schema; retain old tables/semantics and test old catalog recovery |
| Visibility | Child objects could leak through ordinary APIs | Hide group objects from all standard listing/query routes until global commit |
| Atomicity | Files may outlive a failed transaction | Keep unreferenced objects private; conservative grace-period cleanup |
| Stale workers | An old worker can publish after lease expiry | Monotonic fencing generation checked in every mutation and final transaction |
| PIT | Revisions can cross partitions | Global business-key/revision uniqueness and external-sort PIT merge |
| Backup | Catalog references can outlive missing objects | Backup/restore the full closure and verify hashes before publication |
| Disk | Temporary CSV/Parquet and backups need extra space | Preflight estimated peak staging/backup capacity; never touch formal roots in tests |
| Compatibility | Existing clients expect a single file per version | Preserve single-version behavior; add explicit global-version query semantics |

The single largest change is the visibility contract: existing `Center` APIs
must understand a global version group, not just the adapter. That decision
requires review of catalog migration and client compatibility before production
integration. It does not require increasing the current physical dataset cap.

## Acceptance before merging the production integration

- Child partitions cannot appear in ordinary Center listings before global
  publication.
- One transaction publishes the full group or none of it.
- Full 5m application query, pagination, PIT, failure, stale-worker, restart,
  backup, restore, and rollback tests pass through Center APIs.
- Three independent Center-level performance runs are reported with generation,
  per-partition import, validation, query P50/P95, restore, RSS, disk and
  compression measures.
- Existing single-file Center and finance regression/CI gates remain green.
