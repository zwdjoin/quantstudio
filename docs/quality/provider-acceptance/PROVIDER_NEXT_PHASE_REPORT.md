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
- [Provider 字段规格矩阵](PROVIDER_FIELD_SPECIFICATION.md)
- [Provider 技术选型评分卡](PROVIDER_TECHNICAL_SCORECARD.md)
- [Provider 迁移计划](PROVIDER_MIGRATION_PLAN.md)
- [混合数据集成架构建议](HYBRID_DATA_INTEGRATION_ARCHITECTURE.md)
- [BaoStock 诊断](BAOSTOCK_DIAGNOSTIC.md)
- [东方财富诊断](EASTMONEY_DIAGNOSTIC.md)
- [来源血缘和单位映射](PROVIDER_LINEAGE_MATRIX.md)
- [多源数据质量初报](MULTI_PROVIDER_DATA_QUALITY.md)

测试、提交与 GitHub Actions 结论应以实际执行记录为准；本表未声明正式 Provider 验收通过。

## 阶段 2：规格矩阵与实现选型（2026-12-31）

本轮按字段分别记录原生单位证据、转换证据、QuantStudio 是否生成 Canonical 值、以及是否允许比较。公开 SDK 文档只能证明对应 wrapper/版本声明，不能自动证明当前 QuantStudio runtime 或正式授权。AKShare-Sina 与 Sina 被归为同一上游；Eastmoney 及调用同一 K 线端点族的 efinance 也不能重复计为独立来源。当前已验证独立上游数量为 0。

| Provider / candidate | 阶段 2 技术决策 | 当前规格/数据状态 | 本轮实际请求 |
|---|---|---|---|
| Tushare | 保留自研 HTTP；SDK 作离线对照 | `vol`/`amount` 原生标签有证据，Canonical 转换未验证；无本轮行情样本 | 未请求；无凭据 |
| AKShare | 保留为可选包装器；Sina 接口绑定 Sina lineage | 公开文档有接口单位说明，但 runtime 版本未绑定；Canonical 未生成 | 未请求 |
| BaoStock | 保留现有 SDK 适配器 | amount/volume 单位和 macOS 兼容性未验证 | 未请求；不重试 |
| 新浪财经 | 保留自研 HTTP 基准适配器 | 上轮有限请求有样本；量额规格未完整证明 | 未请求 |
| 东方财富 | 暂缓替换；保留自研并做离线契约测试 | 上轮一次 503；无真实数据样本 | 未请求 |
| 雪球 | 暂缓 | 无凭据，字段单位/复权/来源独立性未验证 | 未请求 |
| 腾讯（候选接口） | 新增接口候选，先做离线 spike | AKShare 文档声称 volume 股、amount 元；QuantStudio 未接入或采样 | 未请求 |
| 本地 TDX | 保留本地 TDX 主数据策略；解析器只输出受证据约束候选 | 二进制布局和单位假设未获真实本地样本差分验证 | 未访问用户本地文件 |

比较器现在要求同证券、同交易日、同复权口径；字段单位不一致或未知时跳过相应指标，复权口径不一致时整行不比较，并保留跳过原因。它不自动调价、纠正异常或改写来源差异。

### 阶段 2 验证记录

- Provider 离线测试：`env PYTHONPATH=backend/src /tmp/quantstudio-provider-dev-venv/bin/python -m pytest -q backend/tests/center/test_provider_quality.py backend/tests/center/test_multi_source_providers.py backend/tests/center/test_public_provider_offline_auth.py backend/tests/center/test_provider_public_probe.py`，42 passed。
- Market Regression：`env TMPDIR=/dev/shm PYTHONPATH=backend/tests/market:backend/tests/center:backend/src /tmp/quantstudio-provider-dev-venv/bin/python -m pytest backend/tests/market backend/tests/research/test_research_api.py -q`，49 passed；152 条 FastAPI lifecycle deprecation warnings。
- `git diff --check`：通过（提交前复核）。
- 本轮没有进行新的网络行情调用，没有 TDX 用户文件，因此 SDK 与候选 parser 的真实数据覆盖/独立性仍未验证。
- 本轮提交：`9170e56a148b76f618b4042567c1cfae1d2e6e95`；GitHub Actions PR Run [597](https://github.com/zwdjoin/quantstudio/actions/runs/52989537845) 6 个 job 全部 success，覆盖 backend/financial/data regression、UI smoke/E2E、Web HTTP/build、Web contracts/browser、desktop build/launch、synthetic data checks。PR #129 仍打开，未合并。
