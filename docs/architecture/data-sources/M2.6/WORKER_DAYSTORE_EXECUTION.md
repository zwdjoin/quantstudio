# M2.6 Worker–DayStore execution contract

## Scope

This slice connects the existing durable local task queue and M2.5 Raw Day Store. It reuses `DayStore.ingest()` and its content-addressed immutable Parquet partitions; it does not create a second storage engine. Supported jobs are `LOCAL_FULL`, `LOCAL_INCREMENTAL` and read-only `LOCAL_QUALITY`. The incremental job currently scans the configured source snapshot and reuses unchanged content-addressed partitions; it is not a date-range backfill implementation.

All imported observations remain in Raw Dataset quarantine. The Handler records the source fingerprint, execution ID, generation, worker ID, lifecycle events and resulting Raw Dataset version. This does not publish a Standard Dataset. Price/volume/turnover semantics remain UNKNOWN and strict PIT remains disabled.

## Execution protocol

1. The explicitly enabled Worker claims one queued task. Claim increments the task attempt, which is the fencing generation, and writes a lease.
2. The Worker provides `ExecutionContext` with task/execution IDs, generation, worker ID, cancellation token, read-only lease validation, progress reporter and a context-managed commit guard.
3. `LocalDayUpdateHandler.execute(request, context)` validates the request and delegates to the existing DayStore ingest function. It checks cancellation and lease while scanning, reports progress, and passes the commit guard into the Store.
4. Before publishing the immutable partition references and version manifest, DayStore opens its SQLite write transaction and enters `TaskQueue.commit_fence()`.
5. The queue fence begins `BEGIN IMMEDIATE`, validates state, cancellation flag, generation and unexpired lease, sets `commit_started`, then retains the queue write lock while DayStore commits its own catalog transaction. A competing queue process cannot cancel, reclaim or advance the generation during this interval.
6. After both transaction scopes exit, Worker records success with the version summary. Standard Dataset publication is not part of this flow.

Queue and DayStore are separate SQLite databases, so they cannot share one atomic transaction. Recovery is explicit: if a process dies before DayStore commits, the Store transaction rolls back and the expired queue lease can be reclaimed. If DayStore commits and the process dies before task completion, the same task ID is retried; `task_publications` resolves it to the already published Raw version instead of publishing a second version. Staging/orphan partitions are retained for storage inventory and review; the Worker does not delete them.

Cancellation uses SQLite write serialization. A cancel request that commits before the publication fence is observed by the fence and prevents publication. Once the fence is acquired, cancellation waits and then returns false after the commit boundary. Every queue mutation is generation/state conditional; an expired generation cannot finish or enter the commit fence after another worker reclaims the task.

## Runtime controls and API

No Worker starts on import or by default. The local service requires an explicit `--enable-local-worker` plus `--local-day-source` and `--local-day-root`. These are local command-line paths; browser requests only select an allowlisted job type and mode. Without the opt-in, task history remains readable but task creation/retry returns `LOCAL_WORKER_DISABLED`.

The authenticated API exposes task list and worker status, task detail and event log, create, cancel, and failed-task retry. Task results include the Raw version link. Manual retry uses a stable idempotency key per failed task, so repeated clicks return one linked child task. The Data Center view displays progress, generation, start/end times, elapsed time, errors, cancellation/retry controls and event history.

## Validation boundaries

Synthetic integration tests must exercise a real Worker, real Handler and real DayStore. They do not establish real TDX field units, PIT availability, provider authorization, or Adapter admission. Before local real-file use, validate all synthetic tests and review; any real source must remain read-only, and the destination must be a separate authorized local isolation directory. No real data or detailed audit output belongs in Git or cloud services.

The local Mac validation used one authorized `.day` file copied into a private staging directory outside the repository and submitted through the Worker. The original file's device/inode/size/mtime and SHA-256 matched before and after. The import completed into an isolated Raw version on generation 2 after the first harness attempt used a non-TDX staging filename and was safely retried; the local receipt remains outside Git. Standard publication was false and strict PIT was false. This validates execution plumbing only; it does not verify units, field meaning, or Adapter admission.

## Known limits

- The Worker is a bounded single-consumer loop per enabled service process; multiple processes coordinate by SQLite leases/fencing, but throughput/concurrency tuning is not part of this slice.
- Retry uses bounded exponential backoff for automatic retry and a new linked task ID for manual retry.
- Progress reports are phase-level, not per-record.
- `LOCAL_INCREMENTAL` is full directory discovery plus immutable partition reuse; historical date backfill and provider refresh scheduling are not implemented.
- Process shutdown requests cooperative cancellation and waits for the current synchronous Handler to return; it does not terminate a process mid-SQLite commit.
- No scheduled/continuous background loop is enabled without the explicit service flag.
