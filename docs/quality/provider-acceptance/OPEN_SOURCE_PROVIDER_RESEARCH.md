# 开源行情模块与自研 Provider 研究

**核查日期：2026-12-29 UTC。** 本文为公开 GitHub/PyPI 元数据、已检出源码和仓库现有运行证据的静态研究，不代表候选库运行验收。没有安装或导入候选库，没有执行候选测试，也没有在本轮对行情接口发起请求。BaoStock 仅下载 PyPI wheel 到临时目录以读取包元数据，未安装。开源许可证只适用于代码，不授予上游行情数据的访问、留存、派生或商业使用权。

## 候选清单

| 候选 | 可核查版本/代码 | 技术覆盖与适配价值 | 维护、依赖与兼容风险 | 许可证/数据权利结论 |
|---|---|---|---|---|
| AKShare (`akfamily/akshare`) | GitHub `ab8af01`; PyPI 1.21.1；MIT | A股日线包装多家上游：`stock_zh_a_hist_sina`、`stock_zh_a_hist_em`、`stock_zh_a_hist_tx`；支持日/周/月及复权参数。可研究替换/扩充某个明确上游路径，但必须在 Provider ID 和 lineage 中标明实际上游。 | Python 依赖面较大，接口更名和上游变化频繁；源码/文档提示高频抓取可能受限。不能把一个库名当成一个数据源。 | MIT 仅代码许可。项目对数据接口的研究/商业风险有提示；没有因此获得正式留存或商用权。 |
| BaoStock (`baostock`) | PyPI 0.9.4 wheel；GitHub `baostock/baostock` API 返回 404，不能据此声称有可核对的官方 GitHub 版本 | SDK 登录、日线查询、调整标记和注销生命周期；可保留为当前适配器底层，不替代 QuantStudio 自己的访问控制与质量契约。 | wheel 无 `Requires-Python`；classifier 包含 Python 3.6、3.9；本仓库 Python 3.12.14 一次真实登录以 10002007 / BROKEN_PIPE 失败。该单次结果不足以判定 Python 兼容根因。 | 包元数据标 BSD；服务数据权利/授权留存范围仍未验证。 |
| Tushare (`waditu/tushare`) | GitHub `0938569`（旧仓库源码）；PyPI 1.4.30；BSD-3-Clause | 当前 QuantStudio 已直接调用 Pro HTTP API。官方/常见 Python SDK 是另一客户端封装；两者仍访问同一个 Tushare 服务。离线可对照 token 注入、字段参数、错误处理，不应把 SDK 当独立源。 | GitHub 仓库快照明显早于当前 PyPI 包版本；不能把旧仓库静态代码当成 1.4.30 的完整实现。加 SDK 会增加依赖；没有 Token 时无法验证 Pro 权限、配额或结果。 | 包代码 BSD 不等于行情数据授权。仓库 M2.2/M24 对字段单位有不同成熟度：`vol` 标签“手”有 provider-specific 证据，但转股待确认；`amount`“千元”标签未独立确认 currency/precision，不能直接乘 1000 形成 canonical CNY。 |
| Ashare (`mpquant/Ashare`) | GitHub `7ef1ce0`; 未声明可识别代码许可证 | 单文件/轻量 Python；包含腾讯与新浪历史日线路径，能作为接口调用方式的阅读参考。腾讯路径与新浪/东方财富发布方不同，理论上是候选独立 lineage。 | 未见明确测试套件、超时/稳健分页契约；请求异常有宽泛 fallback；代码不显式携带复权与 lineage 元信息，需重写边界层。不是可直接替换的生产 Adapter。 | 无明确代码许可证，不能直接 vendoring/复制。数据接口权利未验证。 |
| OpenStockData (`Litton-Lei/OpenStockData`) | GitHub `3cef232`; LICENSE 为 Apache-2.0，GitHub license API 曾返回 NOASSERTION；项目包版本 0.1.0 的 PyPI 查询未找到 | Python HTTP 包装，覆盖多种公开站点；有显式 opt-in 的 live endpoint 测试定义，静态源码可供接口结构参考。当前 Eastmoney 代码重点为证券信息/资金流，核查到的源码没有替代 QuantStudio 日线 `push2his.../kline/get` 的路径。 | Alpha 阶段、依赖 requests/pandas/lxml；端点覆盖随版本变化。Live 测试未执行。 | Apache-2.0 代码许可不覆盖来源数据。不能据此宣称能修复 Eastmoney 503。 |
| efinance (`Micro-sheep/efinance`) | GitHub `c8fd370`; MIT；PyPI 0.5.9 | 包含 Eastmoney 日线 K 线调用，代码 URL 与 QuantStudio 现有 Eastmoney endpoint 相同：`push2his.eastmoney.com/api/qt/stock/kline/get`。可比较参数与解析实现。 | 代码可见单请求 `verify=False`，另有默认重试/线程化多证券路径；对本项目的 503 受限场景不应继承重试或 TLS 放宽。新增依赖多，需审阅其副作用。 | MIT 仅代码许可。接口同源，换包装不形成独立证据，也不构成访问受限时的规避方案。 |
| easyquotation (`shidenggui/easyquotation`) | GitHub `7778c1b`; 当前 LICENSE 文件 MIT；PyPI 0.7.7 元数据显示 BSD，存在许可证元数据不一致 | 主要是 Sina 实时快照报价，非适合当前日线历史主任务的完整替代。 | 历史日线能力不匹配；requests 等依赖。仓库和发行包许可证标注差异，集成前须核实具体发行版本。 | 代码许可证不一致需法务/维护者核验；同为 Sina 时不独立于 AKShare-Sina。 |
| mootdx (`jyApiZx/mootdx`) | GitHub `020a813`; MIT；PyPI 0.11.7 | TDX 本地文件读取、socket 客户端、K 线及其他扩展混合；可以研究历史文件读取和协议封装。 | 依赖较多，兼容声明与当前 Python 版本应实际 CI 验证；混合本地文件与网络服务，必须拆清权限/数据 lineage。不是 `.day` 解析器的无风险替换。 | MIT 代码许可不等于 TDX/行情授权；网络端点的服务条款/访问权仍未核实。 |
| pytdx (`rainx/pytdx`) | GitHub `14b1ad3`，仓库分支已归档；PyPI 1.72 | 旧版 TDX socket 协议客户端，历史 K 线能力。 | 项目明确归档/不维护，协议老旧；不能假设其可连接当前环境或服务。 | README 有个人学习、不可商用提示；不建议新集成。 |
| a-share-tdxdata (`ShanNing-YU/a-share-tdxdata`) | GitHub `d032195`; v0.2.15 (2026-12-04); MIT | 新的 Python TDX 网络协议实现，声称支持日/分钟历史 K 线和复权。可作为研究对象，不等价于本地 `.day` 文件源。 | README 自述新协议逆向、远端 TCP 7709、多 IP 池与并发/限频注意事项；实测、维护承诺和 Python 3.12 环境适配均未在本轮验证。多 IP 池不得用于规避限流。 | README 提醒研究用途并保留市场数据权利；没有获得正式接口使用或留存授权。 |

## 对照结论

1. **Eastmoney 503**：AKShare 的 Eastmoney 历史函数与 efinance 源码均走同一类 `push2his.../kline/get` 上游。换库并不能绕过或解释一次 503；不建议切换身份、代理或继承重试。OpenStockData 检出源码也没有相同日线 K 线路径。
2. **AKShare 不等于 Sina**：AKShare 有 Sina、Tencent、Eastmoney 等不同函数。当前 QuantStudio AKShare adapter 使用 `stock_zh_a_hist_sina`，所以与直接 Sina 同源；若以后考虑 AKShare Tencent 函数，应登记为新的明确 Provider/上游，不可把包装层名字当独立性证据。
3. **TDX 不做无证据替换**：mootdx/pytdx/tdxdata 属网络或混合方案；QuantStudio `.day` 文件解析属于本地研究源。协议、授权、字段单位和真实样本都未证明，保持独立决策轨道。
4. **测试证据**：候选仓库是否含测试只说明有测试代码；本轮没有运行候选 tests 或 live tests。QuantStudio 既有 Mock/CI 证据见 [`PROVIDER_NEXT_PHASE_REPORT.md`](PROVIDER_NEXT_PHASE_REPORT.md) 和 [`PUBLIC_CONNECTIVITY_20261229.md`](PUBLIC_CONNECTIVITY_20261229.md)。

## 可追溯的公开来源

- [AKShare](https://github.com/akfamily/akshare), [Ashare](https://github.com/mpquant/Ashare), [OpenStockData](https://github.com/Litton-Lei/OpenStockData), [efinance](https://github.com/Micro-sheep/efinance), [easyquotation](https://github.com/shidenggui/easyquotation)
- [Tushare Python SDK](https://github.com/waditu/tushare), [BaoStock PyPI](https://pypi.org/project/baostock/), [mootdx](https://github.com/mootdx/mootdx), [pytdx](https://github.com/rainx/pytdx), [a-share-tdxdata](https://github.com/ShanNing-YU/a-share-tdxdata)
- 仓库中针对单位/授权的来源证据：[`A_SHARE_DAILY_FIELD_DICTIONARY.md`](../../architecture/data-sources/M2.2/A_SHARE_DAILY_FIELD_DICTIONARY.md)、[`SOURCE_AND_AUTHORIZATION_RESEARCH.md`](../../architecture/data-sources/M2.2/SOURCE_AND_AUTHORIZATION_RESEARCH.md)、[`M24.md`](../../research/m24/M24.md)。

## 2026-12-31 源码/接口文档复核增补

本次只读取公开 GitHub 源码/文档，没有安装或运行候选库、调用行情端点或记录行情响应。

- AKShare reviewed commit `ed6760b452e983f331167291379233f3954a6714` 的股票行情文档明确列出 `stock_zh_a_hist_em`（Eastmoney：量手、额元）、`stock_zh_a_hist_sina`（Sina：量股、额元）和 `stock_zh_a_hist_tx`（Tencent：量股、额元）。接口文档还写了 raw/qfq/hfq 参数；这些是 AKShare 返回接口契约证据，并不替代 QS 对依赖版本的绑定或上游数据授权。
- 同一 AKShare snapshot 的 source registry 把 Eastmoney、Sina、Tencent 列为不同来源函数。该声明支持建立不同 upstream 候选键，但不能证明实际数据独立性、稳定性或可存储权利。
- efinance `c8fd370a3109b2d14a121e3a32a86e9c8354b01b` 的股票 history getter 请求与 QS 相同的 Eastmoney `push2his.../kline/get`；该处使用 `verify=False`。它没有提供另一上游，也未证明能修复 QS 记录的一次 503。
- AKShare 当前 dependency constraint 仍为开放版本下限；QS 不以此最新文档自动改写 native-unit contract。更具体的字段状态、版本绑定缺口和公开链接见 [`PROVIDER_FIELD_SPECIFICATION.md`](PROVIDER_FIELD_SPECIFICATION.md)。
