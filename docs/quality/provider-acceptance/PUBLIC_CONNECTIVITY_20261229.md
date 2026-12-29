# QuantStudio 六源公开接口有限连通性报告

- 执行时间：2026-12-29 01:56–01:57 UTC
- 分支：`feature/multi-provider-adapters`
- 覆盖：AKShare、BaoStock、新浪、东方财富公开接口；Tushare Pro 与雪球只做离线、无凭据拒绝测试
- 结论性质：技术连通性与初步数据质量记录；**不代表许可、持久化、商业使用或正式 Provider 验收**
- 授权状态：未更改 `verified`、`license_id`、`raw_retention_allowed` 或运行时授权配置
- 原始数据处置：响应未写入磁盘；行情行只在探测进程内使用，报告只含计数、范围和聚合差异
- 执行方式：公开客户端直连探测；没有修改或绕过项目受信任 Provider Catalog 的授权门禁，所以此结果不等于生产 Adapter 已获准或已启用

## 请求记录

单次请求间隔至少 7 秒；没有重试。AKShare 和新浪两个标的均有结果。某源首个请求失败后，停止该源后续标的请求。

| 来源 | 标的 | UTC 开始时间 | 结果 | 返回/处理情况 |
|---|---|---:|---|---|
| AKShare | 600000.SH | 01:56:38 | 调用成功；SDK 未暴露 HTTP 状态 | 16 行返回，最近 10 行参与质量检查 |
| AKShare | 000001.SZ | 01:56:45 | 调用成功；SDK 未暴露 HTTP 状态 | 16 行返回，最近 10 行参与质量检查 |
| BaoStock | 600000.SH | 01:56:52 | SDK 登录失败 | SDK 输出连接失败及 `Broken pipe`；没有查询第二标的 |
| 新浪财经 | 600000.SH | 01:56:59 | HTTP 200 | 10 行 |
| 新浪财经 | 000001.SZ | 01:57:06 | HTTP 200 | 10 行 |
| 东方财富 | 600000.SH | 01:57:13 | HTTP 503 | 停止该源；没有查询第二标的 |
| Tushare Pro | — | — | 未联网 | 本地授权/凭据门禁拒绝；凭据别名缺失 |
| 雪球 | — | — | 未联网 | 本地授权/凭据门禁拒绝；凭据别名缺失 |

未收到 HTTP 403 或 429。BaoStock 与东方财富均在首个失败点停止。AKShare 返回的“16 行”是 SDK DataFrame 行数，不是 HTTP 状态码；探测仅取最近 10 行计算质量结果。

## 数据范围和字段映射

请求窗口为 2026-12-05 至 2026-12-29；用于质量计算的最近 10 行日期跨度为 2026-12-15 至 2026-12-28。

| 来源 | 标的映射 | OHLC/日期 | 成交量 | 成交额 | 复权请求口径 |
|---|---|---|---|---|---|
| AKShare | `sh600000`、`sz000001` | `date/open/high/low/close` | `volume`；适配器映射为 shares | `amount`；API 字段，币种/单位按当前适配器映射为 CNY | `adjust=''`，不复权 |
| BaoStock | `sh.600000`、`sz.000001` | `date/open/high/low/close` | `volume`；适配器映射为 shares | `amount`；适配器映射为 CNY，但外部单位证据仍待确认 | `adjustflag=3`，不复权；本次登录失败，未取到数据 |
| 新浪财经 | `sh600000`、`sz000001` | `day/open/high/low/close` | `volume`，按 shares 处理 | 此接口未返回成交额 | 日线接口原始口径，无复权参数 |
| 东方财富 | `1.600000`、`0.000001` | K 线逗号字段：日期、开高低收 | `fqt=0` 响应量字段按手映射 | 响应额字段按 CNY 映射 | `fqt=0`，不复权；本次 HTTP 503，字段未实测 |

AKShare/Sina、Eastmoney 的单位映射来自 Adapter 请求及转换逻辑；实际单位是否符合供应商当前接口定义仍需独立规格证据。BaoStock 的单位不因代码映射而获得供应商证据。

## 初步质量结果

| 来源 | 标的 | 检查行数 | 重复日期 | OHLC 不合理行 | 成交量齐全 | 成交额齐全 |
|---|---|---:|---:|---:|---:|---:|
| AKShare | 600000.SH | 10 | 0 | 0 | 10 | 10 |
| AKShare | 000001.SZ | 10 | 0 | 0 | 10 | 10 |
| 新浪财经 | 600000.SH | 10 | 0 | 0 | 10 | 0（接口不含额） |
| 新浪财经 | 000001.SZ | 10 | 0 | 0 | 10 | 0（接口不含额） |

AKShare 与新浪在两个标的上均有 10 个共同日期；最大收盘价相对差异为 `0.0000%`，成交量相对差异为 `0.0000%`。成交额不可比较，因为新浪端点未提供。没有验证交易日历完整性，故日期“连续/完整”不能据此判定；这里只确认返回日期可解析、无重复且两端共同日期数为 10。

BaoStock 与东方财富没有可用行情样本，数据质量不适用。没有保存行情行或原始响应。

## 上游依赖

- **AKShare 与新浪不是独立来源。** 分支中的 `AKShareDailyProvider` 调用 `stock_zh_a_hist_sina`，并标记 `upstream_source="sina"`、`source_independence="NOT_INDEPENDENT_AKSHARE_WRAPPER"`。本轮两边零差异符合这一映射，不应当作两个独立数据源交叉佐证。
- BaoStock 与东方财富未取得数据，不能据本轮认定其与其它来源的实际数据上游独立。服务名称不同本身不是独立性证据。

## Tushare 与雪球离线/无凭据测试

新增的离线测试确认：Tushare token 与雪球 cookie 凭据别名状态为 MISSING，且未验证授权使 Provider `check()` 立即抛出 `PROVIDER_BLOCKED_NO_AUTHORIZATION`；注入的 transport 未被调用。授权对象字段保持未验证/未授权留存状态。此结果不是两个服务端点的连通性结果。

## 自动化验证

命令：

```text
/tmp/quantstudio-market-venv/bin/python -m py_compile scripts/probe_public_market_providers.py backend/tests/center/test_public_provider_offline_auth.py
/tmp/quantstudio-market-venv/bin/python -m unittest backend.tests.center.test_public_provider_offline_auth backend.tests.center.test_multi_source_providers backend.tests.center.test_provider_credentials_config
/tmp/quantstudio-market-venv/bin/python scripts/probe_public_market_providers.py
```

结果：编译通过；17 项测试通过；探测脚本不传 `--run-public-probes` 时确认默认不联网。带 `--run-public-probes` 的公开请求结果见本报告。脚本最多发起 8 个行情查询，要求显式 opt-in，限速且不保存响应。

## 限制与正式使用边界

本次只证明 AKShare/Sina 公开路径可返回这两个标的的近期日线；不证明数据许可、持久化/派生权限、商业使用权限、服务长期稳定性或全部数据质量。BaoStock 匿名 SDK 登录失败、东方财富 HTTP 503，均为本轮技术失败，不推断长期不可用。Tushare 与雪球因无凭据/无验证授权未联网。当前样例授权仍为未验证，不得据此启用正式采集、持久化或展示。

自动化测试已在本地通过。探测脚本、自动化测试和本报告将随 Git 提交记录；GitHub Actions 结果以提交后的实际工作流查询为准。此文件本身不宣布正式 Provider 验收通过。
