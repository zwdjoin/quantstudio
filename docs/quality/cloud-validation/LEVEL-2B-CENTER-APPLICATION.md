# Level 2B Center application path check

A single full 5m synthetic package was generated with seed `320054` and imported
partition-by-partition through the existing `Center.publish_request` API. Each
of five physical Parquet partitions contained 1,000,000 rows. The import used a
dedicated temporary Center root and the existing validator, publisher, query,
and backup APIs. A published global SQLite group manifest referenced the five
Center version objects. Group queries were rejected before global publication
and succeeded after publication. A single-security/date query returned one row;
Center backup and restore preserved all five versions and returned the same
query result.

The one-run results, including commit, package identity, environment, elapsed
time, and peak RSS, are in `level2b-5m-center-app.json`. Center application
import took 431.579 seconds and process peak RSS was 3,749,048 KiB. This is
consistent with the existing full-payload Center memory path and should not be
read as a streaming import result.

## Visibility and recovery boundary

The standard Center catalog lists the five child versions individually in the
isolated test root. The adapter's global query entry point requires the group
manifest state `PUBLISHED`, so group queries cannot observe a partial group.
However, ordinary `Center.list_versions()` still exposes child versions before
the group commit. The current Center catalog therefore does not provide a
single atomic global version view. A production-compatible design must stage
partition versions behind a group namespace or add global-version-aware Center
catalog/query/backup references. The temporary test root was never used as a
formal database.

Only one full-5m Center import/restore run was performed. The three-run
performance report in `LEVEL-2B-5M-BENCHMARK.md` covers the isolated streaming
partition pipeline; it is not a three-run Center application performance
benchmark. Full recovery/failure/concurrency closure through Center remains
open.
