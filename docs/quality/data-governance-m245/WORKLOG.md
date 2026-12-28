# M2.4.5 工作记录

- 基线 main e47bc788918b85e6edc0c7de87ae910a7a52e264，核实 main CI 成功。
- 复用质量报告、分区校验、现有任务队列、Provider 访问控制和签署证据注册表。
- 新增本地调查、只追加事件、独立来源及版本比较、差异化阈值研究和发布资格复评。
- 新增独立治理 SQLite 表及只追加触发器。运营配置的 governance_store 为可选项，无需迁移 Raw。回退代码时保留治理证据。
- 实际验收见 [ACCEPTANCE.md](ACCEPTANCE.md)。详细记录仅存本地。
- 相关追踪为 REQ-QUALITY-0002、0003、0004、0005、0009 及对应 TASK、TC、AC 的数据质量子范围。完整需求验收仍待复核。

## 本地验证

- `PYTHONPATH=backend/src:backend/tests/center:backend/tests/market .venv311/bin/python -m pytest -q backend/tests --disable-warnings` 通过，720 项测试及 71 项子测试。
- `python scripts/financial_test_driver.py <private-report>` 通过，396 项测试。报告仍不允许对外发布。
- `python -m unittest discover -s backend/tests/level2 -p 'test*.py'` 通过，12 项测试。
- `PYTHONPATH=backend/src python -m pytest -q backend/tests/level2b backend/tests/test_cloud_validation_partitions.py` 通过，31 项测试。
- `npm run build --prefix apps/web -- --mode review` 通过，存在既有打包体积提示。
- 真实调查使用已有质量证据及只读 Raw，复跑复用检查点。详细数据仅保存在本地。
