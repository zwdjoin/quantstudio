# PFRT 总体架构 V1.0（评审稿）

状态：建议方案，未进行技术原型、性能或安全验收。来源：12模块需求及本包登记库。架构决策不得替代原始需求；具体版本选择须经验证。

## 1. 约束与目标
个人单用户，本地数据及计算优先，首期 macOS/Windows/Web/Linux 服务端；Apple Silicon 16GB 为参考机。国内资产优先，离线研究，关闭客户端后后台仍可运行（设备运行且未休眠时）。长期全球多资产、独立服务器、远程计算、受控AI、模拟及授权实盘。高频深度按需；历史数据受许可和来源可用性制约。首期不承诺云服务、全天候断电运行或实际券商接入。

## 2. 逻辑与物理架构
```mermaid
flowchart TD
  D[macOS / Windows desktop] --> F[Shared React/TS frontend]
  W[Local Web browser] --> F
  F --> A[Local API and event gateway]
  A --> C[Python modular business core]
  C --> J[Durable job manager]
  J --> P[Bounded calculation workers]
  J --> I[Provider adapters and acquisition workers]
  C --> S[Metadata transaction owner]
  P --> R[Read-only snapshot access]
  I --> T[Staged results]
  P --> T
  T --> V[Validation and commit coordinator]
  V --> S
  V --> H[Immutable Parquet and files]
  R --> H
  S --> H
```
服务由 OS 服务管理器托管，而不是由桌面窗口生命周期决定。主服务为业务写入权威；桌面及浏览器仅调用认证 API。计算和采集可用有界子进程，工作进程不直接更改权威数据库，输出到隔离 staging；校验和提交由主服务完成。独立进程不等同安全沙箱；未经验证的第三方脚本默认禁用，直到操作系统级权限隔离通过。未来服务端模式复用同一 API、任务及数据契约。

## 3. 技术选型与决策记录
| ADR | 建议 | 拒绝/备选 | 验证条件 |
|---|---|---|---|
| ADR-001 | Python 模块化单体 + 有界工作进程 | 首期微服务/单一UI进程 | 后台崩溃恢复、资源与权限测试 |
| ADR-002 | React/TypeScript/Vite，共用浏览器UI，Tauri 2桌面候选 | Electron备选 | 真实K线、快捷键、停靠、WebView一致性、安装升级 |
| ADR-003 | FastAPI，REST+WebSocket，OpenAPI版本契约 | 桌面直连DB | 授权、重连、事件丢失补偿及分页 |
| ADR-004 | SQLite元数据/事务，Parquet不可变事实，DuckDB分析 | PostgreSQL远程阶段候选 | 并发、备份、故障提交、内存限制 |
| ADR-005 | Polars/Arrow/NumPy，兼容pandas/SciPy/statsmodels | 预先自研全部计算基础设施 | 数值一致性、依赖及内存 |
| ADR-006 | 内置持久化任务队列，独立工作进程 | Redis/Celery等后续按需 | 恢复幂等、取消、超时、优先级 |
| ADR-007 | 公式统一IR/受限解释器，Python走独立SDK | 对通达信/同花顺表达式直接eval | 参考测试语料、不支持项明确、权限验证 |
| ADR-008 | 本地知识文档/SQLite FTS5，语义索引后续可重建 | 首期独立向量数据库 | 召回、引用、删除及权限测试 |
| ADR-009 | AI适配器/预算/授权工具，草稿审阅 | AI直接执行交易/SQL写入 | 外发白名单、恶意文档、费用限制 |
| ADR-010 | pytest/Vitest/Playwright及跨平台CI | 无测试快速发布 | 需求关联与真实证据 |

UI候选：Lightweight Charts（K线）、ECharts（统计）、TanStack Table及虚拟化、Dockview（停靠）；版本、许可证、复杂图表实现及打包可行性须另行核实。Tauri使用系统WebView，参见 https://v2.tauri.app/concept/process-model/ 。DuckDB本地文件并发限制见 https://duckdb.org/docs/current/connect/concurrency ；SQLite WAL不用于跨主机网络文件系统，见 https://sqlite.org/wal.html 。本方案不依赖未验证的跨进程数据库写入能力。

## 4. 领域模块及边界
| 模块 | 权威对象 | 对外契约/依赖 |
|---|---|---|
| master | instrument、issuer、listing、symbol_alias、calendar、contract | 标的解析、历史标的池、交易日历 |
| datasets | dataset、source、license、manifest、revision、quality_issue | 快照、PIT查询、提交、来源与授权；依赖master |
| quotes | bar、tick、orderbook、quote_snapshot | 查询、订阅、复权/连续合约视图；依赖datasets |
| fundamentals | statement、metric、event、macro_series | 财务、宏观、公司及发行人查询；依赖datasets/master |
| indicators | formula、formula_version、function、evaluation | 定义、编译、计算、缓存；依赖datasets |
| research | factor、strategy_spec、experiment、run、result | 研究环境、统计、因子、实验；依赖indicators/datasets |
| backtest | simulation_run、fill、position、ledger | 向量/事件驱动结果；依赖research/rules |
| rules | rule_version、cost_model、calendar_reference | 适用交易约束、成本、市场时点 |
| portfolio | account、ledger_entry、valuation、holding_snapshot | 实际资产记录及核算；依赖master/datasets/rules |
| performance | performance_definition、return_series | 统一收益率、风险统计；依赖ledger/行情，不能混用账户 |
| screening | condition_tree、universe_snapshot、screen_result | 统一表达、历史时点筛选；依赖master/indicators |
| tools | calculator、spread_definition、option_analysis | 专业研究工具，复用指标、市场数据及统计 |
| events_alerts | event_version、alert_rule、notification | 统一金融事件、监控、通知去重；依赖datasets/jobs |
| knowledge | document、document_version、link、attachment | 笔记、研究知识、全文索引、引用 |
| ai | model_profile、ai_run、draft、citation | 只读查询、受控工具、候选草稿；依赖knowledge/datasets/jobs |
| reports | report_template、report_version、artifact | 历史快照、导出；依赖研究/知识/资产 |
| jobs | job_spec、job_run、attempt、lease、checkpoint | 任务持久化、重试、优先级、资源 |
| platform | config、workspace、identity、audit、backup | 权限、配置、升级、日志、恢复 |
| trading (disabled) | intent、order、fill、reconciliation | 后续独立授权执行、风控；不可从AI或普通脚本调用 |

域之间仅通过应用服务契约和明确的查询接口通信，不直接修改其他域持久化表。依赖方向：UI → application → domain → ports；基础设施实现ports，不能向上反向依赖。共享内核仅包含稳定标识、时间、货币、结果与错误类型；不形成万能utils模块。

## 5. 数据设计
### 5.1 权威归属
SQLite：配置、标的/别名、授权、数据清单、任务、研究目录、投资流水、审计；由主服务进行事务写入，WAL仅本地支持，短事务及有界重试。Parquet：标准化时序/财务版本/因子等不可变文件；原始供应商响应按许可存入原始文件区。DuckDB：按manifest读取Parquet；每工作进程独立临时或内存连接，有明确内存及线程限制；如需持久分析数据库，仅一个写入进程拥有，其他进程不并发打开读写文件。分析缓存可重建，不能成为第二个权威源。文档库以版本化内容文件+元数据引用管理。

### 5.2 数据目录建议（逻辑，实际路径可配置）
```
data/
  metadata/catalog.sqlite
  raw/{provider}/{dataset}/
  curated/{dataset}/{market}/{year}/
  research/{project_id}/{run_id}/
  knowledge/{document_id}/{version}/
  attachments/
  staging/{job_id}/
  cache/
  backups/
```
权威数据、临时缓存、归档和个人资产严格区分。禁止缓存清理触及已引用快照。大文件分区按实测选择；避免每标的每天一个微小文件。外部磁盘须验证文件系统语义；提交时临时文件与最终文件应在同一文件系统。

### 5.3 时间和PIT
所有可修订事实至少记录 instrument_id、dataset_id、source_id、event_time/period_end、published_at、available_at、ingested_at、revision_id、schema_version、quality_status、unit/currency、payload_hash、license_id。不同数据集按需增列。时间统一UTC保存、明确原时区及交易日；期货夜盘按市场交易日归属。PIT选择 available_at 不晚于查询时点的最新合格版本；没有历史可用时间证据则标记不可确认，不通过简单回填伪造PIT。最新视图与历史视图区分；实验锁定manifest、数据源选择规则和版本。历史成分、行业、规则、复权因子和合约映射也按时点有效性管理。原始价与复权/连续合约视图分离；回测执行使用可成交的实际合约/价格。

### 5.4 提交与恢复协议
1. 创建job及幂等键；下载或计算输出到staging。
2. 校验字段、范围、权限、校验值和质量；失败隔离，不发布。
3. 同文件系统写入不可变目标文件，保证文件持久化后才允许元数据提交；目标文件名含版本或内容hash。
4. SQLite短事务发布完整manifest及版本引用，同时记录任务提交事件/状态；读者只读已提交manifest，不扫描任意目录。
5. 崩溃恢复识别未提交孤儿文件、缺失文件和未完成任务；孤儿清理在确认无引用且宽限期后执行。跨文件与SQLite并无天然原子事务，需故障注入验证上述协议。
6. 备份锁定一致的manifest及SQLite备份快照；记录文件hash、版本、授权与恢复说明；在独立目录恢复测试后方视为有效备份。

## 6. API及事件契约（草案）
REST版本前缀 /api/v1；请求身份及权限，request_id、schema_version、分页、超时、标准错误。列表有上限；大量数据使用Arrow/Parquet导出或后台任务，不通过巨大JSON。例：GET instruments、GET bars、GET fundamentals?as_of=、POST indicator-runs、POST screen-runs、POST backtest-runs、GET jobs/{id}、POST jobs/{id}/cancel、GET experiments/{id}。仅说明资源边界，详细URL/参数在接口设计阶段冻结。
WebSocket事件有 topic、sequence、event_time、schema_version、payload；断线重连先拉快照再按序补事件，无法补齐时强制重新同步。行情展示合并更新与原始采集解耦，不因UI刷新丢弃持久化所需数据。交易订单事件不使用行情丢弃策略。
本地Web默认loopback绑定、校验Host和Origin、认证会话、CSRF防护、限制CORS及外部网络访问；桌面WebView不自动授予宿主文件/命令权限。凭证存OS安全存储或受限加密配置，不进入URL/日志。局域网及互联网访问另行安全设计。

## 7. 指标、回测与研究资产
统一公式定义包含语言、语义版本、输入字段、时间依赖、适用资产、参数、输出单位、缺失策略、验证状态、依赖版本。通达信/同花顺解析成受限IR；不支持的函数显式报错；禁止直接eval。Python通过受限SDK访问数据快照；不将虚拟环境当安全边界。循环依赖检测、未来函数检查和因果性测试；静态检查无法保证任意Python无未来泄漏，需访问时点限制与动态测试。批量和逐点计算共享口径，差异必须记录。
回测两引擎：向量化用于快速研究，事件驱动用于正式交易规则模拟；统一规则、成本、资金记账、绩效模块。向量引擎不支持复杂规则时拒绝或标为近似。订单状态、成交、资金、持仓分别记录；禁止复权价直接模拟成交。历史事件、标的池和市场规则锁定时点。实验保存数据manifest、代码/公式/规则版本、参数、随机种子、运行环境、输入时间范围及结果hash；不能复现时明确原因。研究输出不会自动变为正式交易指令。

## 8. 任务、资源与长期运行
任务状态：queued → running → succeeded/failed/cancelled；可恢复任务增加pausing/paused/recovering。任务定义与run/attempt分离；持久化lease、heartbeat、checkpoint、幂等键；有限重试、指数退避、依赖失败传播；不可恢复任务显示失败。任务暂停只适用于支持checkpoint的工作；取消时不承诺撤销已提交副作用。进程崩溃后重启核对任务及提交manifest，不盲目重复写入。错过定时任务按补偿策略（跳过/合并/补跑）执行；设备关机期间不能监控，恢复后报告缺口。
16GB参考配置：初始只允许1个重型研究任务、有限采集并发；DuckDB/Polars线程及内存预算独立配置；为系统、UI、缓存保留余量。资源压力触发降级、暂停低优先级任务；不能将资源预算当实际硬件硬限制。远程/本地AI模型不与重型回测默认同时运行。实际内存、耗时、I/O用基准测试确认。

## 9. 安全边界及交易
身份与能力权限区分本人、服务、脚本、插件、AI、交易执行器。禁止普通脚本访问交易凭证或任意核心写入接口。可信脚本与不可信脚本不同执行配置；macOS/Windows/Linux分别验证OS级沙箱、文件网络限制和进程终止能力；失败则禁用不可信脚本功能。AI只使用授权查询工具，外部资料视为不可信输入，模型路由不得绕过数据许可及敏感外发约束，候选结果审阅后保存。账户流水和凭证独立保护，日志脱敏，备份加密和恢复测试。
真实交易功能默认关闭，不在MVP/P0实现真实委托。P1模拟环境，P2人工实盘及后续独立授权自动交易，须对具体市场和接口进行合规核验。订单状态未知须主动查询，不能盲目重试；紧急停止只保证停止新的自动指令，并提示未完成订单，不能保证撤销或平仓。

## 10. 平台矩阵与验收
|平台|MVP候选|P0已确认范围|后续|
|---|---|---|---|
|macOS Apple Silicon|参考实现及验收|完整首期能力|多屏增强|
|Windows x86-64|API/UI/安装运行原型|正式桌面|多屏增强|
|Web|本地浏览器核心链路|本地核心功能|安全远程|
|Linux x86-64服务端|后台运行原型|正式兼容验收|独立服务器|
|Linux ARM64/桌面|不要求MVP|后续建议|P1|
Web桌面差异（多窗口、OS通知、文件选择等）通过能力矩阵明确，核心计算结果一致。
性能初始目标：冷启动≤5s、已加载页面≤300ms、标的搜索≤200ms、操作反馈≤100ms、万级基础排序≤1s、单标的基础日线查询≤200ms、图表目标60fps、72h连续运行测试。需明确P95/缓存/数据规模/硬件/并发，尚非测试承诺。

## 11. 技术验证关卡（不开发完整业务）
| PoC | 目标及通过条件 |
|---|---|
| POC-01 | macOS桌面、Windows桌面、Web、Linux服务端最小运行、API连通及打包；无未处理平台阻断 |
| POC-02 | 两个数据来源候选，核查许可、费用、可用历史、时点及故障；至少一个可合法满足MVP数据需求 |
| POC-03 | 代表性日线/分钟/财务数据导入、并发查询、备份恢复、故障注入；manifest不引用未提交数据 |
| POC-04 | 万级行情表、图表缩放、键盘和多窗口；记录P95、内存、CPU及实际刷新频率 |
| POC-05 | 公式代表函数与黄金样本；跨语言差异报告，不支持语法显式失败 |
| POC-06 | 小型日线手算回测及PIT修订样本；费用、持仓、净值可核对，未来数据不可见 |
| POC-07 | 任务重启、取消、异常恢复、资源压力；无重复提交、前台可操作 |
| POC-08 | 本地API越权、脚本隔离、凭证、AI外发及导入异常；不可信代码隔离失败则禁止启用 |
| POC-09 | 升级及回退、备份恢复、跨平台数据迁移；实际恢复结果可核对 |

## 12. 仓库布局候选
```
AGENTS.md
apps/web/            # 共用前端
apps/desktop/        # 桌面壳及平台适配
backend/src/pfrt/     # 按领域模块组织
backend/tests/       # 单元、集成、金融黄金样本
packages/contracts/  # API/事件/数据契约
research_sdk/        # 只读查询及研究工具
fixtures/            # 合成/获授权测试数据
scripts/             # 工程及迁移工具
docs/requirements/
docs/architecture/ADR/
docs/quality/
```
禁止把真实个人资产、API密钥、大体量金融数据或第三方受限资料提交到Git。数据目录独立于安装和源代码。开发先做PoC，再决定ADR状态；正式编码任务须有需求ID和验收证据。此处未创建业务代码。
