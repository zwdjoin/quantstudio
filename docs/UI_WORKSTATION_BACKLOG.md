# QuantStudio UI Workstation V0.1 Backlog

基线：用户确认的 UI/UX 重设计任务（2026-12-21）；实现基线为 main `78930fde060d296498593bb8e8ff25af07c5929f`。UI只消费现有应用/API契约；合成样本必须显式标注，不启用真实交易。

| UI Task | 需求关联 | 阶段/状态 | 验收条件 |
|---|---|---|---|
| UI-TASK-001 | REQ-PRODUCT-0001, REQ-PRODUCT-0004, REQ-PRODUCT-0005 | V0.1 进行中 | 统一主窗口含顶栏、唯一一级导航、二级区、标签工作区、可调属性栏、底部面板和状态栏；现有行情与数据导入入口仍可达 |
| UI-TASK-002 | 用户确认：深浅主题/高密度桌面体验 | V0.1 进行中 | Token统一管理深浅主题、色彩、间距、边框和字体；切换持久化；红涨绿跌并提供切换 |
| UI-TASK-003 | REQ-PRODUCT-0004, REQ-PRODUCT-0005 | V0.1 待做 | 标签可打开/关闭/固定/恢复；工作区布局与偏好本地保存 |
| UI-TASK-004 | 用户确认：工作台与行情分析 | 阶段2 待做 | 真实API状态/失败/空数据明确；证券与数据版本上下文连续 |
| UI-TASK-005 | 用户确认：研究中心、策略实验室 | 阶段3 待做 | 条件/公式/运行调用现存契约；无契约能力清楚标记未实现 |
| UI-TASK-006 | 用户确认：QC验证中心、数据中心 | 阶段4 待做 | 模拟验证、真实执行、正式验收分态显示；数据导入和版本操作受权限/契约约束 |
| UI-TASK-007 | 用户确认：偏好、快捷键、整体验收 | 阶段5/7 待做 | 1920×1080、1440×900深浅主题截图；浏览器关键流程、回归及视觉复核记录 |

## V0.1验收

- 页面以紧凑桌面工作站呈现，单一业务一级导航，区域尺寸可拖动或收起。
- 现有市场、研究/数据入口不丢失；未接入能力显示“未实现”，演示/合成数据有醒目标识。
- 深浅主题可用，偏好刷新后恢复；无真实交易入口或执行操作。
- `npm run build --prefix apps/web` 通过；关键 UI 操作在浏览器实际运行并截图，记录布局问题与修复。

## V0.1 实施记录（2026-12-21）

- 接入 `apps/web/src/workspace/WorkspaceShell.tsx`，保留行情、自选/筛选、指标、基本面、策略研究、数据导入业务组件并放入统一工作区。导航和二级资源入口可切换；右侧属性区和底部 Dock 可收起，分隔条可拖动调整；主题/属性栏宽度/底部高度写入 localStorage。
- 主题切换支持深浅，并在刷新后恢复。桌面工作区采用响应式断点。
- 自动化：`npm run build --prefix apps/web` 通过；`node apps/web/tests/workspace_shell_test.mjs` 通过（导航、策略/数据入口、面板折叠恢复、主题切换和刷新）；真实 Chrome 截图保存于 `docs/ui/reviews/2026-12-21/`，含 1920×1080、1440×900 和主题版本。项目无 lint 脚本，`npm run lint --prefix apps/web` 返回 Missing script。
- 视觉验收状态：未通过/待评审。三张正式高保真原型图未找到，登记于 `docs/ui/references/README.md`；实现截图不能替代设计原图，故没有进行视觉符合声明。
- 尚未完成：正式原型逐区域并列评审；完整多标签开关/固定/恢复；业务上下文填充属性栏；原型图交付后按偏差表持续修复。V0.2先深化行情工作区，视觉基准依赖 REF-MARKET-01。

### Dashboard 视觉修复追加（2026-12-21）

已新增品牌/全局搜索和左侧 9 项主导航，并将 DashboardView 作为工作台路由。真实 Chrome 深浅主题截图覆盖 1920×1080、1440×900，Playwright 的 Dashboard/策略/数据导航及主题持久化检查通过；构建和 `git diff --check` 通过。Dashboard 视觉仍未验收通过：任务栏/研究内容目前有明确的设计占位，顶栏细节和密度仍需修复；原图主导航宽约12%，当前约9.8%，需继续复核。行情/策略逐图视觉深化、对象联动、Dock业务数据和完整标签恢复仍待做。

### Dashboard 第二轮（2026-12-22）

- 左侧导航宽度改为 `clamp(190px, 12vw, 224px)`；顶栏加入产品名、搜索、演示标识、本地模式和主题/保存控件；调整工作区垂直比例、间距、表格密度和浅色对比。
- 真实 Chrome 深浅两主题分别在 1920×1080、1440×900 截图；实测导航宽度 224px/190px、页面无纵向溢出。Playwright 导航及主题刷新测试通过，构建和 diff 检查通过。
- **视觉验收未通过**：全局搜索没有 dashboard 可操作目标，顶栏通知/任务计数未齐，Dashboard 内容仍有明确标记的设计占位，属性/Dock 未跟业务上下文联动；完成这些交互后需重新评审。

### Data Integrity 验收检查点（2026-12-22）

Dashboard 静态虚构数据已清除，统一 DataStatus 七态和来源/更新时间/版本/质量展示已加入。Chrome 四截图及构建、工作区导航/主题测试、数据真实性测试、diff 检查通过。真实目录搜索结果尚未通过端到端验证（无连接业务后端/证券目录），自选/行情/指标/基本面/研究/导入回归未重跑，DataStatus 七态未逐态测试。Dashboard 视觉截图已留档但仍待并列人工评审；上述项目关闭前不标记 Dashboard 整体验收通过，不推进行情工作区。

### Dashboard 最终验收追踪（2026-12-22）

构建、工作区基础浏览器测试、数据真实性浏览器检查、diff 检查及后端 `/api/v1/master` 合成夹具单测（14/14）通过。真实后台 UI 搜索阻塞：8785 无服务，且当前真实数据集未授权/非生产。导入 HTTP 回归超时，研究 HTTP 回归旧导航 locator 失配，业务回归未通过。截图已覆盖四种视口主题，仍缺正式并列人工视觉验收。Dashboard 整体验收保持未通过，行情工作区不启动，待修复服务联调和旧测试定位后继续。

### 外部服务核查追加（2026-12-22）

本机未设置 `PFRT_NATIVE_TOKEN`、`PFRT_WEB_ENROLLMENT`，工作树内未发现可用服务凭证配置；已发现的 round4 data 均为 2026-11-27 历史验证目录，未确认为当前授权运行数据根目录。没有启动服务或使用历史数据冒充真实市场环境。真实服务健康/主数据版本/搜索和 import/research UI 联调继续阻塞。当前已通过构建、数据真实性浏览器检查、workspace 基础测试、后端合成契约单测；四截图已备，正式视觉评审仍未通过。Dashboard 总验收保持未通过。

### Prototype V1 自主前端阶段记录

本轮路线按用户确认调整为前端默认 Mock Adapter；此前“真实后端/凭证阻塞 UI 原型”的表述仅适用于 API Integration 验收，不再作为 Prototype 验收前置条件。此前历史验证记录保留，不追溯覆盖。

| 子任务 | 状态 | 结果 / 证据 |
|---|---|---|
| PROTO-DATA-001 统一证券、行情、自选 DEMO Adapter | 已实现 | `apps/web/src/services/prototype.ts`；页面经 `mockPrototypeAdapter` 读取，统一 DEMO 数据集；API Adapter seam 有定义，尚无真实 API adapter |
| PROTO-DASH-001 Dashboard Mock 化 | 交互通过，视觉未通过 | 全部市场概览、任务、通知、新闻、热力与研究内容有 `SYNTHETIC / DEMO` 来源；搜索、空结果、证券选择、自选操作、任务态切换、通知弹层可操作 |
| PROTO-MARKET-001 DEMO 行情入口 | 基础交互通过，视觉待还原 | Lightweight Charts 合成 OHLCV；证券、K 线周期、MA/EMA 设置联动；布局还未达到 market-analysis.png |
| PROTO-TEST-001 浏览器闭环和截图 | 已通过 | `workspace_shell_test.mjs`、`data_status_browser_test.mjs`、`data_status_component_browser_test.mjs`、`prototype_screenshots.mjs`；Dashboard/行情/研究/策略/QC/数据六页各覆盖两分辨率与深浅主题 |
| PROTO-RESEARCH-001 研究中心 Prototype Service/View | 基础交互通过，视觉待评审 | 条件编辑、筛选、排序、配置保存/恢复、研究池保存、跳行情已接入研究适配器；当前为小型合成目录 |
| PROTO-STRATEGY-001 策略/回测模拟流程 | 基础交互通过，视觉待评审 | 策略目录、代码编辑、参数配置、模拟进度、结果/收益曲线/回撤/成交记录和实验历史已接入 DEMO service；不是正式回测计算 |
| PROTO-QC-DATA-001 QC 与数据导入 Demo 流程 | 基础交互通过，视觉待评审 | QC 模拟检查/进度/失败证据；本机 CSV 预览和模拟导入/版本/质量状态。API 组件仍保留；未连接真实服务 |

### 当前本轮环境和质量记录

- 主应用在 Dashboard 与 DEMO 行情路径不发起本地后台连接或轮询；进入仍保持原有 API 的其他模块会沿用原后端连接逻辑。
- Chrome 截图：`prototype-v1-dashboard-dark-1920x1080.png`、`prototype-v1-dashboard-light-1920x1080.png`、`prototype-v1-dashboard-dark-1440x900.png`、`prototype-v1-dashboard-light-1440x900.png`、`prototype-v1-market-demo-dark-1920x1080.png`、`prototype-v1-research-demo-dark-1920x1080.png`、`prototype-v1-strategy-demo-dark-1920x1080.png`。
- 截图脚本已补齐 Dashboard、行情、研究、策略四页面的 1920×1080 与 1440×900 深浅主题组合；每种状态实际使用 Chrome 页面截图，脚本断言 document 高度不溢出当前视口。结果区默认可在面板内部滚动，未扩大整页视口。
- `npm run build --prefix apps/web`、`node apps/web/tests/workspace_shell_test.mjs`、`node apps/web/tests/data_status_browser_test.mjs`、`node apps/web/tests/prototype_screenshots.mjs`、`git diff --check` 均通过。构建有 500 kB chunk size 提示；未调整依赖。
- 未改变需求/金融计算/后端业务接口；未提交、未推送、未合并。工作区仍包含此前已有未提交文件。
- Dashboard 的真实 API 联调不适用于本轮原型验收；API Integration Accepted、Product Accepted 均未验收。Dashboard/行情/研究/策略的视觉 Prototype Accepted 均未满足；下一步对照三张正式图逐区做视觉差异修复，再补 QC 和数据中心 DEMO 流程。
- DataStatus 当前用于演示数据 loading/error/empty 状态，但本轮没有为 available、unavailable、stale、unknown 等七态补齐独立组件测试；这是后续明确的验证项。

#### 最终验证追加

- 已新增 `apps/web/tests/data_status_component_browser_test.mjs` 与独立 Vite harness，真实 Chrome 逐一验证七态名称、说明、来源/更新时间/版本/质量元数据、错误态重试操作和浅色主题渲染。此项现在通过。
- 最新完整命令：`npm run build --prefix apps/web`、`node apps/web/tests/data_status_component_browser_test.mjs`、`node apps/web/tests/workspace_shell_test.mjs`、`node apps/web/tests/data_status_browser_test.mjs`、`node apps/web/tests/prototype_screenshots.mjs`、`git diff --check`，均通过。Vite chunk 大于 500 kB 的提示保留记录，未改依赖。

#### QC / Data Demo 阶段追加

- 新增 QC 模拟验证：任务可运行显示进度，支持检查项、明确的模拟失败详情、原始证据展开和验证记录。
- 新增数据中心模拟导入：可在浏览器本地读取 CSV 并预览，不上传；运行演示导入进度、创建 DEMO 版本并查看数据集/质量状态。
- 原研究筛选、策略回测、数据导入的 API 组件仍保留，可从 DEMO 页面“API 集成页面/API 回测页面”进入。API 页面是否可用仍取决于真实服务，不影响 DEMO 原型。
- `data_status_browser_test.mjs` 已扩展 QC 检查失败证据、CSV 本地预览/导入；`prototype_screenshots.mjs` 已覆盖 Dashboard、行情、研究、策略、QC、数据中心六页面，各有 1920×1080 与 1440×900 深浅主题截图。截图画布尺寸均由脚本生成并核验。
- DataStatus 七态的独立 Chrome 测试已通过，历史段落“未逐态验证”保留为旧时点记录，以本段和“最终验证追加”为最新状态。
- QC/数据页是模拟业务流程，不代表真实 QC 验收、数据版本发布或后端导入执行。页面还未和正式设计图逐区校准；Prototype V1.0 尚未验收。下一步继续处理多标签/属性栏/Dock实际联动、页面视觉差异和全流程响应式。

## Prototype V1.0 当前续研记录（2026-12-22）

### 已完成的增量

- `WorkspaceShell` 已承载实际业务路由，提供多标签切换/关闭/固定/恢复、属性栏开关和宽度调节、Dock 任务/日志/结果/消息筛选、Dock 高度调整；布局与主题写入 localStorage 并在刷新后恢复。
- 研究筛选/保存/研究池、策略模拟运行、QC 模拟验证和本地文件模拟导入向 Dock 发出统一活动事件。策略运行保存 DEMO 实验引用；QC 页面读取并显示关联实验及证券上下文。
- 行情页布局改为证券自选列表、K 线/成交量/指标主图、右侧证券摘要和底部研究记录。列表切换证券使用同一 `mockPrototypeAdapter` 目录与行情服务。
- 修复策略实验室编辑区的全局 `main` 样式冲突，收益/回撤和成交区在桌面分辨率可见；截图脚本现包含策略结果裁切断言。
- 截图脚本通过真实 Chrome 重生成 Dashboard、行情、研究、策略、QC、数据中心六页，覆盖 1920×1080、1440×900、深浅主题，共 24 张，文件在 `docs/ui/reviews/2026-12-21/prototype-v1-*.png`。截图运行断言无页面垂直溢出，策略结果区两分辨率均可见。

### 验收状态

- 工程：`npm run build --prefix apps/web` 通过，TypeScript 检查包含在 build 中；Vite 有既存的大 chunk (>500 kB) 提示。`git diff --check` 待本轮最终复核。
- 交互：`workspace_shell_test.mjs` 覆盖导航、标签固定/关闭/恢复、右栏开关/宽度、Dock 开关/高度、深浅主题刷新恢复。`data_status_browser_test.mjs` 覆盖搜索→行情、周期和指标、自选、研究筛选/保存/研究池、证券上下文进入策略、回测任务/结果进入 Dock、QC 关联实验、模拟导入。
- 数据边界：上述演示行情、任务、实验、验证和导入均标为 `SYNTHETIC / DEMO`，不代表真实行情、真实执行或正式验收。
- 视觉：核心区域比例得到修正，但 Dashboard 与 `dashboard.png` 仍有差异；market 与 `market-analysis.png` 仍缺多指标独立子图和更完整的右侧财务/底部公告研究表格；strategy 与 `strategy-lab.png` 仍缺信号卡、多指标/回撤子图和参考图中的分层参数区。三个核心页面均**未通过正式视觉验收**。逐区域复核见 `docs/ui/reviews/2026-12-21/PROTOTYPE_V1_REVIEW.md`。
- API Integration Accepted、Product Accepted 均未进行；本轮不依赖后端。

### 仍待完成

1. 继续对照正式图细化 Dashboard 的涨跌分桶、顶栏状态区和自选表密度。
2. 行情图增加明确分区的成交量与指标子图、完整财务/公告/研究下方面板，并继续评审截图。
3. 策略页补充信号/风控卡及独立回撤视图，完善参数区与实验历史视觉层级。
4. 检查浏览器控制台、跨页面证券/研究配置上下文持久化，以及全部相关回归；完成后再评 UI Prototype V1.0。


## 三大页面视觉收敛（2026-12-22 追加）

| 页面 / Task | 实施结果 | 视觉验收 | 后续差异 |
|---|---|---|---|
| Dashboard / PROTO-DASH-001 | 顶栏品牌/日期/演示状态/通知；DEMO 证券目录八桶涨跌分布及样本量 | 未通过 | 继续校准金融状态区、卡片间距和资讯密度 |
| 行情 / PROTO-MARKET-001 | K线、成交量、MACD/RSI/MA/EMA 独立图表；证券切换、周期切换、研究池表联动；DEMO 财务摘要带来源/版本标记，未接入公告/资金流显示 unavailable | 未通过 | 继续调整三图比例、公告与研究表格，保留未接入状态 |
| 策略 / PROTO-STRATEGY-001 | 信号规则卡、可调风险演示参数、持久化实验历史、收益及回撤曲线 | 未通过 | 继续细化策略树、实验比较和评价指标统计区 |

### 本轮证据

- 真实 Chrome 对照板：`docs/ui/reviews/2026-12-21/comparison-dashboard.png`、`comparison-market-analysis.png`、`comparison-strategy-lab.png`。每板逐行对照正式原图与四种分辨率/主题运行截图。
- 自动化覆盖 Dashboard DEMO 分桶和全局通知；行情三个 Lightweight Charts 实例、指标和证券切换、研究池表；策略信号/风险配置交互与实验历史恢复。
- UI Prototype V1.0 总体尚未验收；视觉差异见 `docs/ui/reviews/2026-12-21/PROTOTYPE_V1_REVIEW.md`。API Integration / Product 为独立验收。

- 行情页增加 `getFundamentals` DEMO Service 字段，右侧证券摘要随证券变化；来源/版本明确标为合成演示。没有真实或样例接口的公告、资金流使用 unavailable 状态。


## 视觉收敛复核追加（2026-12-22）

- Dashboard：分布摘要与同一筛选 DEMO 样本对齐；4 种截图已重新人工对照。视觉仍未验收，剩余差异为工作区壳层宽度、业务卡片密度和原型状态细节。
- 行情：三块独立可操作 Lightweight Charts 与证券上下文联动已验证；参考图的主图均线叠加、同时展示 MACD/RSI、证券列表比例和下方业务数据密度仍待完善。视觉未验收。
- 策略：修正宽屏编辑器/信号/配置分配，保留模拟风险与实验运行；统计指标仅展示 DEMO Service 真实提供的字段。参考图中的参数优化、基准对比及完整结果列仍待实现。视觉未验收。
- 最新 Chrome 4 组合截图及三张并列板见 `docs/ui/reviews/2026-12-21/`；工程构建和 4 个浏览器脚本通过。


## 六工作区全局视觉回归（2026-12-22）

- 研究中心：运行截图确认筛选与结果交互可见，表格宽度和内容重心待修；未宣称视觉通过。
- QC：检查项、失败详情/原始演示证据和关联实验可以浏览；证据长区占比偏大，未宣称视觉通过。
- 数据中心：本机 CSV 预览/模拟导入状态明确；空文件时预览区留白显著，未宣称视觉通过。
- 六区 24 张 Chrome 截图均已更新。V1.0 总体视觉验收仍未通过，详见 `docs/ui/reviews/2026-12-21/PROTOTYPE_V1_REVIEW.md`。

- 行情主图叠加 MA5/10/20/60 真实 Lightweight Charts 线序列，随标的/周期更新；浏览器回归检查均线图例和原有子图/指标切换。与原型 MA 周期仍不完全相同，标记为视觉待修。

### 结构整改检查点

已实现 Dashboard 跨行研究任务栏和内容网格、行情三栏及底部记录高度、策略目录折叠层级与结果区比例。构建和全部四个原型浏览器脚本通过，24 张 Chrome 截图更新；comparison 板未同步，视觉验收仍待逐区复核。研究/QC/数据密度整改尚未完成。未提交、未合并。

### 最新证据复核

三张对照板已同步最新截图，三核心页视觉仍未通过。研究结果与数据预览已隔离旧全局 main grid，QC 证据限制为可滚动区域；构建、四个浏览器脚本和 diff 检查通过。次级页面仍需逐张目视复核，完整分类树、多指标布局及核心页密度差异继续开放。

### 六页目视复核检查点

已查看24张截图的对照/汇总视图；修复研究/数据首张截图异步加载竞态及浅色导航、选中项、QC证据对比度。完整构建和4浏览器脚本通过，三正式对照板同步。核心三页仍有已记录结构差异，六页最终验收未完成，无页面冻结。逐项缺陷与证据见PROTOTYPE_V1_REVIEW最新追加。

### 核心结构增量

行情新增独立RSI第四图及四图时间范围同步；策略新增三级目录（集合/类别/策略）和基于现有历史的收益/回撤比较表；Dashboard收紧网格。构建、四浏览器脚本及diff通过，截图/对照板更新。核心页仍未视觉Accepted；鼠标缩放同步待专门验证。

### 图表专项验证

真实鼠标滚轮/拖动、四图逻辑时间范围同步及视口Resize专项通过（market_chart_interaction_test.mjs）。十字光标仅完成部分目标绑定，MA参数变化及面板尺寸专项仍待完成；核心视觉基线未冻结。

### 图表专项续验

已补可切换指标十字光标series绑定、MA周期输入、真实鼠标时间传播测试、属性栏与Dock尺寸变化测试；构建及5个原型浏览器脚本通过。MA动态图例、MA/RSI数值验算仍待完成。Dashboard/策略视觉收尾未完成，未冻结。历史后台HTTP测试本轮未运行。

### MA/RSI数据专项完成

动态MA图例、MA8实际序列独立验算、证券/周K切换RSI序列更新及末值独立验算通过真实Chrome验证。新增market_indicator_data_test.mjs；构建、5原型浏览器脚本、截图与diff通过。Dashboard/策略视觉收尾仍开放，页面未冻结。

### Dashboard / 策略视觉实改

品牌改为四柱图标；自选增加既有涨跌额/行业列；策略编辑器增加行号、目录及收益回撤结果比例调整。构建与全部6个原型浏览器脚本通过，24截图和对照板更新。1440深色Dashboard/策略已目视查看，其他模式仍待逐张复评；三页视觉未冻结。

### 六页正式视觉复核结果

已逐一查看最后高度修复后24张Chrome截图（final-review-*汇总含mtime），策略四模式收益与回撤可见。Dashboard1440末行裁切、核心页密度及策略参数首屏比例仍为重要差异；三页未Accepted。研究/QC/数据当前正常场景视觉通过，完整状态场景证据未齐，尚不冻结整页。六页最终验收未通过，详见Review最新矩阵。

### 定点缺陷修复证据

Dashboard1440末行内部滚动完整可见、策略仓位上限首屏可见，通过新增visual_target_test.mjs及实际截图复核。行情摘要/研究表重排不改图表能力。构建、原型回归、MA/RSI和截图通过；其他三页完整状态证据仍未补齐，整体验收未Accepted。

### 2026-12-23 最终冲刺回归

构建、六个原型浏览器脚本、MA/RSI数值专项、1440可见性及24张截图生成通过。六工作区验收矩阵追加Review。剩余最新四模式逐张目视与研究/QC/数据中心页面级Loading/Empty/Error/长内容证据，整体验收继续Pending；未提交。

### 次级页面错误态补齐

研究/QC/模拟导入添加页面级异常捕获与DataStatus重试；新增prototype_error_state_test合成拒绝注入及两主题错误截图。初始加载、empty/loading、长内容完整证据仍开放。六页矩阵见Review；未冻结基线，V1.0未Accepted。

### 初始失败/重试

研究与数据初始读取添加loading/error/重试和请求锁，真实Chrome首次失败恢复及三连点只发一次重试通过。QC无初始读取契约，该测试Pending，不虚构接口。完整状态组合/核心最终目视复评仍开放；本轮仅执行build、error、跨页、截图、initial_retry及diff。

### 最终验收证据续记（2026-12-23）

- 新增 `apps/web/tests/workspace_state_matrix_test.mjs`：研究、QC、数据中心在 1440×900 和 1920×1080 的确定性状态测试。覆盖研究 loading/success/empty/error/retry、160 行内部滚动、sticky 表头和按钮可见；QC 因无初始读取契约将 initial-load N/A，测试操作期空/loading/success/error/retry 及80项证据滚动；数据中心覆盖首次 dataset loading/success/empty、100项滚动、模拟导入失败及 retry success。验证页面切换时指定失败状态不进入其他工作区，并核对 Dashboard → 行情证券标题上下文。深浅主题渲染覆盖通过，但未进行色差/WCAG量化。
- 通过命令：`npm run build --prefix apps/web`；`workspace_shell_test.mjs`；`data_status_component_browser_test.mjs`；`initial_retry_test.mjs`；`prototype_error_state_test.mjs`；`workspace_state_matrix_test.mjs`；`data_status_browser_test.mjs`；`market_chart_interaction_test.mjs`；`market_indicator_data_test.mjs`；`visual_target_test.mjs`；`prototype_screenshots.mjs`；`preview_browser_test.mjs`；`git diff --check`。build 的 559.11 kB bundle warning 未处理。
- 历史 HTTP 回归：`import_http_browser_test.mjs` 默认 macOS Python 3.9.6 因 `str | None` 语法不兼容失败；指定 Python 3.11 后等不到旧 `/api/v1/bars` 请求。`research_workbench_http_test.mjs` 指定 Python 3.11 后研究客户端收到 401 `AUTH_REQUIRED`。两项保留 Pending，未更改既有 Research HTTP 文件，也未以合成原型测试替代。
- 最新 Chrome 正常运行截图 24 张及三张正式原型对照板已重建并逐张/逐板目视。Dashboard、行情、策略仍与唯一正式设计原型有重要结构差异；没有 Accepted/冻结基线。每页矩阵与区域差异记录见 `docs/ui/reviews/2026-12-21/PROTOTYPE_V1_REVIEW.md` 最新章节。
- 六工作区分别保持 Pending：Research/QC/Data 的指定状态证据通过；Dashboard/Market/Strategy 视觉未通过；Dashboard/Market/Strategy 的完整异常态组合及所有跨标签持久化隔离组合仍未覆盖；历史 HTTP 两项失败待排查。不得将 Prototype V1.0 标成 Accepted。

### 2026-12-23 统一 Shell 与 HTTP 回归收敛

- **完成**：统一 Shell 几何 token 和真实 DOM 尺寸回归。Chrome 在 1440×900、1672×941、1920×1080 验证 header 60 px、nav clamp(166 px, 11.6vw, 220 px)、Shell tab 34 px、全宽 status 38 px、property 210 px、展开 Dock 最小 100 px。新增 `apps/web/tests/shell_geometry_test.mjs`。三个核心页保持同一 Shell 参数。
- **完成**：旧导入 HTTP 脚本显式进入现有 API 行情页面后才等待 bars；修复 connect bootstrap 与历史版本选择竞争，ready 前禁用版本选择。未增加无依据请求。
- **完成**：研究 HTTP 401 根因是测试端口被上一轮失败测试遗留的合成服务占用，客户端命中了错误实例/token。补足独立 work 目录前置条件和进程组退出清理。认证仍开启；研究与导入 HTTP 浏览器脚本在 Python 3.11 下均通过。默认 Python 3.9 不支持当前后端类型注解语法，测试明确指定 Python 3.11。两测试用例是临时合成服务回归，不是生产 API 验收。
- **仍开放（重要）**：统一 Shell 与行情/策略正式原型的导航形态和空间分配不一致；通用 60 px 顶栏、34 px 标签带、210 px 属性栏均占用原型主体空间。Dashboard 原型导航相近，但统一标签带/顶部工具仍造成差异。详见 `docs/ui/reviews/2026-12-21/PROTOTYPE_V1_REVIEW.md` 的原图比例与当前 DOM 测量。三个核心视觉状态仍为 Pending，不允许冻结/Accepted。
- **本轮验证**：build；WorkspaceShell/几何、DataStatus 七态、初始 retry、错误态、状态矩阵、图表联动、MA/RSI、可见性、截图、preview、Import HTTP、Research HTTP 浏览器测试通过；最新 24 张真实截图和三张对照板已重生成并目视；`git diff --check` 通过。Build 仍有约 560 kB bundle 建议阈值 warning。

### 页面级布局预设及原型复评（2026-12-23）

- 新增 `apps/web/src/workspace/layouts.ts`，由工作区路由选择 Dashboard / Market / Strategy / Standard 布局 preset。公共 Shell 60 px header、34 px tabs、38 px status、属性栏默认 210 px、用户偏好持久化和 Dock 控件均保留。
- Dashboard preset 保持竖向导航和参考网格；行情、策略 preset 把一级导航改成全宽 34 px 横栏。行情主体三列按 18/61/21 弹性比例及响应式最小宽度；策略目录采用 205–239 px clamp，并独立配置编辑器、信号、参数列。属性栏 inline；经真实图表专项确认开启后缩窄图表区域且四图 Resize 仍通过。Dock 默认收起，用户保存状态优先。
- Chrome 在 1440×900、1920×1080 测试 nav direction、Shell 几何、Market/Strategy 网格、属性栏 resize。最新 24 张截图和三个原型对照板已再生成及目视复核。行情和策略导航形式更接近原图；三页仍有额外品牌顶栏/标签带及主体比例差异，均保持视觉 Pending，未冻结。
- 工程：最新 `npm run build --prefix apps/web` 通过（约561 kB bundle warning）；全套原型/state/图表/MA-RSI/可见性/preview/截图测试通过；两项 HTTP 浏览器测试在 Python 3.11 + Chrome 下通过；最新 `git diff --check` 通过。HTTP 用例为合成测试服务回归，非生产 API Integration 验收。
- 不提交、不合并；现有未提交成果继续保留。

### 品牌与主体比例最后收敛记录（2026-12-23）

- 品牌：统一 Logo mark 40×36 px、顶栏60 px；全局搜索改为 Dashboard 520 px、行情320 px、策略300 px。三页操作区仍统一。原图行情/策略顶栏约46 px，当前多14 px，保留既有公共几何要求并记录为差异。
- 标签：Dashboard 34 px WorkspaceShell 标签带加42 px业务子标签；行情/策略各有34 px横向一级导航与34 px工作区标签带。固定/关闭/恢复及1440交互均保留；多一层空间仍是重要原型差异。
- 主体：行情证券信息和图表设置并成一行，实际 Chrome 图表区 y=187（此前 y=227），三栏 1440 为253/858/295 px、1920为336/1145/406 px；四图 Resize、十字线和指标联动继续通过。策略页头/边距压缩，目录 clamp 205–239 px，1440编辑/信号/参数约530/275/381 px。Dashboard 1440主体 x167/y136/w1273/h675，保留参考网格及自选滚动。
- 对照板与24张真实 Chrome 图已重建并查看。三页品牌/标签带/主体边界仍与正式图有显著差异（尤其额外 Shell 标签带和 y 起点），所以三核心视觉状态仍 Pending，不冻结或 Accepted。完整逐区域证据见 Review 新章节。
- 本轮 build、完整浏览器套件、状态矩阵、MA/RSI、图表专项、跨页 DEMO、两项 HTTP 合成服务回归、截图和 diff 检查通过。Build bundle 约561.5 kB 警告保留；HTTP测试不等于生产 API 集成。

### API Integration V1.1 · 证券主数据垂直接入（2026-12-24）

- 新增 `docs/INTEGRATION_V1_1_BACKLOG.md`，记录已核实 `/api/v1/master`、`/session` 与 `/versions` 契约、认证/CORS 边界、适配器设计、证据和阻塞。
- 新增统一 `SecurityMasterService` DEMO/API Adapter。Dashboard 增加显式持久化模式切换，API 代码/名称搜索支持加载、无结果、多结果、401 配对码授权/重试及失败重试；取消输入过期请求，配置请求超时。无 API→DEMO fallback。
- API 证券选择传递 `instrument_id`、数据版本及 `on` 时点到独立详情页。主数据字段和 alias 按真实响应映射；行情图表明确 unavailable，防止 API 主数据与 DEMO 行情混用。
- 后端目前只允许 `synthetic-m11 / project-test-only / VALIDATED_SYNTHETIC` 数据。搜索 UI 明确标注 API + 合成验证样本，不称为真实生产证券主数据。
- `npm run build --prefix apps/web` 通过（保留 500 kB bundle advisory）；新增真实 Chrome/Playwright 合成契约用例覆盖 API/DEMO 契约、搜索成功/多结果/无结果、401 重试、上下文传递、取消、timeout、无 DEMO 图表混用。
- 实际 PFRT 服务 8785 未监听，原生 token、Web enrollment、root/data-root 环境变量均缺失；真实后端联调 Pending。UI Prototype V1.0 的视觉验收仍 Pending；本轮无视觉验收状态变更。

### API Integration V1.1 · 历史日线行情 Service（2026-12-24）

- 核实后端真实实现：`POST /api/v1/bars` 只提供 `1d`，请求传入 instrument ID、start/end、as-of、版本、raw/adjusted 及 anchor；无周/月/分钟 bars、无分页。adjusted 响应为研究口径。后端 bars handler 当前只允许 synthetic-m11 project-test-only 数据。Calendar 只返回活动版本；版本不一致时不判断缺日。契约细节与源码路径见 `docs/INTEGRATION_V1_1_BACKLOG.md`。
- 新增 DEMO/API 共用 `MarketService`。API bars 进入既有四图，保留 K线/成交量、MA/RSI、跨图同步和 Resize；增加行级质量校验、缺日核验、零成交量统计、空/错误/重试处理。API 失败不 fallback DEMO。DEMO 仍明确标记 synthetic。
- 新增 `test:market:service` Chrome/Playwright 合成契约测试，覆盖映射、daily-only、日历缺日/版本不匹配、重复/乱序/非法 OHLC、零量、暂停、空结果、复权、认证失败、timeout/cancel 与 DEMO adapter。`security_master_api_browser_test.mjs` 补充主数据选择后 bars 请求、四图和 API 来源验证。
- `npm run build --prefix apps/web`、`npm run test:market:service --prefix apps/web`、`npm run test:security-master:api --prefix apps/web`、MA/RSI 数据专项通过。图表交互回归首次因等待已不存在的 `RSI(14) · DEMO` 精确标题超时，已把测试改为等待实际 `.rsi-subchart` 和第四子图后重跑；最终结果见本轮验证记录。
- 真实 API 联调 Pending：8785 服务未启动，缺少授权凭证和有效运行数据根目录；且已核实的 bars handler 只服务合成测试数据，不属于真实行情源。Prototype V1.0 的视觉 Pending 状态保持不变。

## 2026-12-24 Release Candidate 复核

- UI 工程及交互回归 Passed，指数卡片文字与折线重叠已修复。
- Dashboard、行情、策略视觉 Pending，保留原型差异。六工作区截图和对照见 [RC 评审](UI_RELEASE_CANDIDATE_REVIEW.md)。
- Merge Candidate Pending。最新 main 有四处内容冲突，需保留其本地数据中心并进行集成分支回归。

### Merge Candidate

四处冲突已协调，组合构建及 UI 回归通过。UI 合入范围和非阻塞视觉事项见 [合并评审](UI_MERGE_REVIEW.md)。
