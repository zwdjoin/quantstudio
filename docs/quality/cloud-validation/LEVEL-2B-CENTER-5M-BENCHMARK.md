# Level 2B Center 5m benchmark

三轮均为独立固定 seed 合成数据运行，经过 Center 原生分区发布、global version 查询、幂等重试、Center 备份及恢复；恢复后查询与发布后结果逐行一致。每个分区最多 1,000,000 行。查询和版本列表各采样 20 次。

- Code commit: `d36955eee276560640779461a10ae103fcb580e0`
- Provenance: this commit descends from the stable synthetic master fix `98403f8b1b863868ab137a156ae0789d58cc7915`. The initial failed attempt ran earlier at `ff24d80`; `d36955e` adds its failure record, and its tree already contains the fix. The benchmark harness records the checked-out HEAD at each successful run start.
- package_id: `e649660b86fc0643097211b5`
- global_version_id: `c87a8183c84559842809a3dcdf67b4f0`
- Seed: `320054`
- Environment: Python 3.12.14, DuckDB 1.4.2, PyArrow not-installed
- Three rounds: 5,000,000 rows, five partitions, each independent package/Center/backup/restore root.
- All three Center imports, version list checks, Center queries, idempotent reimports, backups, restores, and restore query parity checks passed.
- No real database or market records were read or modified.

| Metric | Run 1 | Run 2 | Run 3 | Median | Min–max |
|---|---:|---:|---:|---:|---:|
| Generator, seconds | 56.691 | 56.496 | 56.221 | 56.496 | 56.221–56.691 |
| Package schema and global quality validation, seconds | 5.850 | 6.116 | 5.866 | 5.866 | 5.850–6.116 |
| Center partition conversion and write, seconds | 279.685 | 289.061 | 289.276 | 289.061 | 279.685–289.276 |
| Center global uniqueness check, seconds | 4.914 | 5.102 | 4.811 | 4.914 | 4.811–5.102 |
| Center catalog transaction, seconds | 0.163 | 0.160 | 0.158 | 0.160 | 0.158–0.163 |
| Center group import total, seconds | 284.930 | 294.499 | 294.401 | 294.401 | 284.930–294.499 |
| Idempotent repeat import, seconds | 0.116 | 0.114 | 0.141 | 0.116 | 0.114–0.141 |
| Center query P50, seconds | 0.152 | 0.157 | 0.151 | 0.152 | 0.151–0.157 |
| Center query P95, seconds | 0.306 | 0.220 | 0.193 | 0.220 | 0.193–0.306 |
| Center version list P50, seconds | 0.011 | 0.010 | 0.012 | 0.011 | 0.010–0.012 |
| Center version list P95, seconds | 0.013 | 0.012 | 0.053 | 0.013 | 0.012–0.053 |
| Center backup, seconds | 0.454 | 0.423 | 0.434 | 0.434 | 0.423–0.454 |
| Center restore, seconds | 0.587 | 0.563 | 0.529 | 0.563 | 0.529–0.587 |
| Peak RSS, KiB | 3,675,520 | 3,681,580 | 3,672,924 | 3,675,520 | 3,672,924–3,681,580 |
| Disk bytes across package, Center, backup, restore | 271,074,317 | 271,074,317 | 271,074,317 | 271,074,317 | 271,074,317–271,074,317 |
| Center Parquet files | 5 | 5 | 5 | 5 | 5–5 |
| Center Parquet bytes | 57,683,108 | 57,683,108 | 57,683,108 | 57,683,108 | 57,683,108–57,683,108 |
| Package Parquet bytes | 28,039,431 | 28,039,431 | 28,039,431 | 28,039,431 | 28,039,431–28,039,431 |
| Generator source CSV bytes | 762,471,844 | 762,471,844 | 762,471,844 | 762,471,844 | 762,471,844–762,471,844 |
| CSV-to-package-Parquet ratio | 27.193× | 27.193× | 27.193× | 27.193× | 27.193×–27.193× |
| CSV-to-Center-Parquet ratio | 13.218× | 13.218× | 13.218× | 13.218× | 13.218×–13.218× |

## Per-run results

### Run 1

- Result: [`level2b-center-5m-run-1.json`](level2b-center-5m-run-1.json)
- package_id: `e649660b86fc0643097211b5`; global_version_id: `c87a8183c84559842809a3dcdf67b4f0`
- Restore query parity: `True`; rows returned by the sampled Center query: `1000`.

### Run 2

- Result: [`level2b-center-5m-run-2.json`](level2b-center-5m-run-2.json)
- package_id: `e649660b86fc0643097211b5`; global_version_id: `c87a8183c84559842809a3dcdf67b4f0`
- Restore query parity: `True`; rows returned by the sampled Center query: `1000`.

### Run 3

- Result: [`level2b-center-5m-run-3.json`](level2b-center-5m-run-3.json)
- package_id: `e649660b86fc0643097211b5`; global_version_id: `c87a8183c84559842809a3dcdf67b4f0`
- Restore query parity: `True`; rows returned by the sampled Center query: `1000`.

## Failure and correction

The first attempt failed before global publish because a synthetic security master field depended on the partition-local first date. Center listed zero visible versions and retained one unreferenced object directory. The adapter now derives identity fields from stable instrument IDs and a global synthetic inception date. A two-partition overlap test passed before the three full reruns. See [`level2b-center-5m-failed-attempt-1.json`](level2b-center-5m-failed-attempt-1.json).

## Interpretation

These figures validate the synthetic Center application path only. They are not evidence of acceptance on real financial data. PyArrow is absent in this environment; Center writes/queries use the existing DuckDB-based path. A crashed group publisher retains a fencing reservation for up to one hour before retry can take over.

The three performance runs predate the lease-recovery closure. They measured the earlier one-hour reservation without renewal. Their historical medians are retained as measured and do not include heartbeat overhead.

After lease recovery was added, one full 5m Center run at commit `0b863e16bdde1ef6cdc82c6d2ac3f4f8e3bdd52a` completed with the 120-second lease and 30-second heartbeat. It took 286.668 seconds for Center import (281.452 seconds partition conversion/write, 4.889 seconds global dedup, 0.156 seconds catalog publish), and passed idempotent reimport, backup, restore, and restored-query parity. During import, sampled SQLite state showed zero visible versions, zero snapshots, and zero group members while the reservation remained renewed with 103.58 and 115.90 seconds remaining at approximately 157 and 340 seconds. This single post-change run validates long-running lease liveness and atomic visibility; it is not mixed into the earlier three-run performance statistics. Full raw measurements are in [`level2b-center-5m-lease-recovery-run.json`](level2b-center-5m-lease-recovery-run.json).
