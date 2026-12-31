# 六源真实行情验收预检记录（阻塞，非验收报告）

- 检查时间：2026-12-29 UTC
- 分支：`feature/multi-provider-adapters`
- 检查提交：`778ea84a00328c0bf829e4448dcb58683dc79719`
- 结论：**六个 Provider 均未进行真实接口请求，均不得标记验收通过。**

## 阻塞依据

仓库当前研发指令 `docs/quality/QUANTSTUDIO-NEXT-PHASE-DIRECTIVE.md` 要求不得访问未授权供应商 API；真实数据验收/迁移若需授权，先提交用户决策。项目内授权研究也没有证明所需的个人/供应商许可、数据留存和派生权限。

本分支示例配置 `config/providers.example.json` 中六个 Provider 都设置为 `authorization.verified=false`、`license_id=UNVERIFIED`、`raw_retention_allowed=false`。本机没有已配置的 Tushare/Xueqiu 凭据别名；服务启动所需的本机运行会话环境变量也不满足要求。为遵守授权和凭据安全约束，本轮没有调用 Provider `check()`/`fetch_page()`、SDK 登录或任何行情接口，没有收集行情样本。

继续真实验收前需由用户提供/确认：每个源及日线数据集的有效访问/使用授权证据，以及允许本轮临时读取、质量检查和报告必要样本的范围；通过项目既有私有配置和凭据引用机制，在授权的本机环境配置凭据（不得发到聊天或 Git）。如果授权不包含保留/导出，报告只记录脱敏聚合质量结果，不保存原始样本。接收授权后仍需按 Provider 确认接口条款与访问边界。

## 阶段一预检结果

| 检查项 | 结果 | 证据/说明 |
|---|---|---|
| Python | 通过 | Python 3.12.14 |
| `market-providers` 依赖 | 通过 | 在 `/tmp/quantstudio-market-venv` 安装成功；AKShare 1.20.98、BaoStock 0.9.4；Tushare/Sina/东方财富/雪球 Adapter 使用项目代码与标准库，不代表接口可用 |
| 六个 Provider 配置加载 | 通过（仅结构） | 示例配置加载 6/6；配置授权均未验证，六个 `read_ready=false` |
| Token/Cookie | 阻塞 | Tushare 与 Xueqiu 凭据引用状态均为 MISSING；未读取或打印任何秘密值 |
| 其它 Provider 凭据 | 不要求凭据引用 | AKShare、BaoStock、Sina、东方财富适配器配置无需 Token/Cookie；授权仍未验证 |
| 服务启动条件 | 阻塞 | `PFRT_NATIVE_TOKEN` 与 `PFRT_WEB_ENROLLMENT` 未达到启动要求；未启动服务 |
| 凭据文件权限 | 未配置 | 未提供本轮私有凭据目录；没有检查或读取其它目录中的秘密文件，也没有更改凭据或授权状态 |

示例配置文件权限为 `0600`，但这是结构样例，不是授权通过的受信任生产配置，不能用于真实请求。

## 自动化检查

命令：

```text
/tmp/quantstudio-market-venv/bin/python -m unittest backend.tests.center.test_multi_source_providers backend.tests.center.test_provider_credentials_config
```

结果：15 项通过。测试覆盖 Adapter 解析/凭据保护等自动化用例；均不是 Provider 真实接口请求，也不构成真实数据验收。未发现足以支持本轮代码修复的失败，因此本记录未修改 Adapter 行为或数据契约。

## 六源请求状态与数据质量

| Provider | 配置结构 | 真实连接/登录 | 浦发银行、平安银行日线 | OHLC/日期/量额/复权/分页/重复检查 |
|---|---|---|---|---|
| Tushare Pro | 已加载；未授权 | 未执行 | 未获取 | 未执行 |
| AKShare | 已加载；未授权 | 未执行 | 未获取 | 未执行 |
| BaoStock | 已加载；未授权 | 未执行 | 未获取 | 未执行 |
| 新浪财经 | 已加载；未授权 | 未执行 | 未获取 | 未执行 |
| 东方财富 | 已加载；未授权 | 未执行 | 未获取 | 未执行 |
| 雪球 | 已加载；未授权 | 未执行 | 未获取 | 未执行 |

本轮真实样本数为 0，因此没有价格、成交量、成交额差异可报告。按验收约束，不将此状态标成成功或失败接口结果。

## 交叉验证与后续验收要求

- 按用户要求，后续比较必须将 AKShare 与新浪财经视为非独立源，不把二者当作独立上游投票。
- 其它 Provider 的上游独立性当前未由真实请求或可审计证据确认；名称不同不代表上游独立。
- 授权具备后，应在临时内存处理中取最近 5–10 个有效交易日，分别覆盖 `XSHG:600000`（浦发银行）和 `XSHE:000001`（平安银行），记录请求范围、返回行数、字段单位、复权标识与脱敏错误类别；不持久化原始响应。
- 对齐交集交易日后检查 OHLC、日期缺口、重复、单位和复权状态，再报告各源价格/成交量/成交额差异及独立性证据。Sina 当前适配器不提供成交额，相关差异须记为不可比较。

## 提交与 CI

本文件仅记录阻塞预检。没有代码修复、没有新增自动化测试；当前提交 SHA 对应检查基线。尚未执行 GitHub CI，也没有形成真实接口验收提交。拿到有效授权后需继续真实连接与质量验证，再针对实际发现修复并补测试、提交新证据及检查 CI。
