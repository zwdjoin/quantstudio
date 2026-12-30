# DS-05：Global Shell & Layout Templates

状态：实施中，PR #136
交互基线：NAVIGATION-LAYOUT-BASELINE.md
实现：apps/web/src/workspace/navigation.tsx、PageLayoutTemplates.tsx、WorkspaceShell.tsx

## 1. 结构

页面从上到下、从左到右采用以下布局：

1. 全局工具栏：唯一横跨应用宽度的顶部区域。
2. 工具栏下方立即左右分栏。
3. 左侧 Primary Navigation：持续纵向排列业务模块。
4. 右侧内容列：Secondary Navigation → Workspace Tabs → Page Template → 当前业务页面。
5. 底部状态栏继续全宽显示；Dock 和右侧属性面板仍由 WorkspaceShell 管理。

Secondary Navigation 不跨越 Primary Navigation，也不改变左侧一级导航的纵向连续性。

## 2. 导航注册表

navigationRegistry 是一级/二级导航的单一来源。每个模块包含稳定 module id、标签、图标、默认 section 和页面列表。

页面状态：
- active：当前有真实页面实现，展示为可操作二级入口。
- planned：规划中，保留配置但不展示为可点击入口。
- disabled：有页面但当前受权限/运行条件限制；后续接入时需显示原因。
- hidden：内部/实验入口，不显示给普通用户。

页面打开策略：
- singleton：同一模块同一页面类型只有一个工作标签。
- multi-instance：可通过不同 contextKey 创建多个实例；相同 contextKey 激活已有实例。
- reuse-by-context：同一业务对象复用已有标签，不同业务对象创建独立标签。

go(section, contextKey?) 根据注册表策略决定 tab identity。页面本身不负责维护全局导航状态。

当前 active 页面：
| 模块 | 二级入口 | 打开策略 |
|---|---|---|
| 工作台 | 市场总览 | Singleton |
| 行情 | 行情分析 | Reuse-by-context（instrumentId） |
| 研究中心 | 研究总览、标的筛选、指标研究、基本面研究 | Singleton |
| 策略实验室 | 策略开发、API 回测 | Singleton / Multi-instance |
| 验证中心 | 验证总览 | Singleton |
| 数据中心 | 数据运营 | Singleton |
| 资产中心、研究知识库、系统管理 | 暂无 active 页面 | 不展示虚假二级入口 |

## 3. 工作标签状态与兼容迁移

工作标签状态按 module id 分区：

- qs.workspace.tabsByModule
- qs.workspace.activeTabsByModule
- qs.workspace.closedTabsByModule

旧版状态首次迁移：
- qs.workspace.tabs → 根据 tab.section 分组。
- qs.workspace.activeTab → 放入所属模块的 activeTabs。
- qs.workspace.closed → 根据 tab.section 分组。

为了旧版本回滚兼容，应用仍会将当前活动模块写入原有 qs.workspace.tabs、activeTab 和 closed 镜像键。新版本以分区键为准。

切换一级模块时，只切换当前模块的 tab 集合和活动 tab，不清理其他模块状态。关闭模块内最后一个 tab 后保留该模块默认页面，不显示其他模块标签；最近关闭记录可恢复。

## 4. 页面布局模板

WorkspaceShell 根据当前模块选择一个主内容模板：

- OverviewLayout：工作台/组合概览，强调指标首屏可见和纵向内容管理。
- DataWorkspaceLayout：行情/证券详情，主图与数据区域可响应容器尺寸。
- ResearchWorkspaceLayout：筛选、因子和研究运行，允许研究表单与结果区域独立滚动。
- StrategyWorkspaceLayout：策略编辑和回测，避免小视口裁切运行状态和关键参数。
- StandardWorkspaceLayout：其他模块的兼容布局。

模板只约束 WorkspaceShell 主内容区域的尺寸、滚动和布局边界。业务组件、Service、数据源、量化计算和页面内部 Tabs 仍归原业务页面所有。

## 5. 尺寸与响应式

复用 DS-01 Token：
- Global toolbar：50px。
- Primary Navigation：184px 展开、60px 紧凑。
- Secondary Navigation：40px。
- Workspace Tabs：36px。

桌面保留现有展开态；首次在 1100px 及以下视口进入时默认使用紧凑态。用户主动切换后持久化 qs.workspace.navCollapsed。

二级导航单行显示，横向溢出只发生在 .secondary-navigation-viewport；支持滚动按钮、触控板/Shift+滚轮和方向键/Home/End。当前页面切换后自动进入可见区域。

## 6. 验证

专项测试：apps/web/tests/ui-smoke/navigation-layout.spec.ts。

覆盖模块切换、导航层级和对齐、planned 页面隐藏、模块级标签隔离、刷新恢复、导航折叠、二级导航横向滚动和键盘操作、四类页面模板，以及 1920/1672/1440/1280/1024/760 视口的文档级横向溢出。
