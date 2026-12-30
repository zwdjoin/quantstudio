# UI 第一轮修复报告

基线为 `23930e273429ca8a74435934f696da2d2b3ee052`，开发分支为 `fix/ui-integration-round1`。本轮依据 UI 集成审计修复展示和连接边界。

## 修改

- 顶栏在 1350 像素及以下使用两行布局，工作区标签保持完整并在标签栏滚动。窄屏工作台使用可滚动的分区布局，卡片名称、数值和图形分行显示。
- 资产中心、研究知识库、系统管理保留各自名称与未开放说明，提供返回工作台入口。
- Demo 策略页不挂载 API 因子组件。API 模式保留原有服务。
- 本地行情通过运行健康信息判断已配置的服务。健康响应新增 `experimental_enabled` 布尔值，用于解决客户端无法区分实验服务未配置的问题。Raw 版本查询复用已有 overview.enabled。已启用服务的请求失败仍显示错误。
- 研究条件使用响应式字段网格，操作区支持换行。API 顶栏显示合成验证状态。认证失败显示会话提示。
- 未修改金融计算、Provider 或数据存储逻辑。

## 验证

| 检查 | 结果 |
|---|---|
| `npm run build --prefix apps/web` | 通过，Vite 提示主包体积较大 |
| `npm run test:ui-smoke --prefix apps/web -- --workers=2` | 21/21 通过，原 12 项及新增 9 项 |
| `npm run test:ui-business --prefix apps/web -- --workers=2` | 9/9 通过 |
| `npm run test:import:http --prefix apps/web` | 默认配置及合成 Worker 配置均通过 |
| 浏览器五种尺寸 | 1920、1672、1440、1280、1024 完成布局检查 |
| 实际 HTTP | 使用已有合成 Center 完成配对和页面访问，未配置本地服务时显示状态且无相关请求 |

新增测试检查顶栏边界、卡片溢出、面板重叠、导航名称、Demo 请求隔离、服务未配置与认证失败。两级 Playwright 使用确定性 fixture。真实 HTTP 检查单独执行。浏览器访问记录中的 catalog 请求偶有取消，未观察到认证后的 403 或未捕获异常。未执行真实 TDX 长序列性能和跨平台桌面验收。

首次 CI 的 HTTP 用例仍期待未配置 Raw 时发起请求。已更新断言，分别验证未配置时零请求和已配置时故障后重试，并在两种配置下重跑。

## 前后截图

均为演示或合成验证页面。

| 页面 | 修复前 | 修复后 |
|---|---|---|
| 1024 工作台 | [前](ui-round1-evidence/dashboard-before.png) | [后](ui-round1-evidence/dashboard-after.png) |
| 1440 API 研究 | [前](ui-round1-evidence/research-before.png) | [后](ui-round1-evidence/research-after.png) |

REQ-UI-0240、REQ-UI-0245 的不可用提示与服务状态仅做局部验证，正式验收状态保持原登记。原始截图与运行记录保存在本机忽略目录，未公开真实行情。
