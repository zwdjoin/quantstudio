# Worker 架构协调

## 范围与结论

本次比较 PR #45（main → 0d177c943bde2966d906d9b25c12977df866607d）与 PR #64（#63 → 99f14045ac19c07360106503fdcf4b996ae78825）。选用 #64 的 Worker、TaskQueue、Handler 和 DayStore 为唯一实现基线。#45 保留开放供正式处置，未合并、关闭或修改其 base。此决策仍需通过各 PR 的正式审批和集成门禁。

#45 的审查基线为 2820c3013249360e3ad9dffbcfcc62a52f67ef08。核对采用各 PR 的 base/head 差异，两个差异的基线不同，文件修改量不能直接相减。#45 当前与 main 存在合并冲突；#63、#64 保持原依赖。

## 职责与差异

| 模块 | #45 | #64 与处理 |
| --- | --- | --- |
| Worker | 轮询、心跳、执行和取消 | 复用统一执行循环与租约检查；不引入第二套调度 |
| TaskQueue | 持久化及自动重试；初始化会重排所有 running | 仅回收过期租约，支持手动重试父子关系、generation 和提交 fencing |
| Handler | 执行上下文、结果与本地日线处理 | 复用同类协议，执行时传入守卫、进度和取消；两者都没有独立历史补缺实现 |
| DayStore | 提交前布尔检查 | 采用上下文管理提交守卫，持队列写锁直至目录事务提交；保留不可变分区、版本和任务发布记录 |
| API 与 Web | 任务创建、状态和展示 | 采用 #64 已连接的任务、事件、取消、重试及版本查询 |
| 验证 | Worker 与 Handler 专项 | 保留 #64 的租约、真实 Handler、进程崩溃和 HTTP 联调测试 |

#45 的布尔检查与存储提交之间存在竞争窗口，且新队列会重排仍有有效租约的任务。#64 的提交守卫在队列 SQLite 写事务中校验状态、取消、generation 和租约，并持锁跨越 DayStore 元数据提交。两个数据库无法合并为单一事务，发布后、任务确认前崩溃通过同一 task_id 的 task_publications 恢复原版本。不可变分区不由 Worker 删除。

本协调切片补充入队写事务，覆盖幂等查询、容量检查、任务及事件插入，避免独立队列并发提交时的竞争。新增跨实例同步起跑测试。另为研究 HTTP 测试支持与其他浏览器测试一致的 Chrome 可执行文件配置。

## 文件审查范围

#45 修改或新增以下文件

- apps/web/src/RawCatalog.tsx
- backend/src/pfrt/datasets/day_store.py
- backend/src/pfrt/datasets/update_handler.py
- backend/src/pfrt/market/{api,execution,serve,task_queue,worker}.py
- backend/tests/center/{test_local_day_api,test_update_handler,test_worker}.py

#64 修改或新增以下文件

- apps/web/src/RawCatalog.tsx
- apps/web/tests/import_http_browser_test.mjs
- backend/src/pfrt/datasets/{day_store,update_handler}.py
- backend/src/pfrt/market/{api,execution,serve,task_queue,worker}.py
- backend/tests/center/{test_day_store,test_local_day_api,test_task_queue,test_update_handler,test_worker}.py
- backend/tests/level2/test_consistency_recovery.py
- backend/tests/market/prepare_worker_http_fixture.py
- docs/architecture/data-sources/M2.6/WORKER_DAYSTORE_EXECUTION.md

## 唯一执行路径

Provider 按用途授权读取，TaskQueue 持久化状态并管理租约与重试，Worker 协调执行，Handler 转换批次并调用 DayStore，DayStore 提交不可变分区和版本清单。发布记录与版本同事务写入，队列随后确认完成。取消与提交在队列写锁处排序。Provider 和 Handler 均不得另建任务状态机。

后续 #65–#71、#74–#77 的分支链继承 #64，#74 的 Provider 导入及后续检查点沿用其队列与提交守卫。#45 不在该链内。协调修复合并前，各后续分支不会自动包含本切片；集成时须验证其是否已通过正常合并传播，不改动现有 PR base。

## 集成与限制

先完成 #63 的正式审查和集成，再核对 #64 的实际差异、CI 和审批；协调 PR 以 #64 为 base。后续依原依赖顺序处理。#45 不应直接合入该链，是否关闭由维护者决定。所有合并均需单独授权和正式门禁。

三位独立技术 Reviewer 分别审查队列、存储及跨模块边界，未发现新增 P0/P1。技术审查不替代 GitHub 正式审批。并发入队新增测试使用独立连接与线程；进程级提交与崩溃恢复由既有测试覆盖。未进行真实数据访问。跨库恢复仍依赖发布记录，SQLite 长事务竞争可能触发忙等待超时。

## 本地验证

- `PYTHONPATH=backend/src python scripts/financial_test_driver.py <临时报告>`，189 项通过，包含 Center 与金融测试。
- `python -m unittest discover -s backend/tests/center -p test_task_queue.py`，11 项通过；Worker 10 项、Handler 5 项、DayStore 16 项通过。
- `python -m unittest discover -s backend/tests/level2 -p 'test*.py'`，12 项通过。
- `python -m pytest -q backend/tests/level2b backend/tests/test_cloud_validation_partitions.py`，31 项通过，8 条弃用警告。
- Web TypeScript/Vite 构建、预览浏览器测试、导入与研究 HTTP 浏览器测试通过。导入测试启用真实 Worker、Handler 和 DayStore，使用合成数据；预览测试使用 Mock API。
- `git diff --check` 通过。GitHub CI 与正式 Review 以 PR 当前 head 的实时结果为准。
