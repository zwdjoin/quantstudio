# M2.6–M2.9 依赖集成报告

## 核查范围

本报告记录一次只读分支审计。GitHub 状态和 SHA 为核查时快照，正式审批及后续提交需重新核对。#78 的后续文档提交不改变 Worker 代码。未合并、改动 base 或推送任何下游分支。

核查时间 UTC 2026-12-24 16:36。main 的远端 SHA 为 `7b0572bc51210ec261e038ae1765a92ecb0ed04c`。

## 依赖关系

`#45 → main` 为旧实现，当前存在冲突。主链为 `#62 → #63 → #64 → #65 → #66 → #67 → #68 → #69 → #70 → #71 → #74 → #75 → #76 → #77`，#78 基于 #64。箭头表示父分支到子分支。#62 及更早分支仍须独立完成正式集成。

## 实时快照

下表 base/head 为 GitHub PR 返回值，merge-base、落后/领先提交数由本地 Git 对这两个 SHA 计算。远端分支实际 SHA 与 API base 不同处单列。所有 PR 在快照时均 OPEN、CI SUCCESS、无正式 Review 记录；#45 为 CONFLICTING，其余为 MERGEABLE。#78 的 CI 对应本次文档提交之前的 head。

| PR | Base 分支 | Base SHA | Head 分支 | Head SHA | Merge-base | 落后/领先 | CI |
|---|---|---|---|---|---|---|---|
| #45 | `main` | `2820c3013249360e3ad9dffbcfcc62a52f67ef08` | `feature/worker-handler-integration` | `0d177c943bde2966d906d9b25c12977df866607d` | `2820c3013249360e3ad9dffbcfcc62a52f67ef08` | 0/1 | [SUCCESS](https://github.com/zwdjoin/quantstudio/actions/runs/50847489971/job/156935440911) |
| #63 | `feature/m24-anomaly-analyzer` | `e47cc16b1e198b9d13c6b5dea0d4bdaf30767143` | `feature/m25-raw-dataset-lifecycle` | `1d57cc911b192e29007aa535995326f3ea6c04c7` | `e47cc16b1e198b9d13c6b5dea0d4bdaf30767143` | 0/1 | [SUCCESS](https://github.com/zwdjoin/quantstudio/actions/runs/51372036447/job/158719174278) |
| #64 | `feature/m25-raw-dataset-lifecycle` | `1d57cc911b192e29007aa535995326f3ea6c04c7` | `feature/m26-worker-daystore` | `99f14045ac19c07360106503fdcf4b996ae78825` | `1d57cc911b192e29007aa535995326f3ea6c04c7` | 0/2 | [SUCCESS](https://github.com/zwdjoin/quantstudio/actions/runs/51584788914/job/159435397770) |
| #65 | `feature/m26-worker-daystore` | `99f14045ac19c07360106503fdcf4b996ae78825` | `feature/m27-data-center` | `25e94716f53d76c0dc5067486dad22aa8b46222e` | `99f14045ac19c07360106503fdcf4b996ae78825` | 0/2 | [SUCCESS](https://github.com/zwdjoin/quantstudio/actions/runs/51592515518/job/159461109676) |
| #66 | `feature/m27-data-center` | `25e94716f53d76c0dc5067486dad22aa8b46222e` | `feature/m27-worker-monitoring` | `4d83a926da0b60befd99c8330f5bdabb7d9a5d47` | `25e94716f53d76c0dc5067486dad22aa8b46222e` | 0/4 | [SUCCESS](https://github.com/zwdjoin/quantstudio/actions/runs/51593044566/job/159462860405) |
| #67 | `feature/m27-worker-monitoring` | `4d83a926da0b60befd99c8330f5bdabb7d9a5d47` | `feature/m27-lineage` | `48e269f2ab6c8a03271910805b1f5a01eb0a4782` | `4d83a926da0b60befd99c8330f5bdabb7d9a5d47` | 0/1 | [SUCCESS](https://github.com/zwdjoin/quantstudio/actions/runs/51594518042/job/159467773313) |
| #68 | `feature/m27-lineage` | `48e269f2ab6c8a03271910805b1f5a01eb0a4782` | `feature/m281-provider-access` | `06bdaafc74c6caa5a3d1ccfdfdafaef2c38273ac` | `48e269f2ab6c8a03271910805b1f5a01eb0a4782` | 0/1 | [SUCCESS](https://github.com/zwdjoin/quantstudio/actions/runs/51600098803/job/159486452973) |
| #69 | `feature/m281-provider-access` | `06bdaafc74c6caa5a3d1ccfdfdafaef2c38273ac` | `feature/m282-calendar-quality` | `0de8d823be8ae623af4bcb82c27306e767c2882e` | `06bdaafc74c6caa5a3d1ccfdfdafaef2c38273ac` | 0/3 | [SUCCESS](https://github.com/zwdjoin/quantstudio/actions/runs/51601991825/job/159492769461) |
| #70 | `feature/m282-calendar-quality` | `0de8d823be8ae623af4bcb82c27306e767c2882e` | `feature/m283-storage-reliability` | `5842d16e31c85902d46ff68cf0e844f6b04fb23b` | `0de8d823be8ae623af4bcb82c27306e767c2882e` | 0/4 | [SUCCESS](https://github.com/zwdjoin/quantstudio/actions/runs/51602829592/job/159495562958) |
| #71 | `feature/m283-storage-reliability` | `5842d16e31c85902d46ff68cf0e844f6b04fb23b` | `feature/m28-provider-preview` | `fce5f779e81f80ae120c8a7c2f77a4567352cd04` | `5842d16e31c85902d46ff68cf0e844f6b04fb23b` | 0/3 | [SUCCESS](https://github.com/zwdjoin/quantstudio/actions/runs/51604022377/job/159499537752) |
| #74 | `feature/m28-provider-preview` | `fce5f779e81f80ae120c8a7c2f77a4567352cd04` | `feature/m291-provider-ingestion` | `38c7f2b100d8e7872c4829c8063967211aa873ff` | `fce5f779e81f80ae120c8a7c2f77a4567352cd04` | 0/1 | [SUCCESS](https://github.com/zwdjoin/quantstudio/actions/runs/51610709134/job/159521983063) |
| #75 | `feature/m291-provider-ingestion` | `38c7f2b100d8e7872c4829c8063967211aa873ff` | `feature/m292-ingestion-checkpoints` | `74aa91cfc4e215dd53f1022fea0694b78684226d` | `38c7f2b100d8e7872c4829c8063967211aa873ff` | 0/3 | [SUCCESS](https://github.com/zwdjoin/quantstudio/actions/runs/51615739497/job/159538856744) |
| #76 | `feature/m292-ingestion-checkpoints` | `74aa91cfc4e215dd53f1022fea0694b78684226d` | `feature/m292-ingestion-performance` | `03000e179ce24c12f95905b3c1efdd8c223bb71f` | `74aa91cfc4e215dd53f1022fea0694b78684226d` | 0/2 | [SUCCESS](https://github.com/zwdjoin/quantstudio/actions/runs/51617066564/job/159543325984) |
| #77 | `feature/m292-ingestion-performance` | `30936fe2ee9292862dd0a53027fe2bd72312ab43` | `feature/m292-local-raw-validation` | `aee9848a8cabe49cd5f54a8681065245d24fec90` | `30936fe2ee9292862dd0a53027fe2bd72312ab43` | 0/1 | [SUCCESS](https://github.com/zwdjoin/quantstudio/actions/runs/51616874222/job/159542685264) |
| #78 | `feature/m26-worker-daystore` | `99f14045ac19c07360106503fdcf4b996ae78825` | `feature/worker-architecture-coordination` | `0b99cc7bb8e62eb2ec7feb392b4031e6f663b3ce` | `99f14045ac19c07360106503fdcf4b996ae78825` | 0/1 | [SUCCESS](https://github.com/zwdjoin/quantstudio/actions/runs/51622960295/job/159563084579) |

## 修复传播矩阵

祖先列通过 `git merge-base --is-ancestor` 核验。事务列核查每个 head 的实际 enqueue 代码，检查 BEGIN IMMEDIATE 位于幂等查询之前，并用 #78 的测试验证行为。#65 的 `0f065a3` 已独立加入等效事务；后续保留该实现。提交祖先与行为等效是两种不同证据。

| PR | 包含 #64 | 包含 #78 | 入队事务 | #78 队列回归 | 代码差异 |
|---|---|---|---|---|---|
| #64 | 是 | 否 | 无 | 原始缺陷对照失败 | Worker/Handler/DayStore 基线 |
| #65 | 是 | 否 | 有 | 本地通过 | 来源启停及队列事务 |
| #66 | 是 | 否 | 有 | 本地通过 | Worker 监控 |
| #67 | 是 | 否 | 有 | 本地通过 | 版本血缘 |
| #68 | 是 | 否 | 有 | 本地通过 | Provider 与用途授权 |
| #69 | 是 | 否 | 有 | 本地通过 | 交易日历与质量 |
| #70 | 是 | 否 | 有 | 本地通过 | 存储可靠性 |
| #71 | 是 | 否 | 有 | 本地通过 | 来源预览 |
| #74 | 是 | 否 | 有 | 本地通过 | Provider 导入 |
| #75 | 是 | 否 | 有 | 本地通过 | 页级检查点与 fencing |
| #76 | 是 | 否 | 有 | 本地通过 | 检查点监控及性能 |
| #77 | 是 | 否 | 有 | 本地通过 | 本地 Raw 验证 |
| #78 | 是 | 是 | 有 | 原 PR 本地通过 | 入队事务修复 |

下游的 #78 新增测试未因此自动进入分支；上述队列测试是在独立 Git 快照中运行的 #78 测试。#45 不包含 #64 或 #78。各链相邻 base 与父 head 相同，唯 #77 的 API base 与 #76 当前 head 不同。其 base 为 `30936fe2ee9292862dd0a53027fe2bd72312ab43`，#76 head 为 `03000e179ce24c12f95905b3c1efdd8c223bb71f`。前者是后者祖先，差异仅为 CHECKPOINTS_AND_PERFORMANCE.md 的基准说明一行。#77 未继承该文档修订；其代码基线未因此缺失。

## 冲突与传播方案

`git merge-tree --write-tree <下游 head> <#78 head>` 预演显示 #64 可干净合并；#65–#77 直接合入 #78 会在 task_queue.py 冲突。下游已有事务及来源授权逻辑，不能用 #78 整文件覆盖。无需在 #78 正式合入前改动下游。

建议先完成 #78 正式审批，在获准后合入 #64 分支。同步时按父子关系逐级将更新的父分支合入子分支，冲突处保留下游来源授权、检查点 fencing 和现有事务，避免重复 BEGIN；保留并发回归测试。每个新 head 必须重新运行相应 CI。#77 可在同一正常同步中接收 #76 文档修订。上述同步尚未执行。

正式审查顺序建议先核对 #63 的上游 #62，再审查 #64、#78、#65 及其后续。各 PR base 均为堆叠分支，直接按此顺序逐个合并并不能自动把后续改动送入 main。实际合并需维护者授权并选择完整堆叠集成方案，逐次重新核对扩大的差异、CI 和审批；在保持 base 不变的条件下，可在审批完成后将下游依次合入父分支，最后将汇总后的上游合入 main。#45 保留开放，待维护者决定关闭或归档。

## 验证证据

- #64 原始版本运行 #78 队列测试出现唯一键冲突及容量超限，符合负对照预期。#65、#66、#67、#68、#69、#70、#71、#74、#75、#76、#77 的独立快照均通过 11 项队列测试。
- #77 快照运行 Provider 导入 12 项、检查点 6 项、Worker 10 项、Handler 5 项、DayStore 16 项通过。金融与 Center 合计 246 项、Level 2 12 项、Level 2B 31 项通过。
- #77 快照执行 Web TypeScript/Vite 构建及 Chrome HTTP 导入联调通过，使用合成数据和实际 Worker、Handler、DayStore。备份恢复由相关 DayStore 和导入测试覆盖。
- 快照测试使用 `python -m unittest discover -s backend/tests/center -p test_task_queue.py`（#78 测试单独载入），以及 `python scripts/financial_test_driver.py <临时报告>`、`python -m unittest discover -s backend/tests/level2 -p "test*.py"`、`python -m pytest -q backend/tests/level2b backend/tests/test_cloud_validation_partitions.py`、`npm run build --prefix apps/web -- --mode review`、`npm run test:import:http --prefix apps/web`。未访问真实数据。
- 以上测试对应表中原始 head。#78 的 CI 不能替代下游 CI；此报告未模拟审批后的合并结果。快照首次测试因未包含测试夹具/前端契约文件或未使用虚拟环境而失败，补齐后重跑通过。

## 未解决与 M2.10 准备

- 所有正式账户审批仍待完成。#78 的报告提交将触发新的 CI；须核对新 head 后再提交正式审批。
- #78 修复的语义已存在于下游，但提交祖先和新增测试尚未传播。合并后需确认每个目标分支的代码及测试，避免把已有等效事务重复引入。
- M2.10 继续复用 TaskQueue、Worker、Handler、DayStore 和检查点契约。跨库发布恢复依赖 task_publications；长时间 SQLite 写锁仍可能超时。字段单位和 PIT 门禁保持原状态。

## 各 PR 代码差异索引

以下按各 PR 的 base...head 统计，重点列出执行与存储相关文件。git cherry 未发现各 head 相对其 API base 的重复补丁提交。此检查不证明不同提交之间没有等效实现。

| PR | 变更文件数 | 执行与存储文件 |
|---|---:|---|
| #45 | 11 | `backend/src/pfrt/datasets/day_store.py`, `backend/src/pfrt/datasets/update_handler.py`, `backend/src/pfrt/market/execution.py`, `backend/src/pfrt/market/task_queue.py`, `backend/src/pfrt/market/worker.py` |
| #63 | 9 | `backend/src/pfrt/datasets/day_store.py` |
| #64 | 17 | `backend/src/pfrt/datasets/day_store.py`, `backend/src/pfrt/datasets/update_handler.py`, `backend/src/pfrt/market/execution.py`, `backend/src/pfrt/market/task_queue.py`, `backend/src/pfrt/market/worker.py` |
| #65 | 21 | `backend/src/pfrt/datasets/day_store.py`, `backend/src/pfrt/datasets/update_handler.py`, `backend/src/pfrt/market/execution.py`, `backend/src/pfrt/market/task_queue.py`, `backend/src/pfrt/market/worker.py` |
| #66 | 8 | `backend/src/pfrt/market/task_queue.py`, `backend/src/pfrt/market/worker.py` |
| #67 | 6 | 无 |
| #68 | 10 | 无 |
| #69 | 12 | 无 |
| #70 | 13 | `backend/src/pfrt/datasets/day_store.py`, `backend/src/pfrt/market/task_queue.py` |
| #71 | 8 | 无 |
| #74 | 13 | `backend/src/pfrt/datasets/day_store.py`, `backend/src/pfrt/datasets/provider_ingestion.py` |
| #75 | 8 | `backend/src/pfrt/datasets/provider_checkpoint.py`, `backend/src/pfrt/datasets/provider_ingestion.py`, `backend/src/pfrt/market/execution.py`, `backend/src/pfrt/market/task_queue.py`, `backend/src/pfrt/market/worker.py` |
| #76 | 11 | `backend/src/pfrt/datasets/provider_ingestion.py` |
| #77 | 3 | 无 |
| #78 | 4 | `backend/src/pfrt/market/task_queue.py` |

#75 在 Worker 中提供检查点守卫，并在 DayStore 中保存页与版本；#76 增加监控及基准，#77 增加本地 Raw 验证。核查 #77 的检查点测试覆盖超时续采、提交失败、损坏拒绝、取消恢复以及提交后崩溃重放。
