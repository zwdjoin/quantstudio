# QuantStudio Design System 建设方案

> 状态：DS-00 至 DS-04 已合并 main；DS-05 Global Shell & Layout Templates 实施中（PR #136）
> 基线：`main` / `51e9ed6c1b10e926c9823bb8d943667db96a4aa0`
> 前置交付：PR #127、PR #130 已合入 main
> 当前迁移原则：按 DS-01 至 DS-07 分阶段交付；保留现有前端框架和业务契约，不一次性重写业务页面。

## 1. 目标

建设一套服务于 **Professional Quantitative Research Workstation** 的统一设计系统，使 QuantStudio 的工作台、行情、研究、策略、数据和运行页面共享稳定的视觉语言、交互规则和组件契约，同时保留各业务工作区所需的专业布局。

本项目不是单纯建立一套颜色变量，也不是全面套用通用管理后台组件。设计系统必须同时覆盖：

1. 视觉基础：颜色、字体、间距、密度、边框、层级和主题。
2. 通用交互：按钮、表单、导航、弹窗、提示和状态反馈。
3. 数据呈现：金融数值、数据表格、指标、图表和数据质量。
4. 业务模式：行情、研究、回测、投资组合和数据管理。
5. 页面骨架：概览型、数据工作区、研究工作区和策略工作区。

## 2. 当前代码基线与事实

本方案基于 GitHub main 的代码静态检查。尚未在本阶段重新启动浏览器，因此以下是代码结构结论，不构成新的视觉验收结果。

| 项目 | 当前事实 | 对设计系统的影响 |
|---|---|---|
| 前端技术栈 | React 19.2、Vite 7.3、TypeScript 5.9 | 保留现有技术栈 |
| 图表 | `lightweight-charts` 5.3 | 先封装统一图表容器和主题/Resize 适配，不替换图表库 |
| 表格 | `@tanstack/react-table`、`@tanstack/react-virtual` | 优先抽取表格外观与行为规范，不重复实现表格引擎 |
| 主入口 | `apps/web/src/main.tsx` 同时包含应用装配、服务创建、路由分发及部分图表/表格逻辑 | 后续按职责渐进拆分；不在 Tokens 阶段重写入口 |
| 样式入口 | `style.css` 与 `workspace-layout.css` | 需要建立 Token 层和样式作用域边界 |
| 工作区壳 | `WorkspaceShell.tsx` + `layouts.ts` | 保留为全局工作站框架的现有基础 |
| 数据状态 | `DataStatus.tsx` 已有 available/empty/unavailable/loading/error/stale/unknown 七态及测试 Harness | 作为状态组件的首批标准化对象 |
| 数据模式 | DEMO、API、Local TDX 等视图/Service 并存 | 组件只接收数据和状态，不自行切换数据源 |
| 视觉基准 | `docs/ui/references/` 已归档 Dashboard、Market、Strategy 三张高保真参考图 | 继续作为这三个核心页面的视觉基准，不用运行截图替代原图 |
| 设计规范 | `docs/engineering/UI_UX_DESIGN_GUIDELINES.md` 已有 UI/UX 研发原则和 Design System 概念 | 本目录细化工程规范，不另建冲突的原则体系 |

### 2.1 已发现的建设缺口

- 现有 `--qs-*` Token 已有初步定义，但覆盖面不足，部分样式仍使用硬编码颜色、尺寸和局部主题覆盖。
- `style.css` 仍承载大量全局标签选择器（例如 header、nav、main、footer）和跨页面规则，局部业务组件容易受到级联影响。
- `workspace-layout.css` 已承载部分响应式与修复规则，但布局规则分布在多个样式位置。
- `main.tsx` 同时引入 DEMO/API/Local 工作区组件；部分页面因模式不同而使用不同 View。设计系统需要统一组件契约，但不应强制将不同业务能力合并成同一页面实现。
- 图表和表格能力已存在，但尚未形成统一的通用视觉/生命周期封装边界。
- `apps/web/package.json` 未包含 Storybook 或专用组件测试框架；当前可复用 Playwright 和 DataStatus 测试 Harness。

## 3. 设计方向

### 3.1 产品定位

**Modern Professional Quantitative Workstation**：专业金融终端的信息密度 + 现代桌面 SaaS 的视觉清晰度 + QuantStudio 自身的量化研究工作流。

### 3.2 设计原则

1. **任务优先**：布局围绕证券观察、研究、策略验证、组合分析和数据管理任务。
2. **高信息密度但可读**：优先展示关键数据和高频操作，不用缩小字体或过度嵌套卡片挽救布局。
3. **数据诚实**：DEMO、合成验证、真实 API、Local 数据、空、过期和错误状态清晰区分。
4. **组件一致，页面有别**：统一导航、字体、控件、状态和间距；允许不同业务工作区采用不同区域比例。
5. **数值可读**：金融数值使用等宽数字/Tabular Numbers；明确单位、精度、正负号和缺失值。
6. **A 股默认语义**：中国 A 股默认红涨绿跌；市场涨跌色与系统成功/错误状态色必须分开建模。
7. **桌面优先、窄屏降级**：宽屏提供多面板效率，窄屏保留核心操作并折叠次要面板，不裁切关键操作。
8. **可访问与可键盘操作**：控件有可见焦点、语义标签、禁用态和合理对比度。

### 3.3 主题策略

- 默认主题建议为 Dark；保留 Light。
- 两种主题必须使用同一组语义 Token，禁止组件内分别写两套硬编码颜色。
- 主题切换和持久化沿用现有工作区偏好机制。
- A 股市场颜色默认红涨绿跌；未来其他市场可通过市场配色策略切换，不能把市场涨跌直接绑定到通用 success/danger。

## 4. 目标架构

按职责分为五层：

1. **Foundation Tokens**：颜色、排版、间距、尺寸、圆角、边框、阴影、层级、动效和断点规范。
2. **Primitive Components**：Button、Input、Select、Badge、Tabs、Dialog、Tooltip 等。
3. **Data & Feedback Components**：DataStatus、Metric、DataTable、ChartContainer、EmptyState、ErrorState 等。
4. **Quantitative Domain Components**：QuoteHeader、KLineWorkspace、FactorTable、BacktestSummary、DataSourceCard 等。
5. **Page Templates**：Overview、Data Workspace、Research Workspace、Strategy Workspace。

建议代码目标结构见 [COMPONENT-INVENTORY.md](./COMPONENT-INVENTORY.md) 和 [UI-MIGRATION-ROADMAP.md](./UI-MIGRATION-ROADMAP.md)。这是目标组织方式，不要求一次性搬迁现有文件。

全局导航与工作区布局已经形成产品确认基线，详见 [NAVIGATION-LAYOUT-BASELINE.md](./NAVIGATION-LAYOUT-BASELINE.md)。该基线明确左侧一级导航、模块动态二级横向导航、模块独立工作标签和页面内部标签的职责边界；DS-05 必须按此实现。

## 5. 全局导航与工作区布局基线

已确认采用统一的四层导航/工作区模型：左侧一级业务模块导航、顶部工具栏下方的动态二级横向导航、按一级模块独立管理的工作标签，以及页面内部自有标签/面板。二级导航超出可用宽度时只在自身容器内横向滚动，不换行，不造成页面主体横向溢出。

页面入口、标签实例和页面内部视图必须分离建模。未实现页面不得作为虚假的可点击导航入口；不同模块的工作标签和上下文在模块切换时必须保留。完整交互、状态模型、响应式规则和验收清单以 [NAVIGATION-LAYOUT-BASELINE.md](./NAVIGATION-LAYOUT-BASELINE.md) 为准。

## 6. 四种页面模板

| 模板 | 典型页面 | 核心结构 |
|---|---|---|
| Overview Layout | 工作台、组合概览 | 指标摘要 + 主图表 + 任务/自选/提醒 |
| Data Workspace | 行情、证券详情 | 证券列表 + 主图/数据区 + 属性详情 + 底部信息 |
| Research Workspace | 股票筛选、因子研究 | 条件配置 + 结果表格 + 研究上下文/诊断 |
| Strategy Workspace | 策略实验室、回测 | 策略目录 + 编辑/配置区 + 参数区 + 运行结果/Dock |

模板只定义区域职责、响应式和交互约定，不强迫每个页面显示相同卡片或相同列数。

## 7. 样式工程规则

- 全局样式只保留 Reset、字体基线、主题变量和必要的应用根节点规则。
- 禁止对 `header`、`main`、`nav`、`footer`、`.active` 等宽泛选择器定义页面布局/状态外观。
- 新组件优先使用 CSS Modules；现有全局样式按组件迁移，不在本阶段一次性重写。
- Token 采用语义命名；组件只引用语义 Token，不直接引用原始色值。
- 页面布局规则集中在模板/页面样式内，避免跨页面覆盖。
- 图表主题从统一 Token 映射到 Lightweight Charts options；图表容器负责 ResizeObserver/销毁和空状态，但数据请求仍由 Service/页面编排。
- Z-index 采用命名层级，避免弹窗、下拉、Tooltip 各自随意设置数值。
- 响应式优先采用 CSS Grid/Flex 和局部滚动；关键视口保留现有审计矩阵 1920、1672、1440、1280、1024。

## 8. 数据和组件边界

统一的数据展示组件接收显式 Props，例如状态、来源、更新时间、版本、质量和数据本身。组件不得直接创建 API Service、调用 Provider 或自行决定 DEMO/API 回退。

推荐边界：

`Page / Feature → Domain Component → Primitive Component`

数据边界：

`Page / Feature → Service Contract → Demo / API / Local Adapter`

设计系统只处理展示、交互和状态反馈，不改变量化计算、数据 Provider、API 契约或策略执行逻辑。

## 9. 质量门槛

- Tokens：深浅主题覆盖一致，无新增散落硬编码色值。
- 基础组件：默认、hover、focus、active、disabled、loading、error 等适用状态可验证。
- 数据组件：七种 DataStatus 状态保留并验证。
- 图表：主题切换、容器 Resize、卸载清理、无数据和错误状态通过。
- 表格：排序、筛选、列宽、空态、局部滚动和虚拟滚动通过。
- 页面：核心视口无裁切、无意外横向溢出，原型对照差异有记录。
- 工程：现有 Build、Smoke、Business E2E 不退化；新组件有独立验证入口。
- 数据：不把合成测试或 DEMO 数据描述成生产行情。

## 10. 阶段范围

DS-00 至 DS-03 已通过 PR #131 / #132 / #133 / #134 合并 main。DS-04 正在建设 Lightweight Charts 生命周期/主题容器、周期与指标工具栏、图例，以及 QuoteHeader、FactorTable、BacktestSummary 等量化领域展示组件，并提供独立 Gallery 与 Playwright 专项测试。本阶段不迁移业务页面、不改变 API/Provider 契约或量化逻辑。组件 API 见 [PRIMITIVE-COMPONENTS.md](./PRIMITIVE-COMPONENTS.md)、[DATA-FEEDBACK-COMPONENTS.md](./DATA-FEEDBACK-COMPONENTS.md) 和 [CHART-DOMAIN-COMPONENTS.md](./CHART-DOMAIN-COMPONENTS.md)，后续按 [UI-MIGRATION-ROADMAP.md](./UI-MIGRATION-ROADMAP.md) 独立交付。

## 11. 相关现有资料

- [UI/UX 研发规范](../../engineering/UI_UX_DESIGN_GUIDELINES.md)
- [高保真视觉参考索引](../references/README.md)
- [已确认的全局导航与布局基线](./NAVIGATION-LAYOUT-BASELINE.md)
- [Token Migration Inventory](./TOKEN-MIGRATION-INVENTORY.md)
- [UI 第一轮修复报告](../../quality/UI-ROUND1-REPAIR.md)
- [WorkspaceShell](../../../apps/web/src/workspace/WorkspaceShell.tsx)
- [页面布局配置](../../../apps/web/src/workspace/layouts.ts)
- [DataStatus](../../../apps/web/src/workspace/DataStatus.tsx)
- [前端依赖](../../../apps/web/package.json)
