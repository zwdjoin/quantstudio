# QuantStudio Design System 迁移路线图

> 状态：DS-00 至 DS-08 已合并 main；下一阶段聚焦 Local TDX 数据中心入口与本地 Raw 工作流
> 起点：Foundation Planning 文档完成后
> 代码基线：main `bde949b7f5d452bd7d1572c182b0c7c1218d370d`（PR #140 / DS-08 合并）
> 目标：渐进式建立设计系统，保留已验证业务能力，避免一次性重写全站。

## 1. 执行原则

1. 每个阶段使用独立分支/PR，保持主线可构建。
2. 先 Token，再基础组件，再数据/量化组件，再页面迁移。
3. 不修改量化引擎、Provider、金融计算或既有 API 契约。
4. DEMO/API/Local 模式使用相同视觉组件；数据能力差异由 Service 和状态 Props 表达。
5. 优先复用 WorkspaceShell、DataStatus、Lightweight Charts、TanStack Table/Virtual。
6. 先迁移试点页面，不以一次性目录搬迁为目标。
7. 每阶段保留截图、测试和差异记录；已完成页面不得因后续组件升级退化。

## 2. 阶段总览

| 阶段 | 建议 PR | 范围 | 主要交付 | 退出条件 |
|---|---|---|---|---|
| DS-00 | 当前规划 PR | 资产盘点、Token/组件规范、路线图 | 本目录四份规划文档 | 设计方向和迁移边界明确 |
| DS-01 | Token Foundation | 语义 Token、主题映射、基础样式边界 | Token CSS、主题验证 Harness、旧值迁移清单 | 已合并 PR #132；合并前及 main post-merge CI 均通过 |
| DS-02 | Primitive Components | Button、Input、Select、Badge、Tabs、Dialog 等 | 基础组件库、Gallery、Props/状态规范、Playwright | 已合并 PR #133，main `298e4f4`；CI 与浏览器验收通过 |
| DS-03 | Data & Feedback | DataStatus、RuntimeStatus、Metric、FinancialValue、DataTable、Empty/Error/Loading | 数据展示组件、RuntimeStatus 展示层、Gallery、Playwright | 已合并 PR #134，main `10bed21`；合并前完整 CI 通过，合并后独立后端验收有 1 项 M21 Worker 偶发失败（与 UI 无关） |
| DS-04 | Chart Foundation & Domain Components | ChartContainer、ChartToolbar、ChartLegend、QuoteHeader、FactorTable、BacktestSummary | 图表生命周期/主题基础设施、量化领域展示组件、独立 Gallery、Playwright | 已合并 PR #135，main `51e9ed6`；合并后 Run 475：UI Smoke 49/49、Business E2E 9/9、CI 40/40 通过 |
| DS-05 | Global Shell & Layout Templates | 一级/二级导航、模块工作标签、Overview/Data/Research/Strategy 模板 | PR #136 已合并：统一导航注册表、模块级标签状态、页面布局模板、Playwright | 已合并 main `0ae9549`；合并前 CI 40/40 通过，合并后 CI 独立运行中 |
| DS-06 | Pilot Migration | 工作台、行情、策略实验室 | 三个核心页面迁移 | 已合入 main（PR #137），作为后续迁移基线 |
| DS-07A | Research Center Migration | DEMO 条件选股、API 版本化筛选、因子与策略研究 | 统一研究页头、数据上下文、Token 样式和 E2E 断言 | 已合并 PR #138，merge commit `9f1a393c` |
| DS-07B | Remaining Migration | QC、数据中心、运行状态及独立筛选/指标页面 | 共享工作区页头、Token 样式和上下文 E2E | 已合并 PR #139，merge commit `9a3590ae`；主干 CI 6/6 通过 |
| DS-08 | Cross-workspace Business Integration | 工作台、行情、研究、策略、QC、数据中心 | 完成研究→策略→QC 和数据中心导入→行情交接；校验证券、数据版本、PIT 和证券有效日期上下文贯通 | 已合并 PR #140，merge commit `bde949b7`；CI 6/6、UI Business E2E 14/14 通过 |

## 3. DS-01：Token Foundation

### 当前实现内容

- 已新增 `apps/web/src/design-tokens.css`，建立 Primitive / Semantic / Component 三层 Token。
- 已新增 Dark / Light 主题映射，区分 A 股市场涨跌色与系统状态色。
- 已建立字体、字号、行高、字重、4px 间距、圆角、控件高度、边框、阴影、Z-index、动效和布局尺寸 Token。
- 已保留旧版 `--qs-*` 变量作为兼容别名；现有 `qs.theme` 持久化机制不变。
- 已增加 Playwright Smoke 专项测试，验证主题变量、旧别名、市场/系统语义隔离和浅色主题持久化。
- 已建立 [TOKEN-MIGRATION-INVENTORY.md](./TOKEN-MIGRATION-INVENTORY.md)，记录硬编码现状和后续迁移顺序。

### 范围

- 建立 Primitive / Semantic / Component 三层 Token 命名。
- 完成 Dark / Light 主题映射。
- 拆分背景、文字、边框、品牌、系统状态、市场涨跌、图表序列颜色。
- 建立字体、数字、间距、圆角、边框、阴影、Z-index、动效 Token。
- 为全局样式建立边界：Reset 和根节点样式保留；新业务布局不得使用宽泛标签选择器。
- 盘点旧 `style.css` 中硬编码颜色和尺寸，逐类迁移，不进行一次性重写。

### 不包含

- 不迁移业务页面。
- 不更换 CSS 技术或引入 Tailwind。
- 不更换图表/表格库。
- 不改变服务/数据层。
- 不把市场涨跌色和系统状态色合并。

### 验收

- 1920×1080、1440×900、1024×768 至少覆盖深浅主题。
- 三张正式参考图的主要背景、边框、文字和强调色完成并列评审。
- A 股默认红涨绿跌；系统成功/错误颜色语义独立。
- 当前主题偏好持久化兼容。
- `npm run build --prefix apps/web`、`npm run test:ui-smoke --prefix apps/web` 通过。
- 新增 Token 有深浅主题浏览器断言；视觉值冻结前必须补充 1920×1080、1440×900、1024×768 的实际截图评审。
- 本阶段不要求一次性替换所有业务 CSS 字面量；按迁移盘点分阶段清理。

## 4. DS-02：Primitive Components

### 当前实现（PR #133）

- 新增 `apps/web/src/design-system/primitives/`：Button、IconButton、TextInput、NumberInput、SearchInput、Select、Checkbox、RadioGroup、Switch、Badge、Tag、Tabs、Tooltip、Popover、Dialog、Drawer。
- 样式使用 CSS Modules，视觉参数使用 DS-01 Tokens；不引入新的 UI 框架或依赖。
- 新增内部 Gallery：`/?design-system-gallery=1`，不进入产品主导航、不请求业务 API。
- 新增 Playwright 专项覆盖组件状态、表单、键盘导航、浮层、Dialog/Drawer、主题切换和多视口截图。
- API/状态/无障碍规范见 [PRIMITIVE-COMPONENTS.md](./PRIMITIVE-COMPONENTS.md)。

### 原定范围：

- Button / IconButton
- Input / NumberInput / SearchInput
- Select
- Checkbox / Radio / Switch
- Badge / Tag
- Tabs
- Tooltip / Popover
- Dialog / Drawer

每个组件需说明：
- Props 和默认值。
- 尺寸/密度变体。
- hover、focus-visible、active、disabled、loading 等适用状态。
- 键盘交互和 aria 语义。
- Token 使用。
- 独立 Harness 和测试入口。

不建议直接引入大型组件库。基于现有 HTML 控件和 React 代码封装，只有发现明确能力缺口时再评估第三方依赖。

## 5. DS-03：Data & Feedback Components

### 当前实现（feature/design-system-data-feedback）

- 新增 apps/web/src/design-system/data-display/：DataStatus、RuntimeStatusPanel、MetricCard、MetricGroup、FinancialValue、PriceChange、Timestamp、DataFreshness、DataTable、EmptyState、ErrorState、LoadingState、Skeleton。
- workspace/DataStatus.tsx 保留兼容导出，现有七态和调用方式不变；组件视觉样式改为 CSS Modules + 语义 Token。
- workspace/RuntimeStatus.tsx 继续负责 API 健康检查、轮询、重试和会话授权；纯展示层抽到 RuntimeStatusPanel，不把数据请求塞进组件库。
- DataTable 基于现有 TanStack Table，负责通用表格语义、排序和局部滚动；不重复实现虚拟化，超大数据集继续由业务层组合 TanStack Virtual。
- 新增内部 Gallery：/?data-feedback-gallery=1，全部使用明确标记的合成 fixture，不调用 API/Provider。
- 专项测试：apps/web/tests/ui-smoke/design-system-data-feedback.spec.ts。
- 组件 API、金融数值规则、数据来源约束和测试说明见 DATA-FEEDBACK-COMPONENTS.md。

### 设计边界

先统一已有 DataStatus 和 RuntimeStatus，不重新造一个万能 Status 组件。

重点建设：
- DataStatus：available / empty / unavailable / loading / error / stale / unknown。七态名称和现有调用保持兼容。
- RuntimeStatus：服务连接、认证、后台能力和服务运行状态。
- MetricCard / MetricGroup。
- FinancialValue / PriceChange。
- DataTable / TableToolbar / ColumnMenu。
- EmptyState / ErrorState / LoadingState / Skeleton。
- PageHeader / PageToolbar。

验收要覆盖数据来源、更新时间、版本、质量、单位、精度、缺失值和重试语义。

## 6. DS-04：Chart Foundation 与量化业务组件

### 当前实现（feature/design-system-chart-domain）

- 新增 `apps/web/src/design-system/charts/`：ChartContainer、ChartToolbar、ChartLegend。
- ChartContainer 统一 Lightweight Charts 5 实例创建/销毁、ResizeObserver 尺寸更新、根节点主题变化监听和语义 Token → chart options 映射；数据状态复用 DS-03 DataStatus。
- ChartContainer 通过 `onReady(chart)` 将图表 API 交给调用方；不持有 Service、不请求行情、不计算指标。调用方通过 `onDispose` 清理额外订阅。
- ChartToolbar 使用 DS-02 Button / Select；周期、指标选项均由调用方传入，不内置数据周期能力。
- ChartLegend 支持显式颜色、单位、数值和可选序列开关。
- 新增 `apps/web/src/design-system/domain/`：QuoteHeader、FactorTable、BacktestSummary。FactorTable 复用 DS-03 DataTable，BacktestSummary 复用 MetricGroup / MetricCard。
- 新增内部 Gallery：`/?chart-domain-gallery=1`，仅使用固定合成 K 线、因子和回测样本，不请求 API / Provider。
- 新增专项测试：`apps/web/tests/ui-smoke/design-system-chart-domain.spec.ts`。
- 本阶段不把现有 MarketChart / PrototypeMarketView / ExperimentalMarketView 一次性迁移到新容器；保留既有数据与指标逻辑，先验证基础设施，再在 DS-06 试点迁移时逐步接入。

### Chart Foundation

基于现有 `lightweight-charts`，封装：
- ChartContainer：容器尺寸、主题、加载/空/错误状态。
- ChartToolbar：周期、指标和图表操作入口。
- ChartLegend：序列名称、单位和颜色。
- 生命周期：初始化、ResizeObserver、数据更新、卸载清理。

不将 Service 请求强行放入 ChartContainer；数据由业务页面/Service 提供。

### Domain Components

首批展示组件：
1. QuoteHeader：证券身份、市场、价格、涨跌、来源和新鲜度。
2. FactorTable：因子值、权重、描述和排序，缺失值保持缺失。
3. BacktestSummary：回测指标摘要，数值单位/精度由调用方显式提供。

SecurityPicker、WatchlistTable、KLineWorkspace、VolumePanel、IndicatorPanel、EquityCurve、DrawdownPanel 和 TradeTable 留待真实页面复用场景明确后再抽取，避免提前复制业务逻辑。

### Chart Foundation

基于现有 `lightweight-charts`，封装：
- ChartContainer：容器尺寸、主题、加载/空/错误状态。
- ChartToolbar：周期、指标和图表操作入口。
- ChartLegend：序列名称、单位和颜色。
- 生命周期：初始化、ResizeObserver、数据更新、卸载清理。

不将 Service 请求强行放入 ChartContainer；数据由业务页面/Service 提供。

### Domain Components

优先顺序：
1. QuoteHeader / SecurityPicker / WatchlistTable。
2. KLineWorkspace / VolumePanel / IndicatorPanel。
3. FactorTable / FactorSummary / FactorFilter。
4. BacktestSummary / EquityCurve / DrawdownPanel / TradeTable。
5. DataSourceCard / DatasetTable / QualitySummary / JobStatus。

只有出现稳定复用场景后才抽取，避免过度抽象。

## 7. DS-05：全局导航、工作空间与页面布局模板

### 7.0 已合并实现（PR #136，main `0ae9549`）

- 新增 apps/web/src/workspace/navigation.tsx：一级模块/二级页面统一注册表，保留 active / planned / disabled / hidden 状态和 Singleton / Multi-instance / Reuse-by-context 打开策略。
- 新增 PrimaryNavigation 与 SecondaryNavigation：一级导航始终左侧纵向排列；二级导航仅在右侧内容列，40px 单行高度，横向溢出只发生在自身容器。
- 二级导航只展示 active 页面；planned 页面留在注册表，不生成伪造的可点击入口。
- 工作标签、活动标签和最近关闭标签按一级模块分区，使用 qs.workspace.tabsByModule、activeTabsByModule、closedTabsByModule 持久化；首次加载自动从旧版平铺键迁移，并继续写兼容镜像键。
- 行情页按 instrumentId 使用 Reuse-by-context；API 回测页注册 Multi-instance 策略，支持调用方提供 contextKey。
- 新增 PageLayoutTemplates.tsx：OverviewLayout、DataWorkspaceLayout、ResearchWorkspaceLayout、StrategyWorkspaceLayout 和 StandardWorkspaceLayout。WorkspaceShell 根据当前模块注入，不重写业务页面。
- 新增 workspace-navigation.css，采用 DS-01 布局 Token：Toolbar 50px、一级导航 184/60px、二级导航 40px、工作标签 36px。
- 新增 apps/web/tests/ui-smoke/navigation-layout.spec.ts，覆盖模块切换、标签隔离/恢复、持久化、导航滚动/键盘、页面模板和响应式。

### 7.1 全局导航与工作标签（产品已确认）

以 [NAVIGATION-LAYOUT-BASELINE.md](./NAVIGATION-LAYOUT-BASELINE.md) 为唯一详细交互基线，关键决策如下：

- 左侧纵向一级导航负责业务模块切换，优先采用紧凑宽度（展开态目标 176–184px，原则上不超过 192px；紧凑图标态约 56–64px，具体默认行为以产品后续确认和可用性验证为准）。
- 全局工具栏下方、工作标签栏上方增加二级横向导航，随当前一级模块动态切换；目标高度约 38–42px，采用轻量文字导航和 active indicator。
- 二级导航单行显示，溢出时在自身容器内横向滚动，不换行、不造成主体横向溢出。
- 工作标签按一级模块独立管理；切换模块保留各模块标签、活动标签和工作上下文。
- 页面内部标签/面板由当前页面实例管理，与全局工作标签分离。
- 页面注册表区分 active/planned/disabled/hidden；未实现页面不得作为虚假可点击入口。
- 复用现有 WorkspaceShell 和持久化能力，先审计状态结构，再增量迁移，不另建第二套 Shell。

### 7.2 页面布局模板

### OverviewLayout
- 面向工作台和组合概览。
- 核心指标首屏可见。
- 辅助任务、提醒和研究动态使用次级区域。

### DataWorkspaceLayout
- 面向行情和证券详情。
- 证券列表、主图/主数据、属性详情、底部扩展信息。
- 侧栏可收起，图表响应容器尺寸变化。

### ResearchWorkspaceLayout
- 面向筛选、因子和研究运行。
- 配置区、结果区、研究上下文/诊断。
- 表单响应式网格，结果表局部滚动。

### StrategyWorkspaceLayout
- 面向策略编辑和回测。
- 策略目录、编辑/规则、参数、结果和运行反馈。
- 小视口折叠次级区，不能裁切执行状态和关键参数。

WorkspaceShell 继续负责全局工作站框架；页面模板只负责主内容区域布局。

## 8. DS-06：三个核心页面试点

### 8.1 工作台
- 对照 `docs/ui/references/dashboard.png`。
- 使用 OverviewLayout。
- 统一指标卡、行情分布、趋势图、自选表、任务/告警面板。
- DEMO 与 API 数据模式只替换数据源和状态，不替换整体布局。

### 8.2 行情
- 对照 `docs/ui/references/market-analysis.png`。
- 使用 DataWorkspaceLayout。
- 统一 QuoteHeader、WatchlistTable、ChartContainer、MarketToolbar、FinancialValue。
- Local TDX 的能力状态与 API/DEMO 数据来源必须明确。

### 8.3 策略实验室
- 对照 `docs/ui/references/strategy-lab.png`。
- 使用 StrategyWorkspaceLayout。
- 统一 StrategyHeader、ParameterPanel、BacktestSummary、EquityCurve、DrawdownPanel 和结果表。
- DEMO 模拟与 API 回测结果保持相同信息结构，但明确标注来源和能力限制。

## 9. 测试与验收策略

### 现有命令必须保留

- `npm run build --prefix apps/web`
- `npm run test:ui-smoke --prefix apps/web`
- `npm run test:ui-business --prefix apps/web`

PR 需要运行与改动相关的组件 Harness、浏览器和业务回归。Smoke/Business 当前通过不意味着新组件自动合格。

### 新增测试类型

| 类型 | 验证内容 |
|---|---|
| Token Harness | 两种主题、颜色语义、焦点/边框对比 |
| Component Harness | 组件所有状态、键盘和焦点行为 |
| Visual Regression | 固定视口、主题、合成 fixture 和原型对照 |
| Chart Lifecycle | Resize、主题更新、卸载、重复挂载、无数据和错误 |
| Table Behavior | 排序、筛选、列宽、局部滚动、虚拟列表 |
| Cross-workspace E2E | 工作台→行情→研究→策略的证券/版本上下文连续 |

### 导航与工作标签专项验收

- 一级模块切换后，二级导航项正确更新。
- 二级导航横向溢出只滚动自身容器，当前项自动进入可视区域。
- 每个一级模块的工作标签、活动项和页面内部状态独立保留。
- Singleton、Multi-instance、Reuse-by-context 页面打开策略正确。
- 刷新/重启后按设计恢复各模块标签状态。
- 1024、1280、1440、1672、1920 视口无导航裁切。
- 各视口记录一级导航宽度、顶部导航总高度、图表绘图区/表格可视行数/编辑器可视面积，证明紧凑导航确实释放业务空间。
- 紧凑化不得牺牲文字可读性、键盘可访问性或最小交互目标。

### 视觉回归原则

- 固定浏览器版本、字体环境、视口、主题和 fixture。
- 仅使用明确标记的 DEMO/合成数据。
- 关键页面截图与正式原型并列评审。
- 像素差异作为定位线索，不能替代设计判断。
- 不因截图存在少量动态/字体差异而放宽业务断言。

## 10. PR 交付模板

每个 DS PR 必须说明：

1. 本次新增/变更 Token 或组件。
2. 组件消费者和页面范围。
3. 明确不在本 PR 中改动的业务边界。
4. 变更前后截图（固定视口/主题/数据状态）。
5. 组件/浏览器/业务测试结果。
6. 可访问性和响应式验证。
7. 遗留差异及后续 Backlog。
8. 与 main 的兼容性和回滚方式。

## 11. 风险与控制

| 风险 | 控制措施 |
|---|---|
| 全局 Token 替换导致整站颜色回归 | 先引入语义 Token，再按组件迁移，逐 PR 截图 |
| 组件抽象过度 | 以复用场景为抽取依据，不以目录数量为目标 |
| DEMO/API 页面分叉继续扩大 | 数据源通过 Service，页面结构/视觉组件共享 |
| 图表 Resize 或生命周期回归 | 独立 Chart Harness + Playwright 生命周期测试 |
| 表格抽象破坏虚拟滚动 | 保留 TanStack 引擎，先抽外观/配置层 |
| 视觉验收只看截图生成成功 | 必须与三张原始参考图逐区并列评审 |
| 引入 Storybook 增加维护负担 | 前两阶段先复用 Vite + Playwright Harness，再根据团队需要评估 |

## 12. 进入 DS-01 的前置检查

- [x] 全局导航与工作空间布局决策已由产品确认，详见 [NAVIGATION-LAYOUT-BASELINE.md](./NAVIGATION-LAYOUT-BASELINE.md)。
- [ ] PR #127、#130 已合入 main（已满足）。
- [ ] 工作区干净、main 基线已更新。
- [ ] 记录当前主题/布局截图作为 DS-01 前基线。
- [ ] 核对三张正式参考图可访问。
- [x] DS-01 仅新增 Token 层、兼容映射和专项测试，不夹带页面重构。
- [ ] 深浅主题截图评审通过后冻结初始色值。


## 13. DS-08：跨模块业务集成

### 目标

在 DS-07 页面迁移完成后，验证模块之间通过产品已有业务操作完成上下文交接，而不只验证导航可以打开目标页面。

### 本阶段切片

- 工作台选中 API 证券后，进入行情并确认证券、数据版本和 PIT。
- 数据中心执行文件预览、显式确认发布；导入回执生成的新版本必须重新验证证券主数据，并自动进入行情工作区，行情请求使用新版本、导入证券和导入 PIT。
- 预览阶段与发布阶段在界面文案中明确区分，避免将预览误认为已经写入数据中心。
- 研究中心执行版本化筛选并创建研究运行快照。
- 使用“用当前证券打开策略工作台”操作进入策略实验室；不得在测试中手工重新填写证券和版本来掩盖上下文交接缺失。
- 执行回测后，使用“在 QC 查看此证券版本”操作进入 QC；检查页头、表单和质量报告请求仍绑定同一证券、版本及 PIT；证券主数据恢复必须使用研究选择的有效日期。
- 保留明确的合成数据标记；本阶段不将合成质量报告解释为真实数据准入。

### 验收约束

- Playwright Business E2E 使用现有本地合成 API fixture，优先走用户可见按钮和表单。
- 断言 WorkspaceShell、页面页头、目标表单及实际请求中的 instrument ID、version、as_of 一致。
- 既有 HTTP 集成测试继续负责后端持久化、快照复现和重启恢复；不复制第二套后端测试环境。
- 不修改研究算法、回测计算、数据来源授权、PIT 规则、Provider 或 API 契约。


### DS-08 实施结果

- [x] 工作台→行情→研究→策略→QC 业务交接保持证券、版本和 PIT 上下文。
- [x] 数据中心导入预览与显式发布分离；发布后按新版本恢复证券主数据并进入行情。
- [x] UI Business E2E 14/14；CI 6/6；合并后 main CI 6/6。
- [x] PR #140 已合入 main，merge commit `bde949b7`。
