# QuantStudio Provider 下一阶段交付报告

## 状态总览

| Provider | 配置 | 连接 | 行情读取 | 数据质量 | 独立性 | 授权 |
|---|---|---|---|---|---|---|
| Tushare Pro | 已注册 | 未测试（无凭据） | 未读取 | 无样本；仅原生单位标签有仓库证据，canonical 换算未验证 | UNVERIFIED | 未验证，不启用 |
| AKShare | 已注册 | 上轮公开调用成功 | 上轮 2 标的各 10 行 | OHLC/日期初检通过；数量单位 UNKNOWN | 与 Sina 同源，不独立 | 未验证，不启用正式采集 |
| BaoStock | 已注册 | 本轮登录失败，10002007 / BROKEN_PIPE | 未读取 | 无样本 | UNVERIFIED | 未验证，不启用 |
| 新浪财经 | 已注册 | 上轮公开 HTTP 200 | 上轮 2 标的各 10 行 | OHLC/日期初检通过；量单位 UNKNOWN；额不可用 | 基准 Sina，上游与 AKShare 相同 | 未验证，不启用正式采集 |
| 东方财富 | 已注册 | 本轮一次 HTTP 503 | 未读取 | 无样本；单位 UNKNOWN | UNVERIFIED | 未验证，不启用 |
| 雪球 | 已注册 | 未连接（无凭据） | 未读取 | 无样本 | UNVERIFIED | 未验证，不启用 |

“已注册”仅指本地适配器配置/实现存在，不表示连接、授权或正式采集通过。历史真实样本、失败请求和离线行为分开记录；未发生的成功没有被模拟或补写。

## 修复与测试

- BaoStock 增加 SDK 登录/查询/迭代错误码保留、公共注销尝试、进程隔离和有限超时，减少 SDK 全局 socket 残留影响。
- 东方财富保留 HTTP 状态码；503 不重试；解析结构错误单独拒绝。
- 新增统一 QA 记录、单位证据表、AKShare/Sina lineage 和 fail-closed 交叉比较；单位未知时不转换、不比较。
- 新增离线 Mock：BaoStock 登录成功/失败、查询和迭代失败注销、东方财富 200/503/异常结构，以及模型单位/血缘/复权/缺失/异常/重复检查。

## 阶段 1 增量：单位契约修正

将 native unit evidence 与 canonical conversion evidence 分开建模。Tushare `vol`/`amount` 只保留文档支持的原生标签，不再据此乘 100 或 1000；canonical 字段保持为空，交叉比较跳过量额。新增离线回归测试覆盖该 fail-closed 行为。此修正没有进行真实请求，也未修改授权状态。

### 验证记录

- 实现提交：`49632beac1bd78c2fea8e743526c492f11903575`。
- Provider 定向离线测试：`env PYTHONPATH=backend/src /tmp/quantstudio-provider-dev-venv/bin/python -m pytest -q backend/tests/center/test_provider_quality.py backend/tests/center/test_multi_source_providers.py backend/tests/center/test_public_provider_offline_auth.py backend/tests/center/test_provider_public_probe.py`，39 passed。
- Market Regression：`env TMPDIR=/dev/shm PYTHONPATH=backend/tests/market:backend/tests/center:backend/src /tmp/quantstudio-provider-dev-venv/bin/python -m pytest backend/tests/market backend/tests/research/test_research_api.py -q`，49 passed；152 条既有 FastAPI lifecycle deprecation warnings。
- `git diff --check`：通过。
- GitHub Actions PR Run [425](https://github.com/zwdjoin/quantstudio/actions/runs/52479587333)：实现提交对应的全工作流成功，包含 M1.2 market、financial/data、Level 2/2B、独立验收、Web/Tauri 与 HTTP 检查。PR #129 保持打开，未合并。

## 授权及数据处置

所有 Provider 的授权状态未改；未写入 Token/Cookie；没有启用正式采集、未授权持久化或保存本轮原始响应。公开连通性不等于数据留存、派生或商业使用许可。Tushare 和雪球本轮仅离线/无凭据门禁测试。

## 文档索引

- [开源行情模块与自研 Provider 研究](OPEN_SOURCE_PROVIDER_RESEARCH.md)
- [Provider 实现对照](PROVIDER_IMPLEMENTATION_COMPARISON.md)
- [Provider 技术选型评分卡](PROVIDER_TECHNICAL_SCORECARD.md)
- [Provider 迁移计划](PROVIDER_MIGRATION_PLAN.md)
- [混合数据集成架构建议](HYBRID_DATA_INTEGRATION_ARCHITECTURE.md)
- [BaoStock 诊断](BAOSTOCK_DIAGNOSTIC.md)
- [东方财富诊断](EASTMONEY_DIAGNOSTIC.md)
- [来源血缘和单位映射](PROVIDER_LINEAGE_MATRIX.md)
- [多源数据质量初报](MULTI_PROVIDER_DATA_QUALITY.md)

测试、提交与 GitHub Actions 结论应以实际执行记录为准；本表未声明正式 Provider 验收通过。
