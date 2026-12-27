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

## TDX 本地研究方向调整（2026-12-26）

用户确认以本地通达信为个人研究主来源，普通研究不等待严格 PIT；此指令只调整产品研发优先级，不形成供应商许可，也不改变 Standard、PIT 或实盘门禁。基于 main `f615ba97e84e2e206d501614cd647b1c6faebc31` 建立 `feature/tdx-primary-local-research`。

新增只读 DAY 资产盘点程序 `scripts/tdx_asset_inventory.py`，输出要求仓库外私有路径并使用 0600 文件权限；公开方法记录见 [本地资产盘点](LOCAL-ASSET-INVENTORY.md)。本次用户授权目录仅发现 DAY 文件；不据文件名前缀推断资产类型，不推断未发现的分钟线、证券主数据、公司行为、复权因子或备份存在。完整路径、逐文件哈希、标识及具体资产计数只保存在本机私有报告。

新增 `tdx_local_source` 单文件只读查询，来源 SHA-256 作为字节版本；行情 API 在显式配置本地源时提供资产列表、日线和 MA5/10/20 查询。界面明确展示 LOCAL_REAL、候选价格缩放、量额 UNKNOWN、证券身份 SOURCE_CODE_ONLY、PIT NOT_VERIFIED；文件不进入 Standard 或正式 Center 数据集。

新增 `tdx_candidate_backtest` 复用现有公式和回测引擎，在调用者明确提供价格除数、交易成本和日期范围后，对固定文件版本运行 LOCAL_REAL_NON_PIT candidate 研究；输出显示数据版本、范围、参数与限制，不造 `available_at`。缺失交易日、上市/退市、公司行为、历史修订、存活者偏差和授权均未验证，因此结果不是 VERIFIED_RESEARCH 准入，也不是严格 PIT 回测。实际本地运行摘要保存在仓库外；原始文件未改动、未入库、未上传。

截至本记录，新增/相关 Python 测试、金融回归（384 tests）、M1.2（32）、research（15）、Level 2B（31）、Center/证据/acceptance（72）及本地新增接口/盘点（7）已通过；Level 2 和浏览器 HTTP 回归尚待完整结果。Web review build 通过，存在既有 bundle size 提示。记录仅适用于本分支和本机环境。

## 全市场 Raw DayStore 接入（2026-12-26）

基于已合并 main `847a86c8290c796d876c57077216a24cca8f503a`。复用 `LocalDayUpdateHandler`、`day_store.ingest`、Worker/TaskQueue、manifest 和现有 Data Center 原始数据目录；未重做行情工作台、指标或策略功能。完整结构、准入边界和隐私处理见 [全市场 Raw 接入记录](FULL-MARKET-RAW-INGEST.md)。

本机授权目录已重新完整扫描；仅当前范围的 `.day` 文件写入清单。可解析候选被导入到仓库外 0700 私有 Raw store，导入通过并形成不可变内容版本。另用独立流式核验工具逐文件比较 SHA-256、逐行比较源记录序号、日期、OHLC 原始整数、成交额 float32 值、成交量整数、末字段和质量标记，完整比较 0 差异。详细统计和所有本地指纹保存在 0600 报告；仓库未含真实数据。

新增只读 Raw 历史查询 API `/api/v1/local-day/history`，按不可变版本、代码、日期范围、limit/offset 读取原始字段，响应携带源文件 hash、Raw 版本、导入时间与逐行质量，不输出标准单位，也不准入 Standard/PIT。扩展现有 RawCatalog 页面显示原始量价/额/末字段、质量、版本和分页。已通过含真实 Raw store 的认证浏览器查询，完整范围总数及首个分页与库内结果匹配。

本地对同一完整源快照再次运行增量导入，返回同一内容版本、记录总数和分区数，数据分区存储字节数不变。没有新的真实源变化可供实测历史修订；更新/版本变化依赖合成回归和现有不可变 DayStore 版本机制。精确记录数、可识别前缀统计、版本/hash、存储字节、性能和每文件结果均只在本机报告中。

安全准入仍为 Raw-only。文件前缀没有本地证券主数据佐证，因此股票/ETF/指数/其他身份状态均不能仅凭代码名确认；TDX `.day` 官方规范、OHLC scale、量额单位、供应商许可、日历、公司行为和 PIT 继续未验证。标准发布、严格 PIT 和实盘没有开放。

## M1.3 证券主数据与日线语义（2026-12-26）

本阶段关联 REQ-MASTER-0038/0040/0041、REQ-DATA-0047/0057（以及它们已登记的 TASK/TC/AC）。基线为 main `ee9610a6bbd745c04c190b35d5f2ab61c27ba1dd`。复用 `standard_model.Instrument`/`InstrumentAlias`/`InstrumentName`、版本化 `CalendarRegistry`、现有 `CorporateAction`/`AdjustmentFactor` 和准入模型。新增 `tdx_semantics` 只按来源、Raw 版本、稳定证券 ID、字段及有效日期解析证据；文件名前缀不能准入证券身份，某字段或证券的证据不能提升其他字段/证券，字段证据也不会自动打开 Standard/PIT。现有真实快照没有权威主数据、完整官方日历或已验证公司行为，故全量身份覆盖仍为 0/12,282 文件、完整字段覆盖为 0/30,108,169 行；未知保留。

补建的 `audit_batch_id` `tdx-raw-4365352c437445d0b235dd33da879812` 是 PR #99 既有私有导入/逐行报告的追溯关联，没有重跑/覆盖原审计或修改 Raw。发现原始审计报告没有逐记录指纹后，单独只读全部已导入源文件，按既有审计中的逐文件 SHA-256 和行数复核，并生成每个精确 32 字节记录的 SHA-256 私有压缩清单（全量记录完成，PASS）。完整本地批次封套、报告指纹和逐记录指纹为 owner-only 私有文件；三份公开摘要使用同一批次 ID，不包含路径、逐文件/逐行哈希、逐行值或 Raw 版本指纹。公开视图见 `docs/quality/data-inventory/`。

M1.3 验证：在已配置的仓库环境中，acceptance suite 为 44 tests、11 subtests PASS；M1.2 为 32 PASS；research 15 PASS；backtest 9 PASS；financial driver 385 PASS（报告仍按既有约定 `complete=false`、`external_release_allowed=false`）；Level 2 为 12 PASS；Level 2B 为 31 PASS；Center/Evidence 为 386 tests、47 subtests PASS；本地日线/TDX/admission/calendar/evidence 定向回归为 76 tests、12 subtests PASS。Web review build、mock preview、HTTP 导入/重启、合成 Worker HTTP、experimental HTTP、research HTTP 均 PASS；以已导入真实 Raw 版本运行的认证浏览器分页回归 PASS。构建仍有既有大 bundle 提示。私有审计批次创建器及逐记录指纹补充器通过合成权限、未改写原报告、版本/哈希/行数匹配和独占输出测试；实际生成 30,108,169 条记录指纹，文件与清单均为 0600，清单中的压缩件摘要复算匹配。PR #100 的必需 CI 在 head `e2dea9a0f6dccdf979d2399513873f28baa0aaa8` 上 PASS，合并门禁确认 SHA 稳定后启用 Auto Merge；合并提交为 `81c06c28a91de7fb637cf5f14b4905e936c9d0b6`，其 post-merge main CI PASS。字段单位、完整交易日历、公司行为、授权和 PIT 均未通过；Standard 发布及实盘继续关闭。

## M1.4 专项启动状态（2026-12-26）

基线为 PR #100 合并提交 `81c06c28a91de7fb637cf5f14b4905e936c9d0b6`，基于该 SHA 的 `origin/main` 建立 `feature/m14-tdx-research-admission`。合并后的 main CI 已返回 SUCCESS（workflow `QuantStudio MVP checks`，head 为该 merge SHA）。PR #100 描述在合并后清理：移除了测试收集错误堆栈/本机路径，并补入 PR CI、稳定 head 门禁和 main CI 的真实结果；不改动合并代码或原始历史审计报告。

现场只读扫描用户授权目录共发现 12,285 个文件，全部扩展名为 `.day`；当前该目录中其他类型文件为 0。未发现本地证券主数据、名称表、公司行为或复权因子文件。此结果仅适用于该授权目录，不推断其他位置不存在资源。项目已有证券主模型、字段语义模型、版本日历、公司行为/复权研究、Evidence Registry、数据准入及回测验证；M1.4 复用这些能力，不复制第二套模型。

重新读取仓库外既有 PR #99 私有导入/逐行审计 JSON（不重跑、不覆盖）确认：12,282 文件、30,108,169 行、192 分区、430,013 隔离，逐行审计 PASS、0 差异。隔离原因计数：DATE 12、OHLC 445、ZERO_ACTIVITY 429,556；量额单位未验证记录 29,678,156。任何隔离记录均未解除，也未修复/改写。当前没有达到 M1.4 身份、交易日历和公司行为证据准入的真实范围。

新增限定范围研究评估函数，仅对调用方列出的必需字段、精确来源/版本/证券和日期区间评估；它不会执行回测，也不设置 Standard 或严格 PIT。单位未知、身份/来源授权/日历未知、区间包含隔离日期或要求字段无证据时阻断。测试为合成证据契约，不能视为真实金融数据验收。实际实现与测试结果将在 PR 阶段更新。

本阶段状态（当前）：Raw 结构审计 PASS（对应 PR #99 快照）；本地证券身份、全字段语义、官方完整日历、停复牌、完整公司行为、严格 PIT 均 NOT VERIFIED/BLOCKED；供应商用途授权不由本地用户许可替代。Standard、实盘保持关闭。可继续完成无需外部授权的证据模型、质量分类、限定范围准入和合成回归；若要将任何实际证券升级为 VERIFIED_RESEARCH，仍需逐证券/逐字段/逐区间独立证据和经审查的用途权限。

M1.4 当前切片测试：`PYTHONPATH=backend/src:. .venv311/bin/pytest -q backend/tests/acceptance/test_tdx_semantics.py` 为 14 passed；`PYTHONPATH=backend/src:. .venv311/bin/pytest -q backend/tests/acceptance` 为 48 passed、11 subtests passed；`git diff --check` 通过。真实数据侧只读核对既有审计 JSON，没有重新读取/导入全部 Raw 行或改动 Raw。尚未完成 M1.4 全量分类、独立真实数据准入、官方来源核验以及后续 PR CI。

## M1.5 全市场证券身份候选（2026-12-27）

基线 `4923dbe83667083760d5eee943eb72e6fa11117a` 对应 PR #101 merge；post-merge `QuantStudio MVP checks` 实际 PASS。复用 PR #100 `Instrument`/身份证据模型和 M1.4 候选机制，没有修改 Raw、没有写入应用证券主数据，也没有将候选自动提升成准入证据。

实际从上交所公开查询接口获取 A 股/B 股/科创板 JSONP（分别 1,700/41/619 行），从深交所官方 `ShowReport` 获取 A 股列表 XLSX（2,906 条数据行），从北交所官方页面获取新旧代码对照表（248 行）。源文件及本地指纹只保存在仓库外私有目录。接口无登录墙；公开访问不等于获准再分发，来源许可和历史快照完整性未确认。映射规则按各来源自身代码字段解析；上交所 B 股记录携带公司 A 股代码时只使用 `B_STOCK_CODE`，防止 A/B 伪冲突。市场和类别均来自来源记录，文件名前缀不参与证券身份判定。

对 Raw manifest 12,282 个标识生成候选，并只读扫描已有 192 个 Raw 分区、按证券计算 30,108,169 条记录的最早/最晚日期和数量，与来源上市日期比较。最终：当前身份唯一确认 5,680（SSE 2,359、SZSE 3,073、BSE 248），上市日期前有 Raw 行转人工复核 3，UNKNOWN 6,599，已取得来源间冲突 0。确认覆盖率 46.25%；确认类型均为来源明确的 EQUITY。没有匹配 ETF/其他基金/指数身份。旧代码、历史名称、完整退市时间及有效期间仍未完整覆盖。逐文件映射队列、日期边界、完整来源摘要与哈希在私有目录，仓库仅保留脱敏汇总。

M1.5 定向验收：`PYTHONPATH=backend/src:. .venv311/bin/pytest -q backend/tests/acceptance/test_security_master_candidates.py backend/tests/acceptance/test_tdx_semantics.py`；全 acceptance 回归及 PR/merge 状态将在交付切片后记录。字段单位、真实 OHLC/量额交叉验证、历史证券身份、交易日历、公司行为和 VERIFIED_RESEARCH 均仍 NOT VERIFIED/BLOCKED；Standard/PIT/实盘继续关闭。

## M1.5 第二阶段：证券身份扩展和历史身份证据（2026-12-27）

基于 main `7a8cc3a6c40ae38b1652254e6a1676b1c0191cb7` 创建 `feature/m15-security-master-expansion`。启动时确认 PR #102 已合并，post-merge main CI run `52040920794` PASS。复用 PR #99 Raw、PR #100 身份/证据模型、PR #101 研究范围评估器及 PR #102 映射，不更改 Raw、应用正式证券主数据或准入状态。

公开和私有详细结果共用审计批次 `bb226168-ae1d-4cd1-9159-74c69d6b0fce`。新增实际取得的上交所基金和指数来源、递归基金类别树、深交所基金总表和 ETF/LOF/REIT 分类表，以及深交所名称变更和暂停/终止上市导出。深交所三个基金分类列表与总表代码/名称完全相符（ETF 786、LOF 284、REIT 32）；名称变更资料有 1,773 行，但公司全称字段不能当证券简称的完整有效期；暂停/终止上市公开导出为空，不据此推断没有历史事件。

对全部 12,282 个 Raw 文件重新运行映射：当前来源候选 7,720、弱市场提示/来源冲突 123、上市日前记录复核 38、UNKNOWN 4,401。较上一轮净增确认 2,040；其中 105 个既有自动候选因来源市场与文件前缀提示冲突而降级，不掩盖冲突。来源支持类别为 EQUITY 5,512、ETF 1,654、FUND 365、INDEX 157、REIT 32。候选不是正式证券主数据记录，历史名称/代码区间、退市和证券生命周期完整性继续 NOT VERIFIED。

对 sh600000 全 6,452 条 Raw 日线与上交所官网日线端点取日期交集：Open/High/Low 各 6,452 条在本地整数除以 100 后精确匹配，Close 6,451 条精确匹配；成交量精确匹配 5,755 条，6,441 条相对差异小于 1%，2020 年起 1,688 条全部精确。成交额 6,436 条在 float32 半 ULP 内，16 条超过 1 ULP、11 条相对差异超过 1%。未改写原始行情；单只股票的交叉核验不能证明 TDX 官方规范、全市场单位、许可或历史发布时间。TDX 成交量和成交额单位仍 UNKNOWN，差异未解释。

只读复核 430,013 条隔离数据触发条件：ZERO_ACTIVITY 429,556 中量额均零 428,940、仅量零 45、仅额零 571；OHLC 445 条的异常条件存在重叠；DATE 12 条均为记录顺序相对前序最大日期回退/重复。未解除任何隔离，未把零量额推断为停牌或把 OHLC/日期异常自动修复。现有研究准入评估器对一个单日 sh600000 scope 返回 BLOCKED（source/calendar/authorization）；真实 VERIFIED_RESEARCH 候选为 0，Standard、严格 PIT 和实盘仍关闭。

新增公开脱敏记录 [M1.5 第二阶段验收](../data-inventory/M1.5-SECOND-STAGE-IDENTITY-AND-SEMANTICS.md)。来源原件、完整指纹、证券逐行明细和差异报告仅在本机 owner-only 目录。新增测试覆盖历史资料导出解析及其“不提升证券简称身份”的边界；完整测试、差异审查、提交和 PR 结果在后续追加，不覆盖上述历史证据。

第二阶段本地回归完成：来源映射定向 11 passed；完整 acceptance 59 passed、11 subtests passed；M1.2 32 passed；financial driver 385 passed（`complete=false`、`external_release_allowed=false`）；research 15、backtest 9、Level 2 12、Level 2B 31、Center/Evidence 40 passed。Web review build、Chrome mock preview、HTTP import/restart、Worker/备份恢复、研究与 experimental HTTP、security-master API 浏览器契约均 PASS。HTTP 回归以 `PFRT_PYTHON=.venv311/bin/python` 执行；默认系统 Python 3.9 不兼容，重跑后通过。Level 2 完成耗时约 75 秒。`git diff --check` PASS。Web 既有 JS chunk >500 kB 警告及 FastAPI `on_event` 弃用告警仍存在，未扩大本阶段改动去处理。

## M1.6 历史数据可信度与研究准入（2026-12-27）

以 main `4b7e1b703258d9c9d06087d8fc08e4357d4d1c53` 为基线，复用 PR #99–#103 的 Raw、证券候选、字段证据、日历、公司行为、PIT 和研究准入实现。新增私有只读复核工具 `scripts/acceptance/review_m16_identity_candidates.py`，对 M1.5 12,282 个候选逐项分类；123 个冲突均为弱文件市场提示与来源市场相反（106 SSE hint/SZSE source，17 SZSE hint/SSE source），38 个上市日前对象为 1 ETF、37 FUND（7 个提前 8–90 天、31 个超过 90 天），4,401 个 UNKNOWN 全部没有已取得当前结构化来源候选。没有身份提升，Raw 和隔离记录未改动。逐证券复核输出保存于仓库外 0700 目录，文件为 0600。

使用 SSE、SZSE 官方网站行情端点只读抽查 6 个证券样本（股票、ETF、指数；两市场），与 Raw 共 19,368 个交集日。价格候选缩放在不同类型间有差异；SSE 指数/早期量额及 SZSE ETF 量字段仍有不一致。响应结构/单位没有足够公开 TDX `.day` 格式证据，因此保留候选口径，不建立全市场单位结论。上交所参考对照中，sh600000 的 OHLC 显示精度边界内分别为 O/H/L 6,452、C 6,451；成交量精确匹配 5,755；成交额在 float32 半 ULP 内 6,436。六个样本细项见 `docs/quality/data-inventory/M1.6-HISTORICAL-TRUST-AND-RESEARCH-ADMISSION.md`；原始响应指纹和逐证券差异仅在本机。

当前完整交易日历、证券生命周期、公司行为/复权、历史首次可用时间仍 NOT VERIFIED；严格 PIT BLOCKED。无真实 `VERIFIED_RESEARCH` 候选（0）；Standard、严格 PIT、实盘继续关闭。`PYTHONPATH=backend/src:backend/tests/center:backend/tests/market:. .venv311/bin/pytest -q backend/tests` 为 578 passed、71 subtests passed、264 既有 FastAPI `on_event` deprecation warnings；初次未加入两个测试子目录的 PYTHONPATH 时，两个跨目录测试模块收集失败，按项目现有测试导入方式重跑完整套件通过。`./.venv311/bin/python scripts/financial_test_driver.py /tmp/quantstudio-m16-financial.json` 为 385 passed，driver 保持既有 `complete=false`、`external_release_allowed=false`。新私有审计工具定向测试 4 passed。PR #104 head `5ca8f41029673b33258c3cc63d9f30c2787b287c`；PR CI run `52050637013` PASS，head 稳定门禁后请求 Auto Merge，merge commit `30efae16618b0e45620067d1d1cfe1487617dcac`。远端 main 已核对为该 merge SHA；post-merge main CI run `52051183326` 在 2026-12-27T03:33Z 查询时为 IN_PROGRESS，未记录为通过。
