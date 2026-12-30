# Design Token 迁移盘点与顺序

> 阶段：DS-01 Token Foundation
> 状态：初始盘点完成；业务样式迁移按后续 PR 渐进实施
> 基线：DS-01 分支所继承的 main UI 基线

## 1. 现状快照

对当前 `apps/web/src/style.css` 做静态盘点：

- 文件约 76,652 个字符。
- 检出 549 处十六进制颜色字面量，涉及 315 种不同颜色。
- 存在多组 `:root` 和 `[data-theme=light]` 定义。
- 已有少量 `--qs-*` 变量（背景、文字、品牌、市场涨跌、基础间距、圆角、Shell 尺寸），但缺少完整的语义层。
- 浅色主题在多处业务选择器中直接覆盖颜色，主题定义与页面样式耦合。
- `main.tsx` 中 Lightweight Charts 的图表背景、网格、文字和 K 线涨跌色仍有硬编码。
- 主题偏好已通过 `qs.theme` 保存到 localStorage，并同步到 `document.documentElement.dataset.theme`；DS-01 沿用该机制，不引入第二套主题状态。

以上数字只统计 `style.css` 中的十六进制字面量，不代表整个仓库所有 CSS/TS 文件的总量。

## 2. 本 PR 的迁移策略

本 PR 不进行全量颜色替换，而是先建立稳定的语义 API：

1. 新增 `apps/web/src/design-tokens.css`，集中定义 Primitive、Semantic、Component 三层变量。
2. 在现有样式之后加载 Token 文件，使现有旧变量映射到语义 Token。
3. 保留旧变量别名（如 `--qs-bg`、`--qs-surface`、`--qs-up`），避免一次性改写现有业务 CSS。
4. 保留现有 `qs.theme` 持久化和 HTML `data-theme` 机制。
5. 添加 Playwright Smoke 测试，验证深浅主题变量、市场颜色与系统状态颜色分离、旧变量兼容和主题持久化。

## 3. 后续迁移优先级

| 优先级 | 样式范围 | 迁移目标 | 计划阶段 |
|---|---|---|---|
| P0 | 根节点、全局背景/文字、主题变量、基础字体 | 统一 Semantic Token 和主题映射 | DS-01 |
| P1 | Button、Input、Select、Badge、Tabs、Dialog | 统一 Component Token 和交互状态 | DS-02 |
| P1 | DataStatus、Metric、Table、Empty/Error/Loading | 统一数据状态和金融数值语义 | DS-03 |
| P1 | Lightweight Charts 配色、图例和网格 | 由 Chart Token 驱动，移除图表内硬编码 | DS-04 |
| P2 | Dashboard、行情、研究、策略、QC 页面专属 CSS | 按页面模板逐步替换硬编码，不改变数据/业务逻辑 | DS-06/07 |
| P2 | Shell、一级/二级导航、工作标签、Dock | 使用尺寸/间距 Token 并实现确认的紧凑布局 | DS-05 |

## 4. 明确不在 DS-01 中做的事情

- 不对 315 种现存颜色进行无差别替换。
- 不重写整份 `style.css`，不拆分所有业务样式文件。
- 不更换 CSS 技术栈，不引入 Tailwind 或大型组件库。
- 不改变现有页面布局、导航结构、工作标签行为或业务交互。
- 不改变 Lightweight Charts 数据适配和业务计算；图表 Token 本轮先提供语义定义，图表适配在 DS-04 完成。
- 不改变 API、Provider、数据服务、策略执行和量化计算。

## 5. 验收与回归

- `npm run build --prefix apps/web` 通过。
- `npm run test:ui-smoke --prefix apps/web` 通过，包含 Design Token 专项测试。
- 深浅主题都能读取完整 Token；切换后主题持久化不回归。
- A 股上涨/下跌颜色分别为红/绿；系统成功/危险状态使用独立语义 Token。
- 旧变量在深浅主题下继续解析为对应语义变量。
- 本 PR 不宣称所有业务硬编码已迁移；后续 PR 需逐类减少旧值并维护差异清单。
