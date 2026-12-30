# QuantStudio Design Tokens 规范（提案）

> 状态：DS-01 已落地初始 Token CSS；候选色值仍待参考图与浏览器截图评审后冻结
> 适用范围：`apps/web` 的主题、基础组件、数据组件和量化图表
> 原则：保留现有视觉基调，先语义化和补齐 Token，不在本规范阶段批量改写 CSS。

## 1. Token 分层

采用三层命名：

1. **Primitive**：原始色板/尺寸，例如 `blue-500`、`space-4`。
2. **Semantic**：产品语义，例如 `bg-app`、`text-primary`、`market-up`。
3. **Component**：组件语义，例如 `button-primary-bg`、`table-row-selected-bg`。

组件和页面只能依赖 Semantic / Component Token。Primitive 只用于定义语义 Token，避免页面直接使用色板值。

## 2. 命名约定

CSS 变量统一以 `--qs-` 开头：

| 类别 | 命名示例 |
|---|---|
| 背景 | `--qs-bg-app`、`--qs-bg-panel`、`--qs-bg-elevated` |
| 文字 | `--qs-text-primary`、`--qs-text-secondary`、`--qs-text-muted` |
| 边框 | `--qs-border-subtle`、`--qs-border-default`、`--qs-border-strong` |
| 品牌 | `--qs-accent-primary`、`--qs-accent-hover`、`--qs-focus-ring` |
| 状态 | `--qs-status-success`、`--qs-status-warning`、`--qs-status-danger`、`--qs-status-info` |
| 行情 | `--qs-market-up`、`--qs-market-down`、`--qs-market-flat` |
| 间距 | `--qs-space-1` 至 `--qs-space-12` |
| 圆角 | `--qs-radius-xs` 至 `--qs-radius-xl` |
| 字体 | `--qs-font-ui`、`--qs-font-mono`、`--qs-font-size-*` |
| 层级 | `--qs-z-sticky`、`--qs-z-dropdown`、`--qs-z-overlay`、`--qs-z-modal`、`--qs-z-toast` |

## 3. 颜色语义

以下值是基于当前 `style.css` 已有颜色的整理提案，不是最终视觉验收结果。DS-01 应在真实页面和参考图上验证后再冻结。

### 3.1 Dark Theme 候选值

| Token | 候选值 | 用途 |
|---|---|---|
| `--qs-bg-app` | `#080F19` | 应用最底层背景 |
| `--qs-bg-panel` | `#0C1420` | 页面主面板 |
| `--qs-bg-elevated` | `#101B2A` | 卡片/次级面板 |
| `--qs-bg-hover` | `#17283B` | 悬停背景 |
| `--qs-bg-selected` | `#1C3550` | 选中项背景 |
| `--qs-text-primary` | `#C4D0DD` | 正文/主要数据 |
| `--qs-text-secondary` | `#9AAEC2` | 次级说明 |
| `--qs-text-muted` | `#7D91A6` | 辅助/弱化信息 |
| `--qs-border-default` | `#223247` | 面板和控件边框 |
| `--qs-accent-primary` | `#6EA8EF` | 品牌强调、焦点和链接 |
| `--qs-market-up` | `#ED626B` | A 股上涨 |
| `--qs-market-down` | `#32B992` | A 股下跌 |
| `--qs-market-flat` | `#8B9AAA` | 平盘/无方向 |
| `--qs-status-success` | `#43B88E` | 系统操作成功 |
| `--qs-status-warning` | `#D5A85B` | 警告 |
| `--qs-status-danger` | `#E06A73` | 错误/危险操作 |
| `--qs-status-info` | `#6EA8EF` | 信息提示 |

### 3.2 Light Theme 候选值

| Token | 候选值 | 用途 |
|---|---|---|
| `--qs-bg-app` | `#E8EEF4` | 应用最底层背景 |
| `--qs-bg-panel` | `#F5F8FB` | 页面主面板 |
| `--qs-bg-elevated` | `#DCE6EF` | 卡片/次级面板 |
| `--qs-bg-hover` | `#EAF0F5` | 悬停背景 |
| `--qs-bg-selected` | `#C8DCEB` | 选中项背景 |
| `--qs-text-primary` | `#263A4D` | 正文/主要数据 |
| `--qs-text-secondary` | `#486178` | 次级说明 |
| `--qs-text-muted` | `#526B82` | 辅助/弱化信息 |
| `--qs-border-default` | `#BAC9D7` | 面板和控件边框 |
| `--qs-accent-primary` | `#2768AA` | 品牌强调、焦点和链接 |
| `--qs-market-up` | `#C43C48` | A 股上涨 |
| `--qs-market-down` | `#14785D` | A 股下跌 |
| `--qs-market-flat` | `#526B82` | 平盘/无方向 |
| `--qs-status-success` | `#167A55` | 系统成功 |
| `--qs-status-warning` | `#946200` | 系统警告 |
| `--qs-status-danger` | `#B23845` | 系统错误/危险操作 |
| `--qs-status-info` | `#2768AA` | 系统信息 |

### 3.3 重要语义区分

- **市场涨跌色不是系统状态色**：A 股下跌使用绿色，但系统操作成功仍使用 success 语义色。两者不能共享一个 Token。
- **市场配色应可配置**：默认 A 股红涨绿跌；未来美股/其他市场可以使用各自 convention，不在组件内写死。
- **颜色不能单独表达状态**：涨跌还需正负号、文字或图标；错误状态必须有文本说明。
- **图表序列颜色独立管理**：K 线、成交量、均线、基准、回撤、网格和十字线使用专门的 chart Token，不能复用任意品牌色。

## 4. 排版 Token

### 4.1 字体栈提案

- UI：`Inter, "PingFang SC", "Microsoft YaHei", sans-serif`
- 数字/代码：`"SFMono-Regular", Consolas, "Liberation Mono", monospace`
- 金融数值默认启用 `font-variant-numeric: tabular-nums`。
- 中文字体缺失时必须有系统回退字体。

### 4.2 字号阶梯

| Token | 候选字号 | 典型用途 |
|---|---:|---|
| `--qs-font-size-2xs` | 10px | 极少量辅助元信息 |
| `--qs-font-size-xs` | 11px | 表格辅助信息、状态说明 |
| `--qs-font-size-sm` | 12px | 紧凑工作站默认文本 |
| `--qs-font-size-md` | 13px | 表单和常规正文 |
| `--qs-font-size-lg` | 14px | 强调正文 |
| `--qs-font-size-xl` | 16px | 卡片/面板标题 |
| `--qs-font-size-2xl` | 18px | 页面区块标题 |
| `--qs-font-size-3xl` | 22px | 重要指标/页面标题 |

禁止用全站缩小字号来提高信息密度；密度通过布局、列配置、局部滚动和内容优先级解决。

## 5. 间距、尺寸与圆角

### 5.1 间距

以 4px 为基础单位：

| Token | 值 | 用途 |
|---|---:|---|
| `--qs-space-1` | 4px | 紧邻元素 |
| `--qs-space-2` | 8px | 控件内部/紧凑列表 |
| `--qs-space-3` | 12px | 表单字段/面板内部 |
| `--qs-space-4` | 16px | 标准容器内边距 |
| `--qs-space-5` | 20px | 区块间距 |
| `--qs-space-6` | 24px | 主要区域间距 |
| `--qs-space-8` | 32px | 大区块分隔 |
| `--qs-space-10` | 40px | 页面级间距 |
| `--qs-space-12` | 48px | 特殊宽松区域 |

### 5.2 圆角

| Token | 候选值 | 用途 |
|---|---:|---|
| `--qs-radius-xs` | 2px | 紧凑标签/表格控件 |
| `--qs-radius-sm` | 4px | 按钮/输入框 |
| `--qs-radius-md` | 6px | 卡片/面板 |
| `--qs-radius-lg` | 8px | 弹窗/浮层 |
| `--qs-radius-xl` | 12px | 少量强调容器 |

工作站整体应偏克制，避免所有面板都使用大圆角和厚重阴影。

## 6. 边框、阴影和层级

- 默认通过 1px 低对比边框分区，不以阴影堆叠层级。
- Elevation 仅用于浮层、菜单、弹窗和拖拽中的面板。
- Z-index 建议层级：base 0、sticky 10、dropdown 20、popover 30、overlay 40、modal 50、toast 60。
- 同一层级内使用局部 stacking context；禁止组件任意写 9999。
- Resize splitter、Dock 和属性栏需要明确 hover/focus 状态。

## 7. 动效

- 微交互：120–160ms。
- 面板开合：160–220ms。
- 禁止长时间、循环的装饰动画。
- 尊重 `prefers-reduced-motion`。
- 动效不得阻塞表格、行情和图表交互。

## 8. 响应式规范

现有审计视口为 1920×1080、1672×1050、1440×900、1280×800、1024×768。它们是验收矩阵，不等于全部断点。

当前代码存在 1500、1350、1100、1000、700 等多个媒体查询断点。DS-01 应先盘点各断点承担的真实布局变化，再统一命名/注释和减少重复；不要仅为“整齐”而强制合并所有断点。

建议：
- Wide Desktop：多面板完整布局。
- Desktop：主内容优先，次级属性面板可收起。
- Compact：导航和工具栏换行/滚动，保留主要操作。
- Narrow：侧栏折叠为可访问入口，图表和表格使用局部滚动，不裁切关键动作。

组件优先使用容器自适应；页面级断点仍需在 CSS 中以可测试的明确数值实现。

## 9. 初始 CSS 变量示例

以下仅展示语义层组织方式；最终值应由上面的候选表和视觉验收决定。

```css
:root,
[data-theme="dark"] {
  color-scheme: dark;
  --qs-bg-app: #080f19;
  --qs-bg-panel: #0c1420;
  --qs-bg-elevated: #101b2a;
  --qs-text-primary: #c4d0dd;
  --qs-text-secondary: #9aaec2;
  --qs-text-muted: #7d91a6;
  --qs-border-default: #223247;
  --qs-accent-primary: #6ea8ef;
  --qs-market-up: #ed626b;
  --qs-market-down: #32b992;
}

[data-theme="light"] {
  color-scheme: light;
  --qs-bg-app: #e8eef4;
  --qs-bg-panel: #f5f8fb;
  --qs-bg-elevated: #dce6ef;
  --qs-text-primary: #263a4d;
  --qs-text-secondary: #486178;
  --qs-text-muted: #647b90;
  --qs-border-default: #bac9d7;
  --qs-accent-primary: #2768aa;
  --qs-market-up: #c43c48;
  --qs-market-down: #168363;
}
```

## 10. DS-01 冻结前验收

- [ ] 以三张正式参考图检查深色主题色彩和层级。
- [ ] 检查浅色主题的文字/边框对比度。
- [ ] 验证 A 股上涨红色、下跌绿色，系统成功/错误色语义独立。
- [ ] 验证表格数值对齐和字体回退。
- [ ] 验证图表颜色在两种主题下可读。
- [ ] 确认现有用户偏好和主题持久化兼容。
- [ ] 对比现有 hardcoded 值，建立迁移清单。
- [ ] 未经视觉检查的 Token 不标记为最终冻结。

## 11. 实施映射

- CSS 实现：`apps/web/src/design-tokens.css`，由 `main.tsx` 在旧版样式之后加载。
- 旧变量兼容：`--qs-bg`、`--qs-surface`、`--qs-raised`、`--qs-border`、`--qs-text`、`--qs-muted`、`--qs-accent`、`--qs-up`、`--qs-down` 保留为语义别名。
- 主题状态：沿用 `qs.theme` localStorage 和 HTML `data-theme`，不引入第二套状态。
- 专项验证：`apps/web/tests/ui-smoke/design-tokens.spec.ts`。
- 硬编码迁移边界和优先级见 [TOKEN-MIGRATION-INVENTORY.md](./TOKEN-MIGRATION-INVENTORY.md)。
- 当前 Token 值为可运行的初始实现，不代表视觉冻结；需要结合三张原始参考图和深浅主题截图评审。

## 12. 相关资料

- [现有 UI/UX 研发规范](../../engineering/UI_UX_DESIGN_GUIDELINES.md)
- [正式高保真参考图索引](../references/README.md)
- [Foundation Plan](./README.md)
- [Token Migration Inventory](./TOKEN-MIGRATION-INVENTORY.md)
