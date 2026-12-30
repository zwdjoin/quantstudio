# QuantStudio Data & Feedback Components（DS-03）

> 范围：数据状态、运行状态展示、金融数值、指标、表格和反馈状态。
> 实现：apps/web/src/design-system/data-display/
> 组件预览：/?data-feedback-gallery=1（内部验收入口，不加入产品导航）

## 1. 组件清单

| 组件 | API | 约定 |
|---|---|---|
| DataStatus | state、title、description、source、updatedAt、version、quality、actionLabel、onAction | 保留 available / empty / unavailable / loading / error / stale / unknown 七态；保留 workspace 兼容导出 |
| RuntimeStatusPanel | mode、health、error、code、login、callbacks | 纯展示组件；请求、轮询、重试和授权由 RuntimeStatus 容器负责 |
| MetricCard / MetricGroup | title、value、unit、currency、decimals、change、changePercent | 不推断数据含义或来源；组合 FinancialValue / PriceChange |
| FinancialValue | value、currency?、unit?、decimals?、locale?、emptyLabel? | 默认十进制；默认最多 6 位小数；currency 必须显式提供币种代码；unit 原样作为后缀 |
| PriceChange | value、percent?、decimals?、percentDecimals? | A 股红涨绿跌；数值正负决定方向；percent 使用百分数数值，1.25 显示 1.25%，不自动乘/除 100 |
| Timestamp | value、locale?、timeZone?、dateOnly? | 时间戳默认按浏览器本地时区显示；需要固定时区时显式传入；日期字符串保持日期语义 |
| DataFreshness | state: fresh / stale / unknown、updatedAt?、source? | 只呈现上游给定的新鲜度，不自行计算阈值 |
| DataTable | data、columns、ariaLabel、getRowId?、initialSorting? | 基于 TanStack Table；支持列排序、空态、表格局部滚动；不内置分页和虚拟化 |
| EmptyState | title、description?、actionLabel?、onAction? | 无数据是正常业务状态，不显示为错误 |
| ErrorState | title?、description?、retryLabel?、onRetry? | 使用 alert 语义；重试行为由调用方注入 |
| LoadingState / Skeleton | title?、description?、variant?、count? | 提供可访问加载提示和骨架占位；尊重 reduced motion |

## 2. 数据状态与运行状态边界

### DataStatus

七态语义：

- available：当前数据可用。
- empty：请求成功但当前条件无记录。
- unavailable：当前数据能力尚未接入或不可提供。
- loading：正在请求或计算。
- error：请求或计算失败。
- stale：有数据，但已超过上游定义的新鲜度边界。
- unknown：无法确认当前数据状态。

workspace/DataStatus.tsx 保留兼容 re-export，现有页面不需要一次性迁移 import。来源、更新时间、版本和质量只来自调用方，不生成虚假元数据。

### RuntimeStatus

- workspace/RuntimeStatus.tsx 继续负责 /runtime/health 请求、轮询、错误处理、重试和浏览器会话授权。
- RuntimeStatusPanel 只接收 Props，不直接请求 API、不保存 Provider 状态。
- 服务健康、Center、Local TDX 和 Worker 状态独立展示，不与 DataStatus 七态混为一个状态模型。
- 配对码使用 password 输入，不在状态面板或日志中明文回显。

## 3. 金融数值约定

- 不自动推断币种、数量单位、价格口径、复权口径或百分比倍率。
- 需要币种格式时传入 ISO 4217 currency code，例如 CNY；需要数量单位时传入 股、手 等明确单位。
- 精度由业务字段契约决定，通过 decimals 显式指定；未指定时使用最多 6 位小数，不强制补零。
- 缺失值显示 — 或调用方提供的 emptyLabel，不将 null/NaN/Infinity 格式化为 0。
- PriceChange 的涨跌色使用 --qs-market-up / --qs-market-down / --qs-market-flat，不使用系统成功/失败色。
- 颜色之外仍需保留正负号和可访问文本，不能只靠红绿表达涨跌。

## 4. DataTable 边界

- 表格排序由 TanStack Table 提供；调用方负责定义列、格式化单元格和稳定行 ID。
- 容器提供局部横向/纵向滚动，表头 sticky；不对整个页面施加横向滚动。
- 本组件不默认开启虚拟化。大量行情/历史数据必须由业务页面根据数据规模组合现有 TanStack Virtual，不能把完整大数据集一次性渲染成 DOM。
- 本阶段不迁移 main.tsx 内现有报价虚拟表格，不更改其排序精度或金融计算逻辑。

## 5. 视觉与无障碍

- 所有新样式位于 CSS Modules，使用 DS-01 语义 Token。
- DataStatus 保留 role=status 和现有可访问名称契约；错误态使用 assertive live region。
- ErrorState 使用 role=alert；LoadingState 使用 role=status 和 aria-busy。
- DataTable 提供 aria-label、caption、列排序按钮和 aria-sort。
- Skeleton 对辅助技术隐藏；动效遵循 prefers-reduced-motion。
- RuntimeStatusPanel 继续通过原有工作区入口打开，不改变现有 API 请求和会话授权契约。

## 6. 验证入口

- Playwright：apps/web/tests/ui-smoke/design-system-data-feedback.spec.ts
- 命令：npm run test:ui-smoke --prefix apps/web
- 构建：npm run build --prefix apps/web
- Gallery：http://127.0.0.1:4173/?data-feedback-gallery=1
- 覆盖七态、来源/版本/质量、重试、金融格式、市场涨跌色、缺失值、表格排序/空态、反馈语义、RuntimeStatus 展示、主题和 1920 / 1440 / 1024 / 760 视口。
- Gallery 中的证券代码、价格、版本和时间全部为合成 fixture，不代表生产行情或真实账户。

## 7. 本阶段不包含

- 不迁移 Dashboard / Market / Research / Strategy 页面。
- 不重写 WorkspaceShell 和全局导航。
- 不改变 API / Provider / DEMO / API / Local 数据模式。
- 不改量化计算、排序精度、金融字段契约和真实数据服务。
- 不替换 TanStack Table / Virtual 或 Lightweight Charts。
