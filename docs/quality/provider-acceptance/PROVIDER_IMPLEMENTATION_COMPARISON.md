# Provider 实现对照

本轮为源码与既有证据对照，不新增联网请求、不运行候选库、不改生产适配器。状态严格区分真实观察、Mock 覆盖和静态推断。候选列表/版本/风险详见 [`OPEN_SOURCE_PROVIDER_RESEARCH.md`](OPEN_SOURCE_PROVIDER_RESEARCH.md)。

| Provider | QuantStudio 当前实现 | 公开候选/可替换部分 | 证据及差距 | 选型判断 |
|---|---|---|---|---|
| Tushare Pro | `TushareDailyProvider` 直接请求 Pro HTTP API，Token 从安全引用解析，受限频/时间窗分页/脱敏错误处理；native unit hint 为 hands/thousand_yuan，未宣称两者均可无条件转 canonical。 | Tushare Python SDK，访问同一 Pro 服务。 | 无 Token，本轮无 live 样本。离线逻辑/上一轮既有测试通过。GitHub checkout 是旧代码状态，不能代表 PyPI 1.4.30。M24 指出 `vol` 手、`amount` 千元，但 M2.2 对 lot-to-share 与金额 currency/precision 仍要求保守。 | 保留自研 HTTP Adapter；不因 SDK 存在而迁移。等授权与凭据证据后再比较同一请求的结果。 |
| AKShare | `AKShareDailyProvider` 使用 `stock_zh_a_hist_sina`，设置 `upstream_source=sina`。 | AKShare 自身还提供 `stock_zh_a_hist_tx`、`stock_zh_a_hist_em`。Ashare 也展示腾讯/新浪调用方式。 | 上一轮 AKShare-Sina 真实读取两个标的各 10 行；与 Sina 的历史 close 完全一致是同源表现，不是独立交叉验证。数量单位仍 UNKNOWN。未测试 AKShare 的腾讯/Eastmoney 函数。 | 保留现有包装路径并清晰标注 Sina 血缘。是否新增 Tencent connector 需另行授权/契约决策。 |
| BaoStock | 使用公开 SDK login/query/logout；隔离 SDK 全局 socket 状态、有限超时、序列化 session；错误码保留。 | 上游 SDK 仍是当前合理底层；找不到可核验的官方 GitHub 源码仓库替代实现。 | 2026-12-29 一次受控登录失败，10002007 / BROKEN_PIPE；无行情样本。登录/失败注销/查询异常等离线 Mock 覆盖通过；不能由此断言 Python 3.12 为根因。 | 保留自研生命周期适配器和 BaoStock SDK；继续不重试、不改私有协议。 |
| 新浪 | 直接访问 `quotes.sina.cn/.../CN_MarketData.getKLineData`，有限历史窗口、无成交额字段、来源标为 Sina。 | AKShare Sina 历史封装、Ashare 新浪历史接口；easyquotation 重点是实时快照，不匹配日线任务。 | 上一轮 direct Sina 真实请求成功；初步 OHLC/日期检查通过，volume 单位未验证，amount 不可用。AKShare-Sina 与其出版者同源，且 URL 路由虽不同仍不是独立源。 | 保留轻量直接适配器作基准路径；包装库不带来独立上游。 |
| 东方财富 | 直接访问 `push2his.eastmoney.com/api/qt/stock/kline/get`，日线 `klt=101`、不复权 `fqt=0`、有限请求并保留状态码。 | AKShare Eastmoney、efinance 历史 K 线也调用同一类 K 线接口。 | 一次真实请求 HTTP 503，停止；没有真实响应字段样本。HTTP 200/503/异常结构已有离线 Mock。第三方包装源码没有证据表明能修复同一上游 503；部分库存在 verify=False/重试，不能直接继承。 | 保留自研请求边界与 fail-closed 处理；不换包装、不规避限流。 |
| 雪球 | Cookie 由安全凭据引用提供；未解析凭据时拒绝；适配器不把 Cookie 打入诊断日志。 | 未发现本轮证据足以替换其接口的合适开源模块。easyquotation 是新浪实时快照，不是雪球历史日线的等价实现。 | 无 Cookie、无 live 调用；只做离线/无凭据拒绝。接口授权、字段单位和上游独立性均未验证。 | 暂缓任何数据连接；无授权前不迁移或打开。 |
| TDX 本地研究源 | `.day` 文件 parser 与研究桥接层；不等同于六个联网 Provider；真实文件布局/单位仍有 M2.3 未验证项。 | mootdx（本地及网络混合）、pytdx（归档网络协议）、a-share-tdxdata（新网络协议）。 | 本地合成 fixture 测试只能验证 parser 代码路径，不能证明真实 `.day` 字段规范或 TDX 网络可用性。新网络协议声称不等于正式授权。 | 保留本地研究路线，不在本次六源 Adapter 工作中替换。 |

## 当前质量契约边界

- 现有 `provider_quality` 将 provider id 和 upstream id 分开；独立源计数只接受 `VERIFIED_INDEPENDENT`，同 upstream 包装层不可多票。
- 日期、复权、币种和 native/canonical units 是比较前置条件。任一端单位或 adjustment 未确认时，报告差异为“不比较/不适用”，不能把相同数值误读成规格一致。
- 真实数据样本、离线 Mock 结果及静态源码推断在报告中分开；不把 Mock 的 200 响应写作真实 Eastmoney 成功。
- 没有新增真实样本，因此本轮没有新的跨源价格/成交量/成交额差异统计，也没有扩大正式验收通过的 Provider 数量。
