# M2.4.6 研发记录

- 从已核实 main 建立独立功能分支，保留其他工作树的 UI 修改。
- 复用 M2.4.2 Provider 管理、M2.4.3 任务队列及 M2.4.5 比较和证据系统。
- 增加远程日线适配、私有分页捕获、恢复、调度和证据约束比较任务。仅新增捕获工作区数据库及队列中的可选调度表，既有 Raw 无迁移。回退代码时保留私有捕获和审计数据。
- 关联 REQ-DATA-0001、REQ-DATA-0004、REQ-QUALITY-0002 至 0005，以及对应 TASK、TC、AC 的接入和质量子范围。完整需求仍需独立验收。
- 测试使用隔离合成响应。真实参考数据获取和独立性验证仍缺授权及证据。

## 验证结果

- 后端 `python -m pytest -q backend/tests --disable-warnings` 734 项及 71 项子测试通过。
- `python scripts/financial_test_driver.py <private-report>` 396 项通过。
- Level 2 `python -m unittest discover -s backend/tests/level2 -p 'test*.py'` 12 项通过。
- Level 2B `python -m pytest -q backend/tests/level2b backend/tests/test_cloud_validation_partitions.py` 31 项通过。
- Web 构建通过，存在既有打包体积提示。
- Web 的 research:http、experimental:http、import:http 浏览器回归通过。测试使用隔离合成数据。

## PR 检查修复

首次 PR CI 的既有 Worker 命令测试出现任务仍在重试的失败。本地未复现。检查发现子进程结果与退出检测间存在竞态，已在退出前补读结果，并增加确定性回归测试。原始 CI 未提供足够信息确认该竞态就是唯一原因，需以重新运行的 CI 为准。
