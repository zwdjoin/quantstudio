# 综合工作台视觉对照记录

**对照基准：** `docs/ui/references/dashboard.png`（1672×941，用户正式高保真图）

**实现：** DashboardView、全局样式与 React 页面入口
**浏览器：** 系统 Google Chrome，Playwright headless；页面真实加载 Vite 应用。截图分别为 1920×1080、1440×900 深/浅主题，见 `dashboard-final-*.png`。

| 区域 | 原型表现 | 当前实现 | 评审结论 |
|---|---|---|---|
| 顶栏/主导航 | 品牌、宽搜索、市场与任务状态、9项图标文字导航、左侧约12% | 既有顶栏与7项文字业务导航仍置于顶部 | 明显偏差；后续要重构为左侧导航并保留业务入口 |
| 工作区标签 | 市场总览/我的关注/研究动态/任务中心 | 四个页签外观，暂只有工作台路由接入 | 样式对应，页签功能待做 |
| 指数快照 | 5卡横排 | 5卡横排 | 结构对应；数字明确是设计演示占位，不代表行情 |
| 涨跌/走势/任务 | 同行三栏 | 同行三栏 | 区域对应；小视口仍需逐像素视觉修复 |
| 自选/热力图/告警 | 同行三栏、紧凑表格 | 同行三栏，8行表格、12格热力图、4条告警 | 结构对应；表格字级和行距需校准 |
| 要闻/研究速览 | 下方双栏 | 下方双栏 | 结构对应；内容为占位，不伪装真实研究结果 |
| 状态条 | 底部数据/服务/资源状态 | 全局状态条加 Dashboard 数据说明 | 数据边界明确，布局需统一 |
| 色彩/字体 | 深海军蓝、细蓝灰边框、紧凑层级 | 深色面板、细边框、蓝色选中态，支持浅色 | 大方向一致，逐色/字体精确匹配仍待校准 |

视口检查：1920×1080 下 Dashboard 可视高度 957px，各区行高约 76/276/314px；1440×900 下可视高度 777px，各区约 76/212/241px。均无页面纵向溢出。参考图原始比例保留，未拉伸。

**验收：未通过。** 工作台主体区域顺序与关系已实现，真实浏览器测试通过；左侧主导航、品牌和顶栏结构存在明显差异，须修复后重新并列评审。实现截图仅证明真实运行，不代表最终视觉还原。

## Dashboard v0.1 迭代复核

已增加左侧 9 项主导航、品牌/全局搜索/本地状态顶栏，Dashboard 网格贴合右侧主工作区，不改变既有目录、行情接口和研究组件代码。复核截图见 `dashboard-v4-dark-1920x1080.png`、`dashboard-v4-light-1920x1080.png`、`dashboard-v4-dark-1440x900.png`、`dashboard-v4-light-1440x900.png`。

Playwright 实测左导航尺寸为 188px，工作区在 1920×1080 中为 1732×994，在 1440×900 中为 1252×814；页面总 scrollHeight 分别等于视口高度，无纵向页面溢出。深浅主题均由实际 UI 切换后截图。Dashboard 区域顺序和宽度分配接近设计图；但导航原型仅约 12%（约 200px/1672），当前 188px/1920≈9.8%；与原型相比顶栏仍缺少日期/任务计数等状态细节，字号和卡片内边距需视觉微调。Dashboard 仍未判定通过，下一轮检查 1440 下表格密度、研究任务信息裁切和浅色对比度，并完成属性/Dock 当前业务联动。

## 第二轮修复（当前）

- 左侧主导航扩至响应式 `clamp(190px, 12vw, 224px)`：1920 实测 224px（11.7%），1440 实测 190px（13.2%），贴近参考图约 12%。
- 顶栏改为 QuantStudio 品牌、全局搜索框、合成演示标识、本地模式、主题和工作区保存操作；主导航移至左侧并列出 9 个业务入口。顶栏高度调为 60px。
- 调整工作台 tab 高度、主体边距/卡片间距、指数卡和表格行高，重新设置浅色面板/文字/表头对比。
- 新截图：`dashboard-round2-dark-1920x1080.png`、`dashboard-round2-light-1920x1080.png`、`dashboard-round2-dark-1440x900.png`、`dashboard-round2-light-1440x900.png`。真实 Chrome 实测左导航和工作区区域位置正确，页面总高度分别保持 1080/900，无纵向文档溢出。
- 验收仍为**未通过**：当前顶栏全局搜索是聚焦原证券搜索的命令入口，但 Dashboard 没有证券列表输入框，需补可用的全局搜索/导航弹层；通知/任务/运行数字仍缺；左栏部分导航明确进入未实现占位；工作台业务卡片行情/任务/热力内容仍是明确演示样本。属性栏、底部面板仍未承载真实 Dashboard 对象/任务状态。上述项目完成并再次截图复核后再判定通过。

## Data Integrity 验收复核（2026-12-22）

### 已通过
- `DashboardView` 中写死的指数值/曲线、市场涨跌柱、个股报价列表、行业涨跌热力、研究任务、策略告警、新闻及研究速览内容已移除。对应区域保留原型网格，显示统一状态组件和明确“尚未接入/暂无数据”。
- 新增 `DataStatus` 七态：available、empty、unavailable、loading、error、stale、unknown；使用文字标签、图标及元信息，颜色不是唯一信号。深浅主题由共享 CSS 变量规则覆盖。
- Dashboard 数据真实性 Playwright 检查确认无旧示例数字、任务题目和新闻文字；unavailable/empty 区分可见。导航/主题持久化测试通过。
- 真实 Chrome 截图：`dashboard-integrity-dark-1920x1080.png`、`dashboard-integrity-light-1920x1080.png`、`dashboard-integrity-dark-1440x900.png`、`dashboard-integrity-light-1440x900.png`。四种状态下无页面总高度溢出，左导航 224px/190px，Dashboard 1696×997/1250×817。
- `npm run build --prefix apps/web`、`workspace_shell_test.mjs`、`data_status_browser_test.mjs` 和 `git diff --check` 均通过。

### 未通过/未验证
- 真实证券搜索结果未验收：前端使用已有目录表格过滤 state 并切换行情入口，但该浏览器测试运行环境没有已连接业务后端/目录数据，测试仅验证输入后的页面路由，不等价于真实结果搜索。实际可命中证券、无结果和服务失败状态需在后台可用时再测。
- 自选、行情、指标、基本面、研究与数据导入页面的后端端到端链路未在本轮重新回归；现有接口调用代码保留。
- DataStatus 七种状态的独立交互用例未逐态覆盖；当前 Dashboard 集成覆盖 empty/unavailable，连接状态使用 loading/error/unknown 分支。
- 原型对照的区域布局仍在，但多个区域为空；视觉品质已截屏，正式视觉验收仍需后续人工并列评审。

### 环境

Node 26.4.0 arm64 的 `/opt/homebrew/opt/llhttp` 链接误指向 9.5.0；精确 9.4.2 已存在 Cellar。恢复 opt 链接指向 9.4.2 后，Node 26、npm 11.17.0、Rollup 原生模块恢复可运行。未改 Node/Vite/Rollup/package lock 版本，未删除 node_modules 或研发文件。

## Dashboard 最终验收检查（2026-12-22）

### 通过
- Node 26.4.0 arm64 恢复：Homebrew `opt/llhttp` 链接回指已安装的 9.4.2；npm 11.17.0、Rollup native module 正常。未变更 Node/前端依赖版本。
- `npm run build --prefix apps/web`、`workspace_shell_test.mjs`、`data_status_browser_test.mjs`、`git diff --check` 通过。
- Python 3.11 使用项目精确依赖；`backend.tests.market.test_api` 14 项通过，其中 `/api/v1/master?on=...&search=...` 支持代码/名称子串过滤。该测试数据为合成 fixture。
- DataStatus 有七种声明态，Dashboard 中 empty/unavailable 可见；前端旧写死行情/任务/新闻/热力/告警示例不存在。四种视口主题截图已记录在 `dashboard-integrity-*.png`。

### 未通过/阻塞
- P0 真实 UI 搜索未验收：本地业务后台 127.0.0.1:8785 未运行；证券目录搜索结果/多结果/无结果/失败没有真实 UI 联调证据。当前测试仅校验前端提交后切换行情入口，不等同真实搜索。
- 搜索契约测试通过不替代真实后端联调；项目目录和 bars/facts 仍标记 synthetic/project-test-only。
- `import_http_browser_test.mjs` 使用 Python 3.11 后仍在等待 `/session` 导入响应处超时；`research_workbench_http_test.mjs` 用例仍按旧导航 label `标的池/筛选` 查找，当前左侧导航使用研究中心，回归未走完。
- 自选、bars、指标、基本面、筛选/策略、数据导入 HTTP 回归未整体通过；视觉截图尚无正式并列评审结论。故 Dashboard 四类验收（数据真实性/交互/视觉/业务回归）不整体通过，不进入行情工作区。

## 运行环境与视觉评审准备补充（2026-12-22）

- 本机当前 shell 未设置 `PFRT_NATIVE_TOKEN` 或 `PFRT_WEB_ENROLLMENT`；只检查变量是否存在，未读取/输出凭证明文。项目工作树检索未找到可用本地 service env/config 文件。
- 找到的 `round4/runs/M04-*` data 目录是 2026-11-27 的历史验证数据，不是经确认的当前授权运行数据根目录；未将其用于真实服务启动或当前市场验收。
- 8785 当前不可连接，因此未检查真实服务健康状态、当前主数据版本或执行真实证券浏览器搜索。真实搜索、导入/研究联调仍为外部授权/数据阻塞。
- 视觉准备：正式参考 `docs/ui/references/dashboard.png` 与四张当前真实 Chrome 运行截图均已保留；本轮未再次声明视觉通过。空状态/主题/桌面尺寸运行截图可供并列复核，正式人工视觉差异评审仍待完成。

## Prototype V1 DEMO 适配层复核（当前）

### 实现与交互
- 新增集中式 `apps/web/src/services/prototype.ts`，由默认 `mockPrototypeAdapter` 提供证券目录、市场概览、自选读写、K 线和 Dashboard 活动；页面不直接持有散落 fixture。接口留有 API Adapter seam，真实 API adapter 尚未实现。
- Dashboard 的指数卡、涨跌分布、分时走势、研究任务、自选、行业热力、策略提醒、新闻和研究速览均从该适配器读取，页面明确显示 `SYNTHETIC / DEMO`。任务可切换完成态，通知可展开，自选变化持久化到本机 localStorage。
- 搜索支持代码/名称/市场匹配、无结果提示和结果选择。选择证券后上下文进入 DEMO 行情页；该页面加载合成 K 线和成交量，日/周/月周期切换，MA/EMA/关闭切换，支持自选增删和研究池演示动作。
- Dashboard 与 DEMO 行情路径不启动后端连接/轮询；其他原业务页面保留现有 API 行为。因此这轮只证明 Dashboard/DEMO 行情的后端独立运行，不声称所有模块已迁移到 Prototype Adapter。

### 真实浏览器证据
- Google Chrome + Playwright 截图：`prototype-v1-dashboard-dark-1920x1080.png`、`prototype-v1-dashboard-light-1920x1080.png`、`prototype-v1-dashboard-dark-1440x900.png`、`prototype-v1-dashboard-light-1440x900.png`、`prototype-v1-market-demo-dark-1920x1080.png`。
- Playwright 覆盖：DEMO 数据出现、证券代码/名称搜索、无结果、结果进入证券上下文、切换周 K、EMA 设置、自选、通知、浅色持久化；无浏览器 pageerror。

### 视觉差异与结论
- 对照唯一基准 `docs/ui/references/dashboard.png`：左侧约 12% 导航、5 张指数快照、涨跌/走势/任务三栏、自选/热力/告警三栏、底部资讯/研究双栏关系均保留。当前内容有明确 DEMO 标记，非真实金融数据。
- 仍有可见差异：顶栏缺原图日期、市场时钟、任务/运行计数和窗口动作；涨跌分布目前是汇总数与比例条，不含原图分桶柱/市场切换；自选表仅显示当前收藏行，未达到原型的完整紧凑行数；通知入口在告警卡中而非顶栏铃铛；Dashboard 信息密度、字号细节和 1440 下阅读层次仍需再校准。
- DEMO 行情图已有真实 Lightweight Charts K 线、成交量及指标线，但与正式 market-analysis 参考图的证券列表、多指标子图、右侧财务信息和底部研究记录布局仍不一致，属于下一步还原工作。
- **Dashboard Prototype 视觉验收未通过；交互原型验收本轮通过；数据真实性（演示来源清晰）本轮通过；真实 API Integration 和 Product 验收未进行。** 后端可用性不构成本轮 UI 原型阻塞。

### 实际验证
- `npm run build --prefix apps/web`：通过（TypeScript + Vite）；Rollup 仍报告应用 chunk 超过 500 kB 的提示。
- `node apps/web/tests/workspace_shell_test.mjs`：通过。
- `node apps/web/tests/data_status_browser_test.mjs`：通过（脚本路径保留，断言已改为原型交互）。
- `node apps/web/tests/prototype_screenshots.mjs`：通过，生成以上真实 Chrome 图。
- `git diff --check`：通过。视觉截图为运行证据，不等同于原型还原通过。

## 原型后续模块接入（同轮追加）

- 研究中心已使用统一 DEMO adapter 完成条件编辑/执行、结果排序、筛选配置本地保存与恢复、研究池管理及结果跳转行情。策略实验室已完成策略目录、代码区编辑、参数修改、模拟进度、实验历史、收益/回撤摘要和成交记录。所有结果标注 DEMO，模拟结果未调用金融回测服务。
- Playwright 的 `data_status_browser_test.mjs` 进一步覆盖研究筛选、配置保存、研究池、行情跳转和策略模拟完成态；`prototype_screenshots.mjs` 追加研究与策略真实运行截图。
- 运行截图：`prototype-v1-research-demo-dark-1920x1080.png`、`prototype-v1-strategy-demo-dark-1920x1080.png`。策略页面当前结果区在 1080 高度可滚动，视觉结构与 `strategy-lab.png` 仍有较大差异；这些截图只记录原型工作进度，不是视觉通过证据。
- 研究与策略未取代现有后端 API 组件代码；路由切换为独立前端 DEMO 页面，原有后端组件仍留在代码中。尚待 QC/数据导入 mock 流程、统一多标签/属性栏/dock联动和完整逐图验收。
- 最新截图脚本已对 Dashboard、DEMO 行情、研究、策略各页面检查 1920×1080 深/浅及 1440×900 深/浅：Dashboard/行情/研究/策略各保存四张主题尺寸截图，策略页面额外在 1920×1080 截取完成态结果。Playwright 检查页面根高度不超过视口。文件前缀为 `prototype-v1-dashboard-*`、`prototype-v1-market-demo-*`、`prototype-v1-research-demo-*`、`prototype-v1-strategy-demo-*`。
- 对 `market-analysis.png` 和 `strategy-lab.png` 的当前并列人工目视评审：行情实现缺原型要求的证券列表、右侧完整信息区、多个技术指标子图及公告/研究表格；策略实现缺完整资源树层级、规则卡、右侧参数配置形态和多区实验结果。二者均仍未视觉验收通过。研究视图还未有正式原型图基准。
- 新增的 Dashboard 数据状态路径复用 `DataStatus` 显示 loading/error/empty；本轮并未逐一验证七种状态，仍须补独立的七态组件测试。

### DataStatus 七态测试复核追加

之前“七态未独立验证”的记录是该时点的真实状态，保留不覆盖。随后新增 `data_status_component_browser_test.mjs` 和 Vite 组件测试 harness；真实 Chrome 已逐态检查 available、empty、unavailable、loading、error、stale、unknown 的状态文字、说明、来源/更新时间/版本/质量元数据及图标，执行 error 重试，并切到浅色主题确认渲染。结果通过。

### QC 与数据中心 Demo 浏览器复核

- QC 模拟运行、进度、检查列表、单项失败详情、模拟证据及历史记录完成；数据中心完成浏览器内 CSV 预览、模拟导入进度、DEMO 版本和数据质量列表。文件只在浏览器本地读取，不上传。模拟流程不代表真实服务、正式验证或数据发布。
- 真实 Chrome/Playwright 截图扩展到 `prototype-v1-qc-demo-*` 与 `prototype-v1-data-demo-*`，两页面均覆盖 1920×1080、1440×900 深浅主题。交互测试在 `data_status_browser_test.mjs`。
- 页面还没有逐区达到任何正式原型图标准，且 QC/数据中心暂时没有本轮用户指定的独立正式设计图；截图仅作真实运行和布局记录。整体 Prototype V1.0 仍未验收。
