# UI Release Candidate 评审

评审日期 2026-12-24。功能分支基线 `d890d990b7f5ff7897aff46b10562c67bd9ea38f`，远程 main `ef337b4`，共同祖先 `78930fd`。检查时功能分支与远程一致，工作区干净。本报告不涉及供应商或生产数据验收。

## 结论

**Merge Candidate：Pending**。功能与工程回归通过。核心页面仍有明显原型差异，且与最新 main 的试合并有四处冲突。当前不建议直接合入。生产服务未接入不构成 UI 合入阻塞。

## 视觉与交互

本轮以 Chrome 重新生成 [24 张截图及三张对照板](ui/reviews/2026-12-24/)，覆盖 1920×1080、1440×900、深浅主题。对照 [正式原型](ui/references/README.md)。指数卡片原有折线覆盖涨跌文字，本轮将名称/价格、涨跌和折线分成独立网格行，复核两种视口。

|区域|结论|剩余问题|
|---|---|---|
|WorkspaceShell|功能 Passed|多标签、固定关闭恢复、主题持久化、属性栏和 Dock 的自动化通过。全局工具带仍占用额外空间。|
|Dashboard|视觉 Pending|指数文字与折线已分离，自选表可滚动，任务和热力区可用。分布样本量小于原型，右栏与底部信息层次、导航及标签占用仍有差异。|
|行情|视觉 Pending|四图、MA/RSI、缩放拖动、光标和 Resize 回归通过。摘要缺少原型中的资金流和公告密度，研究记录为空时空间较大。|
|策略|视觉 Pending|三级目录、编辑、参数、模拟收益回撤与比较可操作。原型的结果区指标和历史密度仍有差异，不能虚构指标补齐。|
|研究、QC、数据|功能 Passed|状态矩阵、错误与重试、跨页 DEMO 和截图通过；按统一设计系统复核，无独立高保真基准。|

截图展示 SYNTHETIC/DEMO。视觉 Pending 不因截图或构建通过而转为 Accepted。三张对照板已目视复核。

## 工程验证

- `npm run build --prefix apps/web` Passed。Vite 主包约 622 kB，存在体积警告。
- `apps/web/tests/` 下 Shell、几何、DataStatus、初始重试、错误态、状态矩阵、可见性、图表交互、MA/RSI、证券、行情、自选/基本面、研究、策略、QC 契约及浏览器测试通过。
- preview、import HTTP、research HTTP 测试通过。HTTP 测试使用 Python 3.11 与合成服务，验证认证、持久化和错误隔离，未执行生产联调。
- 三项测试原先默认寻找未安装的 Playwright Chromium。本轮统一优先使用显式路径或本机 Chrome，并在可用时回退到 Playwright；重跑通过。
- `git diff --check` 通过。截图不代替视觉验收。

## 与 main 的兼容性

`git merge-tree --write-tree origin/main HEAD` 返回冲突，涉及 `apps/web/src/main.tsx`、`apps/web/src/style.css`、`apps/web/tests/import_http_browser_test.mjs`、`apps/web/tests/preview_browser_test.mjs`。未合并或修改 main。

main 增加 RawCatalog、本地数据服务和任务队列，并修改 Center 的版本、发布及查询逻辑。功能分支的 WorkspaceShell 与 API Adapter 不能直接覆盖 main 的入口和认证流程。数据库迁移及组合构建尚未验证，当前分支的通过结果不能代表合并后的系统。

## 推荐 PR 范围与合入后验证

以 UI Shell、六工作区、Service/Adapter、UI 测试和设计证据为范围。保留 main 的 RawCatalog、任务管理、认证及数据基础设施。先在功能集成分支协调入口、CSS 和测试，逐项核对 API Schema 与 SQLite 版本兼容；避免将 Provider 文档纳入 UI 变更范围。合入前在该集成分支重新执行构建、全部浏览器和 HTTP 回归，并复核三页视觉差异。合入后复跑同一套测试，检查本地数据中心入口、认证、版本选择、工作区恢复及图表联动。生产联调单独验收。
