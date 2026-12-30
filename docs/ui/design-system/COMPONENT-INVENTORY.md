# QuantStudio 组件资产清单与目标分层

> 基线：`main` / `10bed21ba84c6bc2c014bc8ecec848cf8d3b05f3`
> 说明：本清单来自当前入口、已知工作区组件、样式和依赖的代码盘点。使用频率/调用次数尚未通过 AST 工具做全仓精确统计，因此不虚构数字；“优先级”表示 Design System 沉淀顺序。

## 1. 现有组件资产

### 1.1 应用壳与布局

| 资产 | 位置 | 当前职责 | 处理建议 |
|---|---|---|---|
| WorkspaceShell | `apps/web/src/workspace/WorkspaceShell.tsx` | 多标签、属性栏、底部 Dock、工作区上下文和布局容器 | **保留并演进**；作为 App Shell 基础，不另建第二套 Shell；按已确认导航基线加入左侧一级导航、模块动态二级横向导航及模块级工作标签状态 |
| WorkspaceContext | 同上 | 证券、市场、数据版本、PIT、研究/策略运行上下文 | **保留**；逐步明确 Provider 与状态边界 |
| workspaceLayouts / layoutForSection | `apps/web/src/workspace/layouts.ts` | Dashboard/Market/Strategy/Standard 页面几何配置 | **保留并规范化**；扩展为明确模板配置，不把 CSS 选择器作为布局 API |
| 应用主装配 | `apps/web/src/main.tsx` | 服务初始化、模式选择、页面分发和部分业务 UI | **渐进拆分**；不在 DS-01 一次性重写 |

### 1.2 已有状态与反馈组件

| 资产 | 位置 | 当前能力 | 处理建议 |
|---|---|---|---|
| DataStatus | `apps/web/src/workspace/DataStatus.tsx` | available、empty、unavailable、loading、error、stale、unknown 七态；可显示来源/时间/版本/质量及重试 | **第一批标准化组件**；保留七态语义，补齐 token、尺寸、无障碍和快照 |
| DataStatusHarness | `apps/web/src/workspace/DataStatusHarness.tsx` | 七态独立展示和浏览器验证入口 | **复用测试模式**；可扩展为 Design System Gallery |
| RuntimeStatus | `apps/web/src/workspace/RuntimeStatus.tsx` | 服务状态、连接/认证等运行反馈 | **复用并统一**；与 DataStatus 区分“服务运行态”和“数据结果态” |

### 1.3 现有业务工作区

| 领域 | 现有资产 | 当前模式/职责 | 处理建议 |
|---|---|---|---|
| 工作台 | `DashboardView.tsx`、`ApiDashboardOverview.tsx` | DEMO 与 API 概览实现 | 先统一视觉原语和指标/列表组件；保留模式差异和数据契约 |
| 行情 | `PrototypeMarketView.tsx`、`LocalMarketWorkspace.tsx`、`ExperimentalMarketView.tsx` | DEMO/API 行情、Local TDX/实验行情 | 抽取 QuoteHeader、ChartContainer、MarketToolbar、MarketDataTable；不强行合并不同数据能力 |
| 研究 | `PrototypeResearchView.tsx`、`ResearchApiWorkbench.tsx`、`FactorResearchView.tsx` | DEMO 研究、API 筛选/运行、因子研究 | 抽取 FilterBar、ResearchResultTable、RunSummary、ParameterForm |
| 策略 | `PrototypeStrategyView.tsx`、`StrategyApiWorkbench.tsx` | DEMO 策略体验与 API 回测工作台 | 抽取 StrategyHeader、ParameterPanel、BacktestSummary、Equity/Drawdown Chart Panel |
| 数据/QC | `PrototypeDataView.tsx`、`DataApiWorkspace.tsx`、`DataOperationsView.tsx`、`PrototypeQcView.tsx` | DEMO/API 数据操作与验证 | 抽取 DataSourceCard、DatasetTable、QualitySummary、JobStatus |
| 运行状态 | `RuntimeStatus.tsx`、Workspace Dock | 服务状态与任务/日志/结果反馈 | 统一状态颜色和文案，但保持“运行任务”和“数据状态”语义分离 |

以上业务视图不等同于基础组件。它们应组合 Design System，而不是直接搬入基础组件目录。

### 1.4 图表与表格能力

| 能力 | 当前依赖/位置 | 处理建议 |
|---|---|---|
| K 线/指标图 | `lightweight-charts`，部分逻辑位于 `main.tsx` 和行情工作区 | 先建立 ChartContainer 与主题映射；逐步封装初始化、ResizeObserver、dispose、空/错状态 |
| 表格 | `@tanstack/react-table` | 保留表格引擎，抽取统一表头、单元格、排序、筛选、列设置和空态样式 |
| 虚拟滚动 | `@tanstack/react-virtual` | 保留；封装为可选能力，不让简单小表承担虚拟化复杂度 |
| 金融数字 | 多处局部格式/颜色样式 | 建立 FinancialValue/PriceChange 等显示组件和格式化约定，数值语义不能只靠颜色表达 |

## 2. 已实现的 Primitive Components（DS-02）

首批基础组件已集中到 `apps/web/src/design-system/primitives/`：

- `Button` / `IconButton`
- `TextInput` / `NumberInput` / `SearchInput` / `Select`
- `Checkbox` / `RadioGroup` / `Switch`
- `Badge` / `Tag` / `Tabs` / `TabPanel`
- `Tooltip` / `Popover` / `Dialog` / `Drawer`

样式采用 CSS Modules，颜色/尺寸/层级使用 DS-01 `--qs-*` Tokens。组件不请求 API、不接触 Provider、不判断数据模式。组件 API、无障碍规则、状态矩阵和测试入口见 [PRIMITIVE-COMPONENTS.md](./PRIMITIVE-COMPONENTS.md)。

## 3. 已实现的 Data & Feedback Components（DS-03）

apps/web/src/design-system/data-display/ 当前新增：

- DataStatus：沿用七态并保持 workspace/DataStatus.tsx 兼容入口。
- RuntimeStatusPanel：只负责服务状态展示；健康检查、轮询和授权仍由 workspace/RuntimeStatus.tsx 编排。
- MetricCard / MetricGroup、FinancialValue / PriceChange / Timestamp / DataFreshness。
- DataTable：基于 TanStack Table，提供排序、空态和局部滚动，不替代 TanStack Virtual。
- EmptyState / ErrorState / LoadingState / Skeleton。

组件 API、精度/单位约定、数据来源边界和测试入口见 DATA-FEEDBACK-COMPONENTS.md。

## 4. 已实现的 Chart Foundation 与量化领域组件（DS-04）

新增目录：

- `apps/web/src/design-system/charts/`
  - `ChartContainer`：Lightweight Charts 实例创建/销毁、ResizeObserver、主题 Token 映射、DataStatus 叠层。
  - `ChartToolbar`：调用方注入周期、指标和操作项，复用 Button / Select。
  - `ChartLegend`：显式颜色、单位、数值和可选序列切换。
- `apps/web/src/design-system/domain/`
  - `QuoteHeader`：证券身份、市场、报价、涨跌、来源和数据新鲜度。
  - `FactorTable`：复用 DataTable，因子值/权重/说明由数据契约提供。
  - `BacktestSummary`：复用 MetricGroup / MetricCard，不推断收益单位和精度。
- Gallery：`/?chart-domain-gallery=1`，仅使用合成样本，不请求服务。
- Playwright：`apps/web/tests/ui-smoke/design-system-chart-domain.spec.ts`。

边界：ChartContainer 不负责请求行情或计算指标；页面/Service 注入数据，调用方通过 onReady 创建 Series。当前阶段不迁移既有 MarketChart / PrototypeMarketView / ExperimentalMarketView，避免混入页面业务逻辑。

## 5. 全局导航布局决策（已确认）

- 左侧纵向一级导航负责业务模块切换。
- 全局工具栏下方、工作标签栏上方新增模块动态二级横向导航，溢出时横向滚动。
- 工作标签按一级模块独立管理；页面内部标签/面板属于当前页面实例。
- 完整状态模型和交互要求见 [NAVIGATION-LAYOUT-BASELINE.md](./NAVIGATION-LAYOUT-BASELINE.md)。

## 6. 目标组件分层

### Layer A — Foundation

- Color / Theme Tokens
- Typography / Numeric Typography
- Spacing / Radius / Border / Elevation
- Motion / Z-index
- Layout breakpoints and density scales

### Layer B — Primitive UI

- Button / IconButton
- TextInput / NumberInput / SearchInput
- Select / MultiSelect
- Checkbox / Radio / Switch
- DatePicker / DateRange
- Badge / Tag / Tooltip
- Tabs / Breadcrumb / Menu
- Dialog / Drawer / Popover
- Divider / Skeleton / Spinner

### Layer C — Data & Feedback

- DataStatus（基于现有七态）
- RuntimeStatus / ConnectionStatus
- EmptyState / ErrorState / LoadingState
- PageHeader / PageToolbar
- MetricCard / MetricGroup
- DataTable / TableToolbar / ColumnMenu
- FinancialValue / PriceChange / Timestamp
- ChartContainer / ChartToolbar / ChartLegend

### Layer D — Quantitative Domain

- QuoteHeader
- WatchlistTable / SecurityPicker
- KLineWorkspace / VolumePanel / IndicatorPanel
- FactorTable / FactorSummary / FactorFilter
- ResearchFilterBar / ResearchRunSummary
- StrategyHeader / StrategyParameterPanel
- BacktestSummary / EquityCurve / DrawdownPanel / TradeTable
- DataSourceCard / DatasetTable / QualitySummary / JobStatus

### Layer E — Page Templates

- OverviewLayout
- DataWorkspaceLayout
- ResearchWorkspaceLayout
- StrategyWorkspaceLayout

## 7. 推荐代码组织

目标目录提案：

```text
apps/web/src/
  design-system/
    tokens/
      colors.css
      typography.css
      spacing.css
      themes.css
      layers.css
    primitives/
      Button/
      Input/
      Select/
      Badge/
      Tabs/
      Dialog/
    data-display/
      DataStatus/
      DataTable/
      MetricCard/
      FinancialValue/
      ChartContainer/
    patterns/
      PageHeader/
      PageToolbar/
      FilterBar/
      EmptyState/
    layouts/
      OverviewLayout/
      DataWorkspaceLayout/
      ResearchWorkspaceLayout/
      StrategyWorkspaceLayout/
    index.ts
  workspace/          # 现有业务工作区，渐进迁移
  services/           # 现有 Service/Adapter 边界
  app/                # 后续从 main.tsx 渐进抽取应用装配
```

不要求在 DS-01 一次性创建所有目录。组件只在有至少两个真实使用场景，或确实需要独立状态测试时才抽取；避免为“看起来像组件库”而制造过度抽象。

## 8. 组件 API 约定

1. **数据由外部注入**：组件不直接请求 API、不读取 Provider、不自行判断 Demo/API 模式。
2. **状态显式**：加载、空、错误、过期、禁用和权限不足等状态通过 Props 明确传入。
3. **语义优先**：例如 `tone="positive"` 需要由市场语义映射为当前市场的颜色方案，而不是写死红/绿。
4. **无障碍**：交互组件支持键盘、可见 focus、aria 标签和合理的焦点管理。
5. **样式隔离**：新组件优先 CSS Modules；Token 通过 CSS Variables 注入。
6. **组合而非继承**：优先 children/slots 和小型 Props，不创建通用巨型组件。
7. **金融格式**：数值格式化规则由共享 formatter 或上层传入，组件不自行猜单位、精度或币种。
8. **可测试性**：组件可在独立 Harness 中展示所有状态，避免依赖完整业务服务才能验收。

## 9. 当前不应重复建设的东西

- 不重写 WorkspaceShell；先标准化它的 token 和内部区域样式。
- 不替换 Lightweight Charts。
- 不替换 TanStack Table/Virtual。
- 不新建第二套 DataStatus。
- 不把 RuntimeStatus 与 DataStatus 合成一个含糊的万能状态组件。
- 不在基础组件里直接接入 Service/Provider。
- 不为了目录整齐而整体搬迁现有业务 View。
- 不在尚无实际需求时引入大型 UI 框架或完整设计工具链。

## 10. 工具与文档策略

- 当前没有发现 Storybook 依赖；DS-01 至 DS-04 优先用现有 Vite + Playwright 建立内部组件展示 Harness。
- DS-02 的 Primitive Gallery 作为基础交互组件展示入口；DS-03 的 Data & Feedback Gallery 作为数据展示组件入口；DataStatusHarness 继续专用于 DataStatus 七态验证。
- 当组件数量、贡献者和独立开发需求增长后，再评估 Storybook；在评估前不把它作为 Design System 开工前置条件。
- 视觉基准继续使用 `docs/ui/references/` 三张原图，运行截图放入 `docs/ui/reviews/`，不混放。
- 组件清单随每个 Design System PR 更新，新增组件需注明消费者和测试入口。

## 11. 首批组件优先级

| 顺序 | 组件 | 原因 |
|---:|---|---|
| 1 | Tokens / ThemeProvider | 统一所有后续组件基础 |
| 2 | DataStatus / RuntimeStatus | 已在 DS-03 标准化展示层；健康检查、轮询和授权仍由 RuntimeStatus 容器负责 |
| 3 | Button / Input / Select / Badge | 已在 DS-02 建立首批基础组件 API 和 Gallery |
| 4 | PageHeader / PageToolbar / Panel | 统一页面层级和操作区 |
| 5 | MetricCard / FinancialValue / PriceChange | 工作台和行情常用 |
| 6 | DataTable / TableToolbar | 研究、行情、数据中心共用 |
| 7 | ChartContainer / ChartToolbar | 统一图表容器、Resize 和主题 |
| 8 | QuoteHeader / FactorTable / BacktestSummary 等业务组件 | 形成 QuantStudio 专业体验 |

## 12. 相关资料

- [Foundation Plan](./README.md)
- [Primitive Components API](./PRIMITIVE-COMPONENTS.md)
- [Data & Feedback Components API](./DATA-FEEDBACK-COMPONENTS.md)
- [已确认的导航布局基线](./NAVIGATION-LAYOUT-BASELINE.md)
- [Design Tokens Spec](./DESIGN_TOKENS_SPEC.md)
- [UI/UX 研发规范](../../engineering/UI_UX_DESIGN_GUIDELINES.md)
- [UI/API 页面追踪](../../quality/m3-workstation-integration/M3_UI_API_TRACEABILITY.md)
- [高保真参考图](../references/README.md)
