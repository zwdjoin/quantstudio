# UI Merge Candidate 评审

评审日期 2026-12-24。功能分支基线 `5c4c226`，合入功能分支的远程 main 为 `ef337b4c31cb93d49521e26eb866e5a96c331fe0`。main 本身未修改。

## 冲突处理

|文件|处理|
|---|---|
|apps/web/src/main.tsx|保留 WorkspaceShell、六工作区与 Service，合入 main 的资产目录、按需加载 RawCatalog、local-day 禁缓存、CSV/.day 合成文件编码。上传沿用已认证 DataManagementService，校验摘要及合成许可。|
|apps/web/src/style.css|保留工作站设计系统与响应式布局，合入目录及预览控件样式。RawCatalog 独立样式仍由组件加载。|
|apps/web/tests/import_http_browser_test.mjs|保留进程组清理、显式 API 导航与浏览器路径选择，合入 main 的目录、可选本地原始数据、.day 和 CSV 校验。|
|apps/web/tests/preview_browser_test.mjs|保留 Chrome 路径选择，通过 API 工作区进入导入，合入本机目录失败重试、输入校验和清除测试。|

## 兼容性与边界

通过普通 merge 将 main 历史引入功能分支，保留 main 的本地数据服务、数据库及任务队列变更。组合构建与 UI 合成 HTTP 回归通过。未使用个人真实数据目录；可选 `PFRT_TEST_LOCAL_DAY_ROOT` 的三市场实盘文件读取分支未验证，需在具备授权的环境单独运行。未验证真实生产服务或迁移已有个人数据库。

## 视觉结论

对照 [本轮 Chrome 截图与三张对照板](ui/reviews/2026-12-24-merge/) 复核两种视口及深浅主题。Dashboard 自选末行可滚动，指数文字与折线分离；行情四图及摘要可用；策略参数首屏和结果滚动可用。未发现阻碍当前 UI 操作的布局裁切。原型中的模块密度、顶部工具带、行情摘要信息量、策略结果明细仍有差异，保留为非阻塞视觉优化，不宣称原型完全还原。

## 工程验证

- `npm run build --prefix apps/web` 通过，Vite 仍有约 627 kB 主包警告。
- Shell、几何、DataStatus、重试、错误态、状态矩阵、六工作区截图、可见性、图表交互、MA/RSI、DEMO 跨页流程及各 Service 契约/浏览器测试通过。
- preview、import HTTP、research HTTP 回归通过。HTTP 使用 Python 3.11 和合成数据，保留认证和摘要校验。
- `git diff --check origin/main` 通过。main 已有历史文件的空白问题不作为本次 UI 差异修改。

## PR 建议

UI 合入范围为 WorkspaceShell、六工作区、Service/Adapter、必要共享样式与测试、评审证据。保留 main 的数据中心及认证实现。合入后复跑构建、UI 和 HTTP 回归，检查本地目录无权限时的错误提示、版本及工作区恢复。

**Merge Ready（UI 范围）**。可创建 PR，真实数据联调和原型逐像素还原不在此次 UI 合入结论内。

## 非阻塞 Backlog

- 依据可用业务字段提高行情摘要和策略结果区密度。
- 评估主包按工作区拆分，保持图表与交互回归。
- 获得明确授权后单独验证本地原始数据目录的三市场读取。
