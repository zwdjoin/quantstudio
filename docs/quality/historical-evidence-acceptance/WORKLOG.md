# 真实历史数据证据接入与独立验收

## 基线与范围

基线为 main 36360a9c6fb29c930ebd004fe9142e6ea9341e3b，PR #93 已合并。沿用 Raw、实验数据存储、Evidence Registry、Source Registry、研究目录、PIT 重放和既有回测指标内核。严格 PIT、正式 Standard 发布和实盘继续关闭。

已有实验导入支持增量版本、任务重试、原始分区指纹校验和只读查询。原有回测入口仅接受合成版本。新增受证据约束的 TDX Raw 候选转换和历史研究回测入口。候选需要独立签名后才能用于重放，转换不会修改 Raw 或发布 Standard。

## 来源调查

- [通达信个人数据服务](https://www.tdx.com.cn/article/vipdata.html)提供行情服务介绍。页面可访问不代表当前用户取得研究、存储或再分发许可。
- [通达信数据服务](https://www.tdx.com.cn/tdxdata.html)介绍数据库服务。未取得合同、授权用途和有效期证据。
- [通达信量化接口说明](https://help.tdx.com.cn/quant/docs/markdown/mindoc-1ctuhthaq5qmg/mindoc-1h10g60jt68sc.html)描述接口数据。接口说明不能作为本地 DAY 二进制格式的官方证明。接口权限、覆盖和限制须按账户核实。
- [上交所交易规则](https://www.sse.com.cn/lawandrules/sselawsrules2025/stocks/exchange/c/c_20260424_10816482.shtml)与[信息服务](https://big5.sse.com.cn/site/cht/www.sse.com.cn/transparency/services/index.shtml)提供规则及授权办理入口。未取得可用于本项目的授权文件。

本阶段仅沿用本地 TDX 接入路径。未访问付费接口，未取得账户、合同、可用配额、历史首次可用时间和独立日历证据。免费额度、请求频率、延迟及完整历史覆盖均为 UNKNOWN。交易分钟线、指数基准及额外供应商不在本次实现范围。

## 数据与执行边界

未读取或复制真实行情记录。实际新增真实数据 0 条，已核验真实证券 0 只，日期覆盖 UNKNOWN。现有本地文件不等于授权证据。无法据此宣称真实行情、真实回测或严格 PIT 验收通过。

转换前检查 Raw 和实验版本的用途授权。格式、映射、身份和逐行可用时间分别要求签名证据。输出仅为待审研究候选，保留 Raw 行指纹和映射指纹。历史回测要求逐日重放、逐行格式和语义证据、单证券历史池、完整日历及交易约束和公司行为覆盖证明。包含公司行为的窗口当前阻断。原始价格口径不做复权。研究结果使用下一交易日开盘、固定数量、显式费率和滑点，按价格最小单位取整。停牌取消待执行订单，未知估值保留未知。无法模拟盘口、撮合及组合交易。

## 运维与证据

现有实验导入命令见 `python -m pfrt.datasets.experimental_cli --help`。候选准备命令见 `python -m pfrt.datasets.tdx_research_bridge --help`。证据包、信任策略和证据文件由本地可信操作员独立提供。候选输出要求仓库外私有目录和持久化授权，使用独占创建及 0600 权限。签署候选、来源声明与研究配置后，使用只读历史回测 API。各证据结构见对应模块及合成测试。详细数据和报告仅保存在本地。

独立检查使用 `scripts/acceptance/verify.py`，见同目录 README。其 PASS 仅说明输入值的技术比对通过，无法认证来源与许可，LOCAL_AUTHORIZED 仍为 BLOCKED。

## 验收与遗留

合成单元与反向测试覆盖映射篡改、缺失证据、历史修订、未来记录、缺失数据、冲突、交易限制、费用及账本。真实证券覆盖、终端交叉核验、完整历史时点与幸存者偏差、公司行为复权和真实回测均为 BLOCKED 或 NOT VERIFIED。完整测试与 CI 状态见本阶段验收记录。

下一步需取得明确用途授权、格式证据、带历史可用时间的版本化记录、交易日历和证券生命周期证据、公司行为覆盖证据及独立参考行情。先对少量证券和特殊交易区间独立核验，再扩大范围。

## 既有其他来源

沿用 [既有国内来源调查](../data-sources/DOMESTIC-SOURCE-RESEARCH-20261222.md)。Tushare、AKShare、BaoStock 仍需账户权限、接口覆盖和数据许可核查。现有 CSV/SQLite 适配器只是本地格式入口，不能证明数据授权。本轮没有新增供应商或调用这些服务。

## 后续核验

本阶段之后的本地逐行 Raw、实验转换与有限公开参考核验见 [0.4 核验记录](LOCAL-EVIDENCE-04.md)。历史报告保留原有结论。

## 量额与时点调查

本阶段分析了 8 条受限索引样本、单位候选矩阵、float32 ULP 和联合 OHLC 量额约束，结果及官方文档边界见 [0.5 记录](LOCAL-EVIDENCE-05.md)。原始、Raw 和实验转换逐行一致；独立行情来源仍不足以确认单位。PIT、完整日历和公司行为证据仍 NOT VERIFIED。

## Historical Data Trust & PIT Certification

基于 main `010d3639ee3d5f87da614017d7ae9818511f747e` 完成官方/公开来源与授权矩阵、最终准入矩阵及 PR CI 合并流程复核，见 [来源与授权决策](SOURCE-AND-AUTHORIZATION-DECISION.md)、[最终验收矩阵](FINAL-ACCEPTANCE-06.md) 和 [CI 合并门禁](CI-MERGE-GATE.md)。既有 PIT、证据准入、日历、公司行为及独立回测实现被复用；未取得许可行情文件或历史可用时间证据，Strict PIT、Standard 和真实回测仍 BLOCKED。

新增 fail-closed PR CI 检查器 `scripts/acceptance/pr_merge_gate.py`，Auto Merge 只能在当前 PR head 的所有检查通过、预期 PR workflow 成功且 head SHA 未变化后请求，并固定到该 SHA。主分支保护当前没有 required status checks/required approvals，helper 无法替代平台规则强制执行；未改保护规则。PR #96 的 Auto Merge 早于 CI 完成，事后 PR CI 和 main CI 均通过；具体时间和影响见 CI 合并门禁报告。

补充登记了 Tushare Pro 日线接口的提供方专属字段单位证据（成交量手、成交额千元人民币）；它不适用于 TDX `.day`，也没有确认精度、逐行 PIT 或持久化权利。准入测试明确断言 TDX 量额单位仍为 UNKNOWN。验收、Evidence 测试、金融回归、Web 构建及 mock 浏览器预览均已运行；详细命令见最终验收矩阵。
