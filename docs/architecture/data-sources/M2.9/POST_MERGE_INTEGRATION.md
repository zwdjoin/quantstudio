# M2.9.2 合并后集成检查

基线为 `48bba2fe2803a95638e4b511921a026f6c9cc702`。#76 和 #77 已合并，main 的 [CI](https://github.com/zwdjoin/quantstudio/actions/runs/51781063480) 成功。本报告对应本次独立修复分支，合并仍需正式审查。

## 范围与追踪

本次核验对应用户确认的数据续采、授权记录与历史恢复需求，关联 REQ-DATA-0040 / TASK-DATA-0040 / TC-DATA-0040 / AC-DATA-0040，REQ-DATA-0023 和 REQ-DATA-0082。专项测试为下列工程证据，正式需求验收仍待人工复核。没有变更数据格式、标准发布或 PIT 门禁，无正式数据库迁移。

## 集成与修复

CSV、SQLite 通过 ProviderIngestHandler 和检查点写入 Raw；TDX 本地路径通过 LocalDayUpdateHandler 和 DayStore。两条路径复用 TaskQueue 的租约及提交守卫。TDX 路径不提供通用 Provider 的页级续采能力。

- 过期的取消任务原可恢复为无法领取的 queued。事务内将其终态化，并兼容遗留 queued/paused 取消标记。有效租约保持不变。
- 延迟重试原可阻塞后续已就绪任务。领取时按到期时间过滤。
- Cloud Validation 的 SQLite 表清单未包含现有运行时表，已对齐并继续核对 DDL。
- 本地验证工具改为显式选择授权文件，限制读取长度，拒绝链接和非普通文件，并只输出相对回执路径。

## 验证

在 macOS、Python 3.11 的独立环境运行。全部测试使用合成数据，真实本地验证回执另行受限保存，不进入仓库。

- `python -m unittest discover -s backend/tests/center -p 'test*.py'`，259 项通过。
- `python scripts/financial_test_driver.py <本地输出>`，281 项通过。
- `python -m unittest discover -s backend/tests/level2 -p 'test*.py'`，12 项通过。
- `python -m pytest -q backend/tests/level2b backend/tests/test_cloud_validation_partitions.py`，31 项通过，8 条警告。
- `python -m unittest discover -s backend/tests -p 'test_cloud_validation.py'`，7 项通过。
- `npm run build --prefix apps/web -- --mode review` 通过，存在构建体积提示。
- `npm run test:import:http --prefix apps/web` 普通及本地 Worker 测试均通过，使用真实 HTTP 服务和合成数据。
- `git diff --check` 通过。队列和文件安全增量经过独立只读审查，未发现 P0/P1。

本地单文件 Raw-only 验证完成，详细回执、文件指纹和分析结果仅在本机受限目录。范围不包含全目录验收。文件结构解析不能证明金融字段语义或供应商授权。Standard Dataset 不发布，严格 PIT 保持关闭，未知字段保持 UNKNOWN。
