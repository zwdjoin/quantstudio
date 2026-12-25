# M2.5 Raw Dataset lifecycle and storage safety

## Scope

Associated scope: user-directed M2.5 Raw Dataset intake; `REQ-DATA-0032`, `REQ-DATA-0033`, and `REQ-DATA-0037` remain subject to their existing source/acceptance review. This slice extends the local TDX Day Store. It does not create a second storage engine, a Standard Dataset, or a production Adapter.

## Lifecycle contract

The Day Store persists an append-only `day_import_events` history and a current `day_import_runs` row. The expected state path is:

```text
RECEIVED → PARSED → QUARANTINED → VALIDATED → PUBLISHED
```

`FAILED` and `CANCELLED` can terminate an incomplete run. A second `RECEIVED` event records completion of source discovery and fingerprinting after the initial run receipt. Import details contain counts, quality labels, source fingerprint, task/execution/generation/worker IDs, and version references. They do not contain source paths or raw rows.

- `RECEIVED`: candidates are discovered and content fingerprints are recorded.
- `PARSED`: raw fields have been parsed into staged immutable partitions.
- `QUARANTINED`: structural quality classifications are recorded; questionable observations remain in the Raw Dataset with their labels. `quarantined` counts structural classifications only; `unit_unverified` separately counts raw observations whose units remain unknown.
- `VALIDATED`: source identities and partition hashes have been rechecked. Units remain `UNKNOWN`, strict PIT is false, and Standard Dataset publication is false.
- `PUBLISHED`: the Raw Dataset manifest, part references, task publication idempotency row, and final lifecycle event commit in one SQLite transaction. `UNCHECKED_UNITS` rows remain raw-only, unavailable to strict PIT, and ineligible for Standard Dataset publication. This state does not mean a Standard Dataset was published.

`ingest()` accepts cancellation, progress, commit guard, task ID, execution ID, generation, and worker ID so a Worker adapter can pass the execution context. Re-execution of a task with a committed publication returns its prior version. A failed pre-commit run records a terminal event; orphan Parquet is retained for review and a retry may reuse the content-addressed partition. The M2.5 branch currently does not include the runtime Worker/handler from PR #45; the web workbench therefore exposes task history and status but disables new update enqueueing until that dependency is integrated and validated.

## Storage inspection and backup

`storage_inventory()` holds a shared writer lock while checking SQLite integrity, manifest references, part hashes, missing/corrupt parts, and unreferenced Parquet. It returns aggregate counts and never deletes files. Backups copy unique manifest-referenced parts only; orphan files remain untouched in the source and are not silently carried into a backup. Restore validates SQLite integrity and every referenced Parquet hash in the new destination.

No automatic orphan cleanup is provided. A later cleanup feature needs a separate preview, wait period, reference recheck, hash check, and audit contract before any deletion operation is introduced.

Raw store directories use owner-only permissions (`0700`); catalog, sidecar, lock, and Parquet files use `0600`. The store retains opaque raw values and file fingerprints. It does not establish vendor authorization, field units/precision/meaning, calendar truth, or historical `available_at`.

New stores create the stable private `writer.lock` before SQLite opens the catalog. Existing stores with a catalog but no lock remain readable under a catalog read lock; writes fail closed with a migration-required error so readers and writers cannot silently coordinate on different lock files.

## Validation

Synthetic tests cover ordered lifecycle transitions, failure/cancellation before publication, task idempotency, missing/stale commit guards, actual subprocess death before publication and recovery on the next ingest, symlink lock rejection, legacy lock migration refusal, path-free history, orphan detection, non-deleting behavior, orphan exclusion from backup, restore verification, and private file permissions. The M2.5 worktree ran Center discovery (**144 passed**), the financial regression driver (**167 passed**), the Web TypeScript/Vite build (passed, with the existing >500 kB chunk warning), and the Chrome preview browser check (passed with mocked API responses, including the lifecycle and storage controls). The local-only one-file import/backup/restore receipt is outside Git and was created with mode 0600. It verifies a Raw Dataset lifecycle and restored read query only; it did not use the Worker runtime or publish Standard Dataset rows. Real-data reports and datasets remain outside Git. Any real-data result is local-only and does not alter Evidence Registry status or TDX Adapter admission.

## Current integration boundary

PR #45 contains the Worker and `LocalDayUpdateHandler`, but remains an open PR against `main`; PR #59–#62 are also still open in their existing dependency stack. This M2.5 branch is based on PR #62's head and does not import PR #45's incompatible Worker/queue files. The UI therefore exposes task history, cancellation and storage status only; it disables new refresh task submission until a compatible Worker integration is merged or stacked and verified. The direct DayStore handler contract is available, but Worker execution, lease-generation fencing across the task queue and Store, retries, and process-level restart execution remain NOT VERIFIED here.
