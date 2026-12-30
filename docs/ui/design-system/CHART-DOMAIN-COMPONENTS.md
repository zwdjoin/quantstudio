# QuantStudio Chart Foundation & Domain Components（DS-04）

> 实现目录：`apps/web/src/design-system/charts/` 与 `apps/web/src/design-system/domain/`
> 预览入口：`/?chart-domain-gallery=1`（内部验收入口，不加入产品导航）
> 技术基础：现有 `lightweight-charts@5.3`、DS-01 Tokens、DS-02 Primitives、DS-03 Data & Feedback。

## 1. ChartContainer

`ChartContainer` 负责图表实例的展示生命周期，不负责数据请求和金融计算。

核心 Props：

| Prop | 类型 | 说明 |
|---|---|---|
| ariaLabel | string | 图表可访问名称 |
| state | DataState | 复用 DS-03 七态；默认 available |
| height | number / string | 容器高度；默认 300px |
| onReady | (chart: IChartApi) => void | 实例创建后由调用方添加 Series、设置数据和订阅事件 |
| onDispose | (chart: IChartApi) => void | chart.remove() 前调用方清理额外订阅 |
| onRetry | () => void | error 状态重试动作 |
| source / updatedAt / version / quality | string | 显式数据来源和质量元数据 |
| testId | string | 浏览器测试定位 |

生命周期约定：

- 组件 mount 时创建一个 Lightweight Charts 实例；unmount 时断开 ResizeObserver / MutationObserver、调用 onDispose 并 remove 图表。
- 使用 ResizeObserver 监听图表宿主尺寸；宽高大于 0 时调用 chart.resize。
- 监听 documentElement 的 data-theme 变化，将 `--qs-chart-bg`、`--qs-chart-axis`、`--qs-chart-grid`、`--qs-border-default` 和 `--qs-font-ui` 映射到图表布局选项。
- 容器不打开 API、不选择 Provider、不判断 DEMO/API/Local，不在组件内计算指标。
- onReady 是每次 mount 调用一次的初始化回调；数据更新仍由上层持有 Series 引用并显式调用 setData / update。
- ChartContainer 的 DataState 叠层复用 DS-03 DataStatus，保持七态语义一致。

## 2. ChartToolbar

- 周期选项和指标选项均由业务页面传入；组件不内置分钟线、周线聚合或后端能力假设。
- 周期按钮使用 aria-pressed，当前选项由调用方控制。
- 指标选择使用 DS-02 Select；所有动作通过回调交还页面。

## 3. ChartLegend

- 每条序列显式传入 id、label、color；可选显示 value / unit / decimals。
- 只有传入 onToggle 时才渲染可操作按钮，并提供 aria-pressed。
- 颜色只负责序列识别，不代替涨跌或收益的文本语义。

## 4. Quantitative Domain Components

### QuoteHeader

显示 symbol、name、market、exchange、price、change、changePercent、currency、unit、decimals、source、updatedAt 和 freshness。币种、单位、精度和涨跌幅倍率均由调用方显式传入；组件不推断。

### FactorTable

行结构 `FactorRow`：id、factor、value、unit、valueDecimals、weight、weightUnit、weightDecimals、description。复用 DS-03 DataTable 和 FinancialValue；缺失因子值显示缺失标记，不自动补 0。

### BacktestSummary

接受 `BacktestMetric[]`，每项显式提供 id、label、value、unit、currency、decimals、description。只负责摘要排版，不推断收益率倍率、币种、年化口径或最大回撤定义。

## 5. Gallery 与验证

- Gallery：`/?chart-domain-gallery=1`。
- Playwright：`apps/web/tests/ui-smoke/design-system-chart-domain.spec.ts`。
- 构建：`npm run build --prefix apps/web`。
- Smoke：`npm run test:ui-smoke --prefix apps/web`。
- 覆盖 chart mount/unmount/remount、ResizeObserver、Dark/Light Token 更新、loading/empty/error/stale 状态、retry、周期/指标交互、QuoteHeader、FactorTable 排序/缺失值、BacktestSummary、1920 / 1440 / 1024 / 760 视口和浏览器错误。
- 全部证券代码、价格、因子、回测指标和 K 线均为确定性合成 fixture，不代表生产行情、投资建议或真实回测结果。

## 6. 本阶段不包含

- 不迁移现有 MarketChart、PreviewChart、PrototypeMarketView 或 ExperimentalMarketView。
- 不改量化指标计算、回测计算、金融字段契约、行情 API 或 Provider。
- 不创建 SecurityPicker / WatchlistTable 等尚未确认稳定复用边界的交互业务组件。
- 不替换 Lightweight Charts、TanStack Table 或 TanStack Virtual。
- 不重写 WorkspaceShell 或导航布局。
