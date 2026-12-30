# DS-06：核心页面试点迁移

> 状态：实施中（Draft PR #137）
> 基线：DS-05 已合入 main（`0ae95499e6d7cb125602d0129ac8b6c0794ccb67`）
> 分支：`feature/design-system-pilot-migration`
> 目标：将既有页面逐步迁移到 DS-01 至 DS-05 的 Token、基础组件、数据展示组件、图表组件和页面模板；不重写业务逻辑。

## 1. 范围与验收边界

| 试点页面 | DEMO 实现 | API 实现 | Local TDX 实现 | 页面模板 |
|---|---|---|---|---|
| 工作台 | `DashboardView` | `ApiDashboardOverview` | 当前不支持 | Overview |
| 行情 | `PrototypeMarketView` | `PrototypeMarketView` | `LocalMarketWorkspace` / `ExperimentalMarketView` | Data |
| 策略实验室 | `PrototypeStrategyView` | `StrategyApiWorkbench` | 当前不支持 | Strategy |

DEMO、API、Local 的能力和数据质量允许不同，但页面标题、主要区域、控件密度、数据状态表达及交互结构应尽量一致。不得把合成数据伪装成真实行情，也不得把 Local TDX 的非 PIT 实验数据描述为正式行情。

## 2. 实施原则

1. 页面只消费现有 Service 和 WorkspaceContext；不把请求、缓存、指标计算或交易/回测执行迁入设计系统组件。
2. 先迁移页面骨架和高复用展示组件，再处理页面专属复杂图表与表格。
3. 继续复用 WorkspaceShell、OverviewLayout、DataWorkspaceLayout、StrategyWorkspaceLayout。
4. 使用 DS Token 替换新迁移区域的硬编码颜色、间距、圆角和尺寸；不要求在本阶段一次性清理整个 `style.css`。
5. 所有模式保留真实的数据来源、版本、时点、质量和能力限制。
6. 保留既有交互语义与自动化测试契约；DOM 结构调整时同步更新测试，不通过删断言规避回归。
7. 先用现有 Vite + Playwright Harness 做视觉验收，不引入 Storybook 或新的 UI 框架。

## 3. 页面迁移清单

### 3.1 工作台

- 统一 DEMO 与 API 的页面标题、搜索区和主要摘要区。
- DEMO 保留指数卡片的迷你走势、涨跌分布、市场走势、自选、行业热力、任务/告警和研究动态。
- API 保留版本化证券目录、样本行情、自选、数据上下文与数据运营状态；不得将有限样本统计显示成全市场统计。
- 指标卡、数据状态和空/错误/加载状态使用 DS-03 组件。
- 验收：两种模式均无页面横向溢出；搜索、证券打开、自选增删和错误重试行为保持。

### 3.2 行情

- DEMO / API 共用证券头部、工具栏和行情工作区骨架；仅 Service、字段和能力提示不同。
- 证券头部采用 `QuoteHeader`；周期/指标控件采用 `ChartToolbar`；价格和涨跌显示遵循 A 股市场语义 Token。
- 价格、成交量、技术指标和 RSI 子图保持独立、可缩放、可联动；图表 Resize、Dock 和属性栏变化必须正常。
- Local TDX 实验页面明确展示 LOCAL REAL / NON-PIT 等能力范围；不得与 API / DEMO 的数据质量状态混淆。
- 验收：现有市场图表数据、MA、MACD、RSI、周期切换、滚轮缩放、拖拽、十字光标同步、Resize 和证券上下文回归保持。

### 3.3 策略实验室

- DEMO 与 API 共用策略标题、编辑/配置/结果区域层级；保留各自能力边界。
- 回测绩效摘要采用 `BacktestSummary`；结果表优先复用 `DataTable`。
- DEMO 明确标记为模拟回测，不调用真实执行器；API 保留现有服务、回放和独立账本核对能力。
- 不在 UI 迁移中改变公式语义、参数定义、回测结果计算或 API 契约。
- 验收：策略选择/编辑、保存、运行、历史切换；API 回测、复现、账本核对和 QC 跳转行为保持。

## 4. 本阶段首批共享组件

- `PageHeader`：统一标题、说明、操作区和页面工具栏。
- `QuoteHeader`：统一证券身份、价格、涨跌和数据来源。
- `ChartToolbar`：统一周期和指标控件，保留模式专属可访问名称及能力提示。
- `MetricCard` / `MetricGroup`：统一指标摘要的数值格式和卡片视觉。
- `BacktestSummary`：统一回测绩效展示，缺失值不补零。
- `DataTable`：用于适合通用排序表格的页面结果；复杂虚拟表格继续保留 TanStack Virtual 业务实现。

## 5. 视觉验收

正式对照图：`docs/ui/references/dashboard.png`、`market-analysis.png`、`strategy-lab.png`。不得将截图中的市场数据复制为产品数据。

固定视口至少覆盖 1920×1080、1440×900、1280×800、1024×768；深色主题为必测，浅色主题对新增 Token 组件抽样验证。截图归档到 `docs/ui/reviews/ds-06/`，记录提交、模式、主题、视口、主要区域差异和修复结果。

## 6. 自动化验收

必须保持：
- `npm run build --prefix apps/web`
- `npm run test:ui-smoke --prefix apps/web`
- `npm run test:ui-business --prefix apps/web`

专项回归还需覆盖：
- 工作台 DEMO/API 的搜索、自选、状态和无全局横向溢出。
- 行情 DEMO/API/Local 的来源提示、证券上下文、图表数据和交互。
- 策略 DEMO/API 的运行/历史/结果/账本能力。
- 模块切换、工作标签恢复、Dock/属性栏 resize 与页面布局模板。
- 页面在不同模式下无未捕获异常、无伪造数据和无误导性状态文案。

## 7. 不在 DS-06 范围

- 量化引擎、Provider、金融计算和数据质量规则。
- API 契约、行情服务、证券主数据、Watchlist、策略服务。
- 把未实现模块伪装成已实现页面。
- 全站一次性 CSS 清理、图表库更换、UI 框架迁移。
- DS-07 研究、QC、数据中心、运行状态等其他页面的全面迁移。
