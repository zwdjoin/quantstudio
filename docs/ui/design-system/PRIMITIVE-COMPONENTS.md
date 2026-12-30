# QuantStudio Primitive Components（DS-02）

> 状态：首批组件实现中；以 PR #133 的构建、Playwright 和视觉证据作为验收依据。
> 实现：`apps/web/src/design-system/primitives/`
> 组件展示：`/?design-system-gallery=1`（内部验证入口，不加入主导航）

## 1. 组件范围

| 组件 | 导出名称 | 能力 |
|---|---|---|
| Button | `Button` | Primary / Secondary / Ghost / Danger；sm/md/lg；loading、disabled、全宽、前后图标 |
| IconButton | `IconButton` | 必须提供可访问名称的图标按钮 |
| TextInput | `TextInput` | label、hint、error、前后缀、尺寸和原生 input 属性 |
| NumberInput | `NumberInput` | 数字输入，保留 min/max/step 等原生约束 |
| SearchInput | `SearchInput` | 受控搜索输入和可清空动作 |
| Select | `Select` | 原生 select、options/children、placeholder、hint/error |
| Checkbox | `Checkbox` | 原生复选语义、描述、禁用态 |
| RadioGroup | `RadioGroup` | 原生单选组、横/纵布局、受控/非受控状态 |
| Switch | `Switch` | switch 语义、受控/非受控状态、描述和禁用态 |
| Badge | `Badge` | neutral/info/success/warning/danger，sm/md，dot |
| Tag | `Tag` | 标签和可选移除动作 |
| Tabs / TabPanel | `Tabs` / `TabPanel` | 受控/非受控、禁用项、方向键/Home/End 导航及 tab-panel 关联 |
| Tooltip | `Tooltip` | hover/focus 提示和描述关联 |
| Popover | `Popover` | 点击开合、外部点击和 Escape 关闭 |
| Dialog | `Dialog` | 原生 modal dialog、焦点管理、Escape、遮罩关闭和 footer |
| Drawer | `Drawer` | 基于 Dialog 的左右抽屉 |

统一入口：`import { Button, TextInput, ... } from './design-system/primitives'`。

## 2. 设计与工程约定

- 所有视觉样式位于 CSS Module；不新增全局组件选择器。
- 颜色、背景、边框、焦点、圆角、间距、控件高度、层级和动效使用 `--qs-*` Token。
- 组件只负责展示和交互；不发起 API/Provider 请求，不决定 DEMO/API/Local 模式。
- 原生 HTML 控件优先，避免重造浏览器已有的键盘、表单和焦点能力。
- 受控组件使用 `value/checked + onValueChange/onCheckedChange`；非受控场景可使用 `defaultValue/defaultChecked`。
- 不提供组件内部格式化金融数值或推断单位的逻辑。
- 表单标签、错误和描述通过 `label`、`hint`、`error` 显式传入；无可见标签时调用方必须提供 `aria-label`。

## 3. 组件状态

| 状态 | Button | Input / Select | Choice | Badge / Tag | Tabs | Overlay |
|---|---|---|---|---|---|---|
| Default | ✓ | ✓ | ✓ | ✓ | ✓ | closed |
| Hover | ✓ | ✓ | ✓ | ✓ | ✓ | trigger |
| Focus-visible | ✓ | ✓ | ✓ | remove action | ✓ | trigger |
| Active / Selected | ✓ | — | checked | tone | active tab | open |
| Disabled | ✓ | ✓ | ✓ | — | ✓ | — |
| Loading | ✓ | — | — | — | — | — |
| Error | — | ✓ | — | danger tone | — | — |

## 4. 键盘与无障碍

- Button、IconButton 使用原生 button；IconButton 必须有 label。
- Input / Select 通过 label 和 id 关联；错误提示带 `role=alert`，并通过 `aria-describedby` 关联。
- Checkbox / Radio 使用原生 input；Switch 提供 `role=switch`、`aria-checked`、`aria-labelledby` 和可选描述。
- Tabs 提供 tablist/tab/aria-selected，支持方向键、Home 和 End；禁用项不可激活。
- Tooltip 关联到触发元素的 `aria-describedby`，支持 hover/focus。
- Popover 打开后将焦点移动到首个可交互控件；支持 Escape 关闭并将焦点还给触发器，外部点击关闭不抢夺外部焦点。
- Dialog / Drawer 使用原生 `<dialog>.showModal()`，继承浏览器 modal 焦点约束和 Escape 机制；标题、描述和关闭动作有语义关联。
- 尊重 `prefers-reduced-motion`。

## 5. 独立验证

- Playwright：`apps/web/tests/ui-smoke/design-system-primitives.spec.ts`
- 运行命令：`npm run test:ui-smoke --prefix apps/web`
- Build：`npm run build --prefix apps/web`
- 内部 Gallery：`http://127.0.0.1:4173/?design-system-gallery=1`
- 固定截图视口：1920×1080、1440×900、1024×768、760×900；同时覆盖 Dark / Light。
- Gallery 使用本地受控状态，不请求真实 API，不引入合成行情或业务服务。

## 6. 当前边界

本阶段不迁移现有业务页面，不替换 WorkspaceShell，不改 DataStatus / RuntimeStatus（属于 DS-03），不重写业务表单和表格。业务页面后续按试点页面逐步替换旧控件，避免一次性全站改造。
