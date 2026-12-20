# 实施路线（建议）
M0：PoC验证数据源、跨平台、数据库、公式、资源及权限。M1：MVP完整研究闭环。P0：国内多资产基础行情/财务/筛选、分钟数据、Notebook、基础因子与两种回测、个人资产及知识库、基础AI查询、任务与预警；正式支持macOS、Windows、Web本地、Linux服务端。P1：港美股及其他优先海外、高级因子/风险、分钟及多资产回测、模拟交易、AI持续研究及授权公式自动收集、多模型路由、独立服务器及多屏。P2：其他全球市场、高频、实盘及受控自动交易、第三方插件、移动端、安全远程及多节点。各阶段安全约束随功能上线；不允许将安全检查延期。

建议迭代顺序：PoC → 工程基础 → 数据 → 行情 → 指标 → 基本面 → 筛选跟踪 → 回测 → 知识及资产 → 国内多资产及跨平台P0 → 自动化与AI → 模拟及高级研究 → 合规实盘。每次只交付可验收闭环。逐项阶段分配仍需复核；CSV采用初始启发式标签，不能用其统计值推断工期或承诺范围。


## 当前研发检查点（2026-12-20）

- **已实现且通过限定验证**：合成 schema v2 日线 JSON 本机预览及确认导入；不可变版本发布；同文件幂等重放；业务修订冲突、隔离批次、重复 JSON 字段、认证和大小边界拒绝；真实 HTTP 浏览器完成选择→预览→确认→发布→行情图表/表格→API 与 Web 重启后查询。M1.2 market 25 项（含已绑定测试定义）、financial/data 51 项、Web review build、mock API 浏览器检查均通过。证据：`recovery/m12/docs/quality/m12-runs/M12-IMPORT-20261220T023259Z/`。范围仅是已授权合成样本与 M1.2 schema v2。
- **已恢复、待正式集成**：`feature/m12-engineering-recovery`（`fd5c384`）已在远程；原始 Git 历史及治理快照未恢复，恢复包不是正式接受。
- **独立集成候选**：`integration/mvp-research-baseline` 从 `main` 独立建立并合入 M1.2 合成研究候选；根目录现在有 `apps/web`、`backend`、`packages/contracts`、`fixtures/financial_golden` 及根级 CI。`recovery/m12/` 保持原恢复快照。根目录候选在当前工作树通过 29 项 market（必要定义/断言绑定通过）、51 项 financial/Center、Web review build、mock preview browser 与真实 HTTP Chromium 导入/版本/PIT/指标/基本面/重启联调。待本次提交和远程 CI 状态核实；PR #9 仍独立开放草稿。只支持 M1.2 schema v2 的授权合成子集；完整历史门禁、正式数据接受及正式需求验收未通过。
- **独立产品成果**：B 组 `5111676` 仍在远程 continuation 分支；其 M11 legacy CLI schema 与 M1.2 schema v2 不兼容，本增量复用了安全预览行为，没有复制 M11 schema。
- **环境阻塞**：Rust/Tauri 构建及 macOS 原生人工验收尚未完成；需要具备 Rust/Tauri 依赖的目标构建环境，以及 macOS 设备和人工操作记录。
- **数据授权阻塞**：真实行情/财务供应商授权及数据集接受状态未恢复。需提供可留档的授权依据、允许用途/范围和确认的数据样本；合成测试不能替代。
- **历史治理阻塞**：恢复原始 Git commit、分支/保护规则快照和历史质量门禁的原始记录；需要来源仓库或可验证备份。历史保护检查与正式验收保持未通过/未完成。
- **本次实现边界**：仅接受原文件标明的 synthetic 来源、project-test-only 许可及 schema v2 日线；预览只读，用户再次确认后才调用既有 Center 事务发布。API 进程内串行化单写者；服务按单 worker 本机运行。导入质量、版本与来源展示已通过真实 HTTP 浏览器路径。没有接入真实供应商，也没有扩大数据写入授权。
- **已实现且通过限定验证的后续增量**：`TASK-DATA-0074` 已增加合成 schema v2 版本目录与明确版本行情查询；工作台可切换版本，旧版本保留旧修订且不会改变活动版本。目录只返回授权合成版本，API 拒绝任意 ID 指向的受限来源版本。真实 HTTP 浏览器也验证切回旧版本、查询新版本并在重启后回到最新活动版本。证据：`recovery/m12/docs/quality/m12-runs/M12-VERSIONS-20261220T025027Z/`。
- **已实现且通过限定验证的指标增量**：`TASK-IND-0015` 复用了 PR #7 `3ab2c1b` 的 m04.2 受限 AST/因果计算核心，在 M1.2 API 按选定不可变版本及 PIT as-of bars 计算；工作台公式表及图表叠加共用该 API。当前图表可配置 MA/EMA，整数周期限于 2–200；图例展示公式和有效点数，未形成完整窗口时明确显示状态。raw/adjusted 与锚点随图表请求保持一致。证据：`recovery/m12/docs/quality/m12-runs/M12-INDICATORS-20261220T031517Z/`。结果仍为 binary64 近似；未来函数名单不完整。
- **已实现且通过限定验证的基本面增量**：`TASK-FUND-0010` 复用 Center facts PIT 查询，在工作台按标的、明确不可变版本和 as-of 返回合成事实，并显示报告期、报表/合并范围、值及单位、披露/可用时间和修订；历史版本可查，未授权版本拒绝。证据：`recovery/m12/docs/quality/m12-runs/M12-FUNDAMENTALS-20261220T032814Z/`。样本只有合成内容，完整财报来源覆盖及正式接受未完成。
- **当前可继续推进**：TASK-IO-0003 的合成 schema v2 数据流已在根目录候选中完成集成验证；完整 JSON 需求、其他文件格式、授权及正式验收未完成。本轮继续补强 `TASK-IO-0011` 的提交后丢响应重试证据，并验证 `TASK-SCREEN-0002` 的合成固定自选列表及研究口径经重启恢复。`TASK-SCREEN-0002` 自选视图切换曾导致表格重复重置并在 Chromium 超时；通过稳定 memo 化视图数据后，真实点击、固定列表展示和 API/Web 重启恢复均已通过限定合成验证。下一项评估 `TASK-SCREEN-0001` 全市场标的池；其验收模板仍为占位且真实标的覆盖受授权限制，先补复核后的范围/可复现参考设计。不引入真实数据。原生签名验收、真实数据授权和正式接受另行阻塞。

### 2026-12-20 滚动计划更新

当前实现分支为 `feature/mvp-pool-formula-screening`，基于 `integration/mvp-research-baseline` 已验证候选。`TASK-SCREEN-0001` 现按数据集版本、证券有效日期、有效别名和授权覆盖范围执行；只对 synthetic schema v2/project-test-only 子集负责。公式定义、指标结果、筛选条件分别管理；结果不缓存，条件显式绑定数据版本/PIT/价格口径。筛选有限覆盖 close、MA(3) 和归一到 CNY 的 consolidated income revenue 数值条件及单层 AND/OR，缺失/窗口不足不匹配。原 M1.2 锁定 market 29 项与定义绑定、独立研究 API 2 项、financial/Center 51 项、Web build 和真实 HTTP 浏览器联调均有本地记录；PR #11 的首次远程 Run 13 因新研究测试被错误放入精确数量绑定套件而失败，测试现拆至独立目录并添加独立 CI 步骤。PR #11 当前远程 head `fb00b0e` 已推送，GitHub Actions Run 15 全部成功。

上述公式资产已在图表中按需复用，筛选结果可加入自选；close、固定 MA(3) 与 CNY 归一收入的有限筛选已有合成验证。下一增量优先实现研究运行快照与复现，再按依赖决定 Python 日线研究接口。回测账本、绩效分析继续作为路线图目标。未恢复的数据许可、正式接受、原始治理历史、Rust/Tauri 和 macOS 人工验收保持阻塞；这些不停止其他合成数据研发。


### 已完成阶段：研究运行快照

`feature/research-run-snapshots` 已实现 synthetic screening 快照和历史复现，固定不可变数据版本、PIT、价格口径、研究条件及结果；复现追加新记录，不覆盖历史。PR #12 head `d99f569a34663b54bb7df57674985e7e8c7c2c65` 的 GitHub Actions Run 18 已成功。PR 仍是依赖 PR #11 的草稿，未合并。

### 2026-12-20 滚动进展：Python 数据接口与回测前置

`TASK-RESEARCH-0004` 已有严格 loopback、本机认证、只读、固定版本/PIT 的 Python 查询客户端限定子集。它不执行用户脚本，也未建立 Python 隔离执行环境；结果仅在合成 schema v2/project-test-only 上验证。8 项研究/API 测试、M1.2 29 项、financial/Center 51 项、Web 构建与真实 HTTP/Chromium 联调均通过，证据保存在 `docs/quality/python-client/PYCLIENT-20261220T054429Z/`。正式 REQ 验收仍未完成。

当前继续实现 `TASK-BACKTEST-0001` 的单标的合成日线子集，先验证信号时间、下一条开盘成交、固定费用、缺失/停牌状态及独立权益参考，再滚动到 `TASK-BACKTEST-0010` 更完整的日线能力。Python 查询客户端不提供脚本执行权限；未验证 OS 隔离前不运行不可信代码。真实行情授权、完整历史门禁、正式数据接受及 macOS/Tauri 验收保持阻塞。


### 2026-12-20 滚动进度：单标的日线回测

在 Python 只读查询客户端后，新增 `TASK-BACKTEST-0001` 的受限实现：策略表达式使用既有因果公式解释器；关闭信号只允许下一条观测且由 manifest 日历覆盖的交易日 raw open 成交。账本用 Decimal、固定股数及单笔固定费用；结果 append-only 并可按原 immutable version/PIT 复现。未实现的手续费、滑点及公司行动模型明确暴露，并对数据覆盖缺口和含公司行动区间拒绝运行。使用合成合约样本的独立 reference 验证，不是正式市场规则或产品验收。详细结果及待续限制见 `docs/PROJECT_STATUS.md` 与 `docs/quality/daily-backtest/DAILY-BT-20261220T060749Z/`。


### 2026-12-20 主线集成与后续滚动计划

`main` 作为持续稳定集成主线使用。当前统一候选 `feature/daily-backtest-synthetic-slice` 覆盖 PR #10–#14 的累计根目录运行树，PR #14 已是目标 `main` 的 ready-for-review 整合 PR；PR #10–#13 作为可追溯的依赖历史保留到统一候选实际合入后，再收敛为 superseded。PR #7 的旧 `round4/` 分支实现与根运行时的 m04.2 指标/未来函数测试存在功能重叠；不把两套运行实现拼接。

当前 PR #14 head `2ff18d540c3a6bea20e5215963064d137115a19b` 已在目标 main 的 PR 上由 GitHub Actions Run 26 通过完整 CI（19 个步骤全部成功）。受保护 main 的公开规则摘要未列必需 status contexts，完整保护配置因 GitHub 集成读取权限返回 403 而未知。任何规则不改动、不绕过。成功合并后继续在 main 建立滚动计划：

1. 完成 `TASK-BACKTEST-0010` 的限定日线规则/账本扩展，定义并验证成本、初始持仓、停牌和缺失值口径。
2. 增加从已持久化净值序列出发的基础绩效统计，先明确无风险利率、日历年化、空值和未知持仓规则。
3. 推进个人资产与交易记录、研究知识库与可追溯研究资料。
4. 补系统运行、备份/恢复、资源边界和可观测性。
5. 扩大 MVP 真实 HTTP 联调和用户操作闭环，再逐步补正式数据许可、Tauri 构建与 macOS 人工验收条件。

以上顺序不等于完成承诺；每项按现有 REQ/TASK/TC/AC 和依赖滚动选择。本次合成回测及 CI 不代表正式产品验收、真实数据接受或发布。
