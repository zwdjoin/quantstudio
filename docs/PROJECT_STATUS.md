# QuantStudio 项目愿景与状态

## 1. 项目愿景

建设一套供个人长期使用、持续迭代的一体化专业金融投资分析系统。它不是单一行情软件或单一回测工具，而是覆盖多资产数据、行情分析、基本面研究、技术指标、量化研究、组合风险、个人资产记录、知识管理和AI辅助研究的统一工作平台。

## 2. 用户与定位

- 目标用户：专业个人投资者、量化软件开发者、量化策略研究者。
- 服务对象：个人自用、单用户优先。
- 产品定位：综合型金融终端，各核心研究模块均衡发展。
- 专业程度：分层设计，兼顾高密度专业操作与可理解性。
- 长期原则：持续扩展资产类别、数据源、研究工具和运行部署能力。

## 3. 用户确认的核心使用场景

日常行情与K线查看；自选标的和指标长期跟踪；自定义技术指标与量化公式；股票财务及基本面分析；股票、债券、期货、期权和基金筛选；历史数据统计；量化回测与策略验证；多资产关联性分析；投资组合及风险分析；模拟交易；在满足授权、合规和独立风控前提下的真实交易连接。

## 4. 资产覆盖愿景

长期覆盖A股、港股、美股、欧洲及其他海外股票；境内外国债、地方债、政策性金融债、信用债、可转债、可交换债、同业存单及海外债；国内外商品期货、金融期货及股票/ETF/股指/商品期权。辅助覆盖指数、ETF/LOF、公募基金、REITs、汇率、贵金属、商品现货、宏观指标及数字资产行情。

首期优先国内市场，先建立A股及国内债券、期货、期权的基础能力。全市场标的和历史失效标的应尽可能保留，但数据可用性、许可及来源覆盖必须如实标注。

## 5. 运行与技术方向（用户确认约束）

- 首期终端：macOS、Windows、Web客户端；Linux服务端能力纳入长期部署路线。
- 首期部署：本地单机，后台服务独立运行；未来可迁移至独立服务器。
- 参考硬件：Apple Silicon Mac、16GB统一内存。
- 本地数据和计算优先，支持离线研究、后台更新、断网恢复和任务补偿。
- 前台交互优先，后台任务资源可配置。
- 支持单用户，预留多用户扩展；首期仅本地访问。
- 软件升级由用户确认，升级前备份，支持失败恢复和回退。
- 需求、实现、测试、验收应可追溯，自动化质量门禁持续执行。

## 6. AI与交易边界（用户确认及安全约束）

AI用于自然语言查询、知识库检索、研究辅助、公式/脚本解释、数据整理和报告草案。AI生成内容必须标识并由用户验证。AI不得独立执行真实交易，不得直接修改核心金融数据。真实交易功能必须与研究脚本隔离，默认关闭，只有独立授权和强制风险检查后才能启用。

## 7. 交付状态声明

仓库中已有需求登记、架构评审、技术验证、研究工作台PoC及质量资料。它们是历史研发证据，不等于全部需求已经实现，也不等于系统已具备生产级行情、财务数据、交易或安全能力。每份报告只对其记录的提交版本、环境、数据样本和测试范围有效。

## 8. 范围管理

用户确认的需求必须保留；助手建议、架构建议、合规约束及待决事项分别标注。MVP/P0/P1/P2为实施规划工具，不得反向删除长期需求。范围变更必须记录原因、影响模块、需求编号、任务、测试和验收变化。

## 9. M1.2 工程恢复状态（2026-12-19）

已将用户提供的 M1.2 closeout review 包恢复至 `recovery/m12/`，包内 324 项清单文件全部通过 SHA-256 校验。恢复工作区的 Web 构建、20 项市场回归和 51 项财务/数据回归通过。完整本地门禁仍为 FAIL：原始历史提交和治理快照缺失，原生 macOS 人工验收未执行，真实数据授权仍阻塞。不得将恢复包或局部测试通过描述为正式产品验收通过。详情见 [M1.2 工程恢复记录](../recovery/m12/M12_RECOVERY_REPORT.md)。


## 10. 当前持续研发状态（2026-12-20）

### GitHub 与成果定位

- 正式开发基线当前在 `feature/indicators-future-function-guard`，提交 `3ab2c1b`；原 PR #7 仍打开。该分支和工作区未改动。
- M1.2 恢复分支 `feature/m12-engineering-recovery`，提交 `fd5c384`，远程存在；原始治理快照和历史提交仍缺，完整门禁未通过。
- B 组产品提交 `5111676` 在远程 `recovery/cloud-continuation`；其 M11 CLI 与 M1.2 schema v2 口径不同，保留在独立分支。
- MAEF 修复候选 `5f30b45` 在 MAEF 的独立候选分支及 PR #128，未合并；本轮未重复进行 MAEF 专项验证。

### 本轮研发增量

在既有合成 schema v2 文件预览上增加显式确认导入、Center 事务发布、不可变版本及结果回执。服务默认读取最后一个已提交版本；导入发布后行情 API 与图表切到新版本。同一原始文件重试可幂等返回原回执；不同内容重复业务修订冲突拒绝；被隔离的批次拒绝整体发布。浏览器上传原始字节到经本机认证 API，不发送本地路径。预览阶段仍无写入。

- **真实前后端路径通过**：浏览器选文件、预览、确认，FastAPI 收到实际 HTTP 请求并发布版本，工作台行情表/图反映新行；关闭 API 与 Web 后以同一数据目录重启，自动读取最后已提交版本并再次查询。mock API 检查仍保留，未替代真实联调。
- **回归通过**：较早的版本历史检查记录 26 项 market；本次最新 M1.2 market 29 项且全部必要测试定义绑定通过，financial/data 51 项；TypeScript/Vite review build；mock API 浏览器检查；真实 HTTP 导入、版本查询、指标配置和重启持久性浏览器检查。最新的详细命令、退出码和日志在 `recovery/m12/docs/quality/m12-runs/M12-INDICATORS-20261220T031517Z/`。
- **边界**：只用 synthetic M1.2 schema v2 日线，许可必须为 `project-test-only`；未用真实供应商数据。API 当前按单 worker 本机服务，发布串行锁为进程内。全格式/全需求验收、M1.2 完整历史门禁、Rust/Tauri 与 macOS 验收仍未通过或未完成。REQUIREMENTS.csv 的正式状态继续保持未验收。
- **审查维护项**：独立只读审查发现任意历史版本 ID 需要额外授权范围检查；已增加 schema/source/license/quality 校验、版本目录前置 SQL 过滤及受限来源回归测试，第二轮验证通过。导入重放以原始文件字节识别；JSON 空白或键顺序变化会改变幂等键。当前测试单独覆盖提交前 rename 失败，提交后响应丢失场景未新增独立测试。详细审查和启动环境问题见版本质量记录 `run.json`。
- **指标增量**：从未合并 PR #7 的远程提交 `3ab2c1b` 复用 m04.2 因果/受限 AST 核心；M1.2 API 按显式版本和 as-of bars 计算。行情图可切换 MA/EMA，周期输入限 2–200；图例显示公式、有效点数和窗口不足状态，版本切换、raw/adjusted 口径均继续锁定。工作台公式输入保留 `MA(C,3)` 默认行为。回归为 market 29 项含必要绑定、financial/data 51 项、Web 构建、mock 浏览器和真实 HTTP 浏览器端到端全部通过。准确命令及输出：`recovery/m12/docs/quality/m12-runs/M12-INDICATORS-20261220T031517Z/`。
- **指标限制**：只支持图表 MA/EMA 参数配置和受限公式子集；公式结果是 binary64 近似，不作为精确金额。公式保存/编辑器、多输入输出或完整公式兼容未实现。未来函数列表明确只是已知名单。真实数据、完整指标需求、Tauri/macOS 验收未覆盖。初始环境缺依赖、静态构建与浏览器并发导致的超时及修正过程保存在该 run 目录的 `triage.log`。
- **基本面增量**：`/api/v1/query` 复用 Center，以显式版本、标的和 as-of 查询 synthetic facts；历史版本仍可查，schema/source/license/quality 不符版本拒绝。工作台按报告期展示报表与 scope、值/币种/单位、published_at、available_at、revision，并标明合成测试边界。真实 HTTP 浏览器检查最新版本 UI 查询与历史版本 facts API；market 29、financial/data 51、构建及 mock browser 均通过。最新完整证据：`recovery/m12/docs/quality/m12-runs/M12-FUNDAMENTALS-20261220T032814Z/`。
- **基本面限制**：数据仅来自 project-test-only 合成 fixture；没有真实披露来源覆盖或完整财务分析/估值功能。REQ-FUND-0010 仍为限定子集验证，不是正式接受。
- **工作区目录**：此任务仍位于 `recovery/m12/` 的隔离集成分支中，PR #9 草稿待独立审查；没有把恢复代码宣称为正式基线集成。

## 11. 根目录集成候选（2026-12-20）

- **集成范围**：在独立分支 `integration/mvp-research-baseline` 合入 PR #9 当前代码并将 M1.2 schema v2 运行树增量迁至根目录 `apps/web`、`apps/desktop`、`backend`、`packages/contracts` 与 `fixtures/financial_golden`。根 `pyproject.toml`、导入测试路径及 `.github/workflows/quantstudio-mvp.yml` 指向候选运行树；必要 M1.2 测试绑定和历史对照文件一并保留。`recovery/m12/` 原始恢复快照和原分支未改写。
- **当前候选验证**：根路径可编辑 Python 安装通过；M1.2 market 29 项通过且必要测试定义/断言绑定全部通过；financial/Center 51 项通过；Web TypeScript/Vite review build、mock API Chromium preview 和真实 FastAPI/Vite/Chromium 导入、持久化版本、PIT 历史查询、指标、合成基本面及服务/Web 重启联调通过。精确命令、JSON 报告与目标 SHA 记录在 `docs/quality/mvp-integration-runs/`。
- **历史失败保留**：迁移首轮 financial/Center 执行因根目录缺少被 `test_m12_contract.py` 明确引用的 M1.2 原始断言基线文件而报错；已从未修改的 `recovery/m12` 复制基线快照，第二轮 51/51 通过。本地 `npm ci` 受只读 `/home/agent/.npm/_cacache` 与损坏缓存影响失败；本次 Web 构建和浏览器测试使用归档目录与同一 `package-lock.json` 对应的已安装依赖。CI 仍配置为干净 runner 上 `npm ci`；GitHub CI 结果需在推送后如实核实。
- **状态边界**：这是新根目录候选，不是主线合并或正式验收。PR #7/#8/#9、B 组远程分支及 MAEF PR #128 保持各自状态；main 未修改。Rust/Tauri、macOS 原生验收、原始 Git/治理快照、正式数据接受和真实金融数据许可仍受阻。所有行情/财务联调使用 project-test-only 合成样本。
- **新增真实 HTTP 覆盖**：已在下一增量加入提交成功后丢弃首次 HTTP 回执、用户重新确认并重放原字节的端到端路径；重试返回原 version 且标记幂等，没有第二次发布。另验证工作台搜索、加入“我的自选”、显式保存及服务/Web 重启后的 preferences API 回读，成员与 adjusted 研究口径都保留。
- **自选视图缺陷已修复并验证**：初次真实 Chromium 点击“自选”视图时出现 30 秒操作超时；日志显示切换后表格数据数组在每次 render 重建，引发表格模型重复重置。将视图数据按选择状态、列表成员和目录稳定 memo 化后，真实点击、列表成员展示及 API/Web 重启后恢复展示均通过。原失败及修复证据保存在当前 integration run triage。仅覆盖合成标的子集。
- **下一项研发**：复核 `TASK-SCREEN-0001` 全市场标的池的范围和独立参考设计。其现有验收模板是占位状态，真实标的覆盖受数据授权限制；先明确可验证的合成子集，不把合成结果作为全市场接受。

### 未解决问题与最小条件

- 原始 Git 历史、治理/保护快照和历史门禁：需要上游仓库或可校验归档及完整 refs/规则导出。
- 正式数据接受：需要恢复正式数据接受记录和样本谱系。
- Rust/Tauri 构建：需要装有项目锁定版 Rust、系统依赖及 Tauri 工具链的构建机。
- macOS 原生人工验收：需要真实 macOS 设备、指定签名/权限配置及可追溯的人工记录。
- 真实数据授权：需要数据提供方书面许可或授权凭据，明确研究/存储/展示范围和期限。

以上阻塞不妨碍继续做限定合成数据研发，但不允许将合成验证升级为真实数据接受或产品正式验收。`TASK-IO-0003`、`TASK-DATA-0074`、`TASK-IND-0015`、`TASK-IND-0001`、`TASK-FUND-0010` 均有已实现并验证的合成子集，但记录和正式 REQ 状态仍未验收。下一项沿现有 TASK-IND-0015 评估公式保存与复用结果的最小范围及依赖；PR #7 保持独立，不自动合并。

### 后续研发检查点（2026-12-20）

- 独立研发分支：`feature/mvp-pool-formula-screening`，从 `integration/mvp-research-baseline` 的已验证候选 `fa9498b8b5a5000cd4789dd664288893ca166ea2` 建立；未合并 main。PR #11 为 draft，base 指向 `integration/mvp-research-baseline`，远程 head 为 `fb00b0e0092a0544b9bd705bb58a088cb54e0d7a`；该 head 的 GitHub Actions Run 15 已通过。
- `TASK-SCREEN-0001` 的可执行子集已限于版本化合成数据集：按 security-master effective date 返回 LISTED 标的、stable instrument/issuer ID、有效代码及名称、交易所、资产类型和数据版本/来源/许可/质量/覆盖元数据。security-master 资格日期与 Center 记录 available_at PIT 分开计算；搜索仅匹配当日有效 alias。标的池和自选保持分开。受授权 synthetic 样本不等同真实全市场。
- `TASK-IND-0045` 子集新增公式资产 SQLite 表和 REST CRUD，保存名称/表达式/引擎版本/修订，不保存指标结果；支持乐观修订、重启加载、跨标的按需重算。响应绑定公式 id/revision、instrument、version、日期范围、as-of、price view、anchor 和指标版本。沿用 m04.2 有限表达式/已知未来函数拒绝边界。
- `TASK-SCREEN-0024/0025/0026/0029` 子集新增收盘价、复用 m04.2 核心的 MA(3) 收盘值、合并收入（CNY 统一单位）单层 AND/OR 筛选、原始/调整研究口径、排序和 SQLite 条件持久化。筛选锁定版本、PIT、证券主数据日期；停牌、缺失或窗口不足为 UNKNOWN 且不匹配；未执行 NOT 和嵌套筛选。合成独立手算参考：2024-01-08 close 为 14/15/16，SMA(3) 为 13/14/15，收入归一为 1234125/NULL/1234125 CNY；`close>15 AND revenue>0` 命中 `INS_SYN_00002`，OR 命中 `INS_SYN_00000` 与 `INS_SYN_00002`；`sma3>14` 只命中 `INS_SYN_00002`。
- 当前验证：原 M1.2 锁定市场/API 29 项及定义绑定通过；独立研究 API 2 项覆盖生命周期池、公式资产、筛选 AND/OR、混合货币单位归一和 MA(3)；财务/Center 51 项通过；真实 HTTP Chromium 工作台检查验证池加载、筛选、条件保存/恢复、结果加入自选、公式保存及图表复用、API 进程重启恢复；TypeScript/Vite review build、mock preview browser、既有真实 HTTP 导入/自选/PIT/基本面/公式回归均通过。完整历史门禁、真实全市场/授权、正式接受、Rust/Tauri、macOS 原生验收仍未完成。
- 证据目录：`docs/quality/research-workbench/RESEARCH-20261220T044322Z/`。PR #10 保持未合并；此分支的新 PR 目标为集成候选，不合并 main。
- 下一项：保存研究运行快照并支持按版本/PIT/公式/筛选定义复现，随后评估研究工作区和 Python 日线研究接口。标的池全市场覆盖、完整公式筛选、回测账本和绩效分析仍按现有路线图，不在本次限量子集中声称完成。


### 2026-12-20 研究运行快照检查点

- 新分支 `feature/research-run-snapshots` 从 PR #11 已通过 CI 的产品开发分支提交 `fb00b0e0092a0544b9bd705bb58a088cb54e0d7a` 建立；PR #12 为 draft 并以 `feature/mvp-pool-formula-screening` 为 base。初始 head `2bc3552df428b6464f4b3ff34d00153fab92fab6` 的 Actions Run 16 已通过；分页和 stale-result 后续修正已本地通过，正在形成新远程检查点。
- 新增受限筛选研究运行快照：只保存经当前服务实际执行并验证为授权 synthetic 数据的 screening 定义及结果，记录版本、授权范围、effective_on、PIT、价格口径、完成状态、开始/结束时间。SQLite 记录只追加，单份结果最大 5 MiB；历史列表默认 50 条、可分页并受 100 条单页上限约束；列表用 SQLite JSON 元数据投影读取，不载入每个完整结果。筛选条件变化后旧结果会标记过期并禁止加入自选；复现定义以规范化 JSON 加载，浏览器回归确认一致复现仍可加入自选。
- 复现会使用原快照中的不可变版本及筛选参数重新运行，新增关联记录并对比完整结果；不覆盖历史运行。真实 HTTP/Chromium 已验证保存、复现、API 重启后的读取。
- 关联 TASK/TC `TASK-RESEARCH-0020/0021/0024/0026/0029` 仅将本限定筛选子集验收为 PASS；通用研究项目、Python/notebook、失败任务日志/进度、环境及包锁定和完整历史复现仍未实现。正式 REQ 验收仍未通过。
- 证据目录：`docs/quality/research-runs/RESEARCH-RUNS-20261220T051546Z/`。GitHub CI 及 PR #12 需推送后确认。

### 2026-12-20 TASK-RESEARCH-0004：只读 Python 研究客户端子集

- 独立分支 `feature/python-research-client` 基于 PR #12 的远程 head `d99f569a34663b54bb7df57674985e7e8c7c2c65`。PR #12 Run 18 已成功，仍为草稿且依赖 PR #11；两个 PR 都没有合入 main。
- 新增 `pfrt.research.ResearchClient`：通过 Bearer token 访问严格限定的 `127.0.0.1` FastAPI，支持合成版本目录、显式版本/PIT/证券范围查询以及受限筛选请求。阻断重定向，设置调用超时、请求/响应字节上限、数据集与版本格式边界，并检查返回数据仍是 synthetic/project-test-only/VALIDATED_SYNTHETIC。此模块本身不执行用户 Python、不写数据集、不宣称提供脚本隔离。
- 真实 HTTP Python 调用和 Chromium 工作台联调通过：授权客户端查询 `INS_SYN_00000` 于 2024-01-08 的合成收盘价 14；独立手算 close>15 预期只返回 `INS_SYN_00002`。API 重启后已有研究快照、公式、自选和筛选仍可恢复。
- 本地验证：研究 API/客户端 8 项通过，锁定 M1.2 市场 29/29（保留必要定义绑定），financial/Center 51/51，Web review build、mock preview browser、真实 HTTP 导入/重启和研究工作台/客户端/重启检查通过。FastAPI 既有 `on_event` 弃用提示出现但未影响测试结果。细节与输出：`docs/quality/python-client/PYCLIENT-20261220T054429Z/`。
- 独立评审在首个客户端提交上发现 urllib 代理环境可能转发 loopback Bearer token；已禁用代理处理，并以显式 HTTP/HTTPS proxy 环境模拟增加回归。修复后的客户端 8 项研究/API测试、研究工作台真实 HTTP 和导入/重启 Chromium 回归均通过，PR #13 修复 head `04283dc4e1e207d12ad64788244e4e29ec579a22` 的 GitHub Actions Run 20 全部成功。初次真实导入浏览器进程有一次超过两分钟的挂起，停止测试自身服务后单独重跑成功，详情保存在 triage log。
- `TASK-RESEARCH-0004` / `TC-RESEARCH-0004` 当前仅标记限定合成只读客户端子集通过；REQ 父项仍未正式验收。任意 Python 脚本执行、研究环境隔离、第三方依赖、Notebook 和真实数据仍未实现/授权。合成夹具不代表真实全市场。
- 后续滚动任务已开始：`TASK-BACKTEST-0001` 单标的日线合成子集，锁定版本/PIT、受限 MA(2) 规则、下一条日线开盘成交、固定股数/手续费和不可变结果复现；完整财务规则及正式接受仍受限。


### 2026-12-20 TASK-BACKTEST-0001：单标的合成日线回测子集

- 新独立分支 `feature/daily-backtest-synthetic-slice` 基于 Python 只读客户端分支；实现受限 `MA(C,2)` close-vs-formula 长仓研究规则。信号在收盘计算，只能在下一条 manifest-calendar 交易日的原始开盘按固定股数全成；每次成交收固定手续费，Decimal 记录资金、成交金额、手续费和权益；策略阈值复用 m04.2 的 binary64 公式结果并在运行记录中声明。无自动清仓。
- 研究 API 按显式不可变版本和 PIT 读取，要求主数据标的在范围末日有效；拒绝不完整日线 session、未建模公司行动、越权版本、异常数据与未来函数。SQLite 保存 append-only 运行及完整结果；重放使用原数据版本，创建关联的新运行。当前工作台可运行、选择已保存运行、复现并显示模型、PIT、资金、持仓、成交数及合成边界；真实 HTTP 浏览器检查覆盖 API 重启后重新授权、加载旧运行及再复现。
- 独立手算输入 `9,10,11,10,10`、初始现金 1000 CNY、固定 10 股、单次费用 1 CNY、`MA(C,2)`：Jan 3 close 10>9.5 买入信号；Jan 4 open 11 买入后现金 889；Jan 5 close 10<10.5 卖出信号；Jan 8 open 10 卖出后现金/权益 988。真实 HTTP 工作台夹具独立预期期末权益 1019，且保存、复现和 API 重启后运行仍可读取。
- 验证：M1.2 29/29（定义绑定保留）、研究/回测 API 15/15、回测单元 7/7、financial/Center 51/51、Web 构建、mock preview、真实 HTTP 导入回归及真实 HTTP/Chromium 回测保存/复现重启联调均通过。独立 PR 审查指出超大 Decimal 指数内存膨胀和 PIT 字符串比较两项问题，均已修复并加入回归测试；审查复核无相关阻塞，GitHub Actions Run 23 对应修复提交全部通过。证据：`docs/quality/daily-backtest/DAILY-BT-20261220T060749Z/`。
- 限制：仅授权 synthetic schema v2/project-test-only。单资产、long-only、固定数量/固定手续费模型；不模拟滑点、税、最小佣金规则、部分成交、涨跌停、流动性、公司行动、股息/拆并或复杂交易规则；遇到有行动的区间拒绝运行，持仓遇停牌时权益为 UNKNOWN，不假设成交。它不是正式回测/执行模型，REQ 父项仍未正式验收；`TASK-BACKTEST-0010` 日线完整能力仍未完成。

### 2026-12-20 主线集成候选

- 用户已授权将满足门禁的阶段性产品成果持续集成至 `main`，不将主线视作只有完整产品正式验收后才合入的发布分支。主线集成不改变需求正式验收、真实数据接受或发布状态。
- GitHub 实际 `main` 为 `5ddc02fb1225e14ddf550b88044f89c97d0e1122`。当前统一候选为 `feature/daily-backtest-synthetic-slice`，head `2ff18d540c3a6bea20e5215963064d137115a19b`，是 `main` 的 27 个提交后代；GitHub PR #14 已改为目标 `main` 的 ready-for-review 整合 PR。它包含 PR #10 的根目录整合及 #11 标的池/公式/筛选、#12 研究快照、#13 Python 查询客户端、#14 基础合成日线回测。根目录 `apps/web`、`backend`、`packages/contracts` 与 CI 为实际产品运行树，`recovery/m12/` 归档和原验证证据保留。
- GitHub Actions Run 26 在精确候选 head `2ff18d540c3a6bea20e5215963064d137115a19b` 的 main-target PR 上成功，19 个步骤全部通过；Run 25 在前一候选 head 的 main-target PR 上成功，Run 24 在前一产品 head 成功（当时 base 仍是 `feature/python-research-client`），Run 23 在回测安全修复 head 成功。独立集成评审对 `be2e326...` 与当前 main 的全量差异未发现源代码阻塞；PR #14 的回测审查已验证 Decimal 范围及 PIT 规范化修复。测试和范围限制见对应证据目录。
- PR #10–#13 仍 open/draft；PR #14 open、ready-for-review、mergeable，目标为 main。#10–#14 形成包含关系链，PR #14 作为统一候选。PR #7 为独立历史分支，根运行时包含经测试的 m04.2 因果指标与已知未来函数拒绝能力，但没有把 #7 的旧 `round4/` 改动复制到运行树。待统一候选集成后，再将已由运行树替代的 PR 合理关闭并保留历史分支/评论。
- main 分支公开端点显示 `protected=true` 且 required status contexts 为空；GitHub rulesets 列表为空。完整分支保护 API 返回 403（Resource not accessible by integration），因此必需账户审批及其它规则仍未知。PR #14 保持 open 且 ready-for-review；已按用户指示启用 GitHub auto-merge（merge commit），由 GitHub 等待受保护 main 的现行合并条件满足后自动处理。未修改保护规则、未绕过门禁。完整分支保护 API 返回 403，当前集成无法查看账户审批及其它规则；auto-merge 是否还在等待某项条件以 GitHub PR 当前状态为准。
- 下一滚动研发：先在稳定 main 上完成 `TASK-BACKTEST-0010` 可执行日线范围（规则和成本更完整但依然限定数据授权）；再推进初始持仓/账本、绩效指标、个人资产与知识库、运行/备份恢复和 MVP 全流程联调。未授权真实数据、正式接受、历史质量门禁、Rust/Tauri 及 macOS 人工验收继续保持原状态。
