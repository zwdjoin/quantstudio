# PR #60 集成记录

## 冲突与处理

以 main 的 `30d53c46a4637721bda62c915f12cedfdc16d2d6` 为基线，将 main 合入 #60 功能分支。原 #60 head 为 `4f97206953ed47aea427c9da7f12b5f0f0b7bd05`，共同祖先为 `a9ac11668b2842ad4b853fb03f877d308d40b162`。

唯一内容冲突为 M2.2/EVIDENCE_REGISTRY.json。main 将 20 条证据升级为 schema 2，并加入 evidence_level 和结构化 applicability。#60 在旧 schema 1 上增加 9 条公开研究证据，另补充了合成 TDX 契约的时间字段限制。合并保留 main 的全部授权范围及等级，更新合成契约说明，按 ID 追加 9 条证据。新增条目的 applicability 为空，不能支持授权、字段语义或 PIT 门禁。原有 Provider Admission、用途默认拒绝及 TDX NOT_ADMITTED 保持不变。

其他文件由 Git 自动合并。对 #60 的交接文档行尾空白作格式整理。新增反向测试验证交易日历公告不能充当数据授权，且 TDX 不产生可发布字段和严格 PIT 字段。

## 验证

- Admission 26 项、Evidence 合并 2 项、M2.3 审计 4 项通过。
- 金融与 Center 149 项通过。
- Level 2 12 项、Level 2B 31 项通过。
- Research 15 项、Backtest 7 项通过。
- Web TypeScript/Vite 构建、HTTP 导入与研究浏览器联调、预览测试通过。浏览器预览使用 Mock API，其余 HTTP 测试使用本地服务和合成数据。
- 独立安全 Reviewer 检查 schema、证据范围、授权、PIT 和测试，未发现 P0/P1/P2。未重新核验公开来源真实性，未访问真实数据。

## 后续集成

#61 基于 #60，#62 基于 #61。#62 的当前 head 已包含 #63、#64、#78 的合并提交。#65–#71 和 #74–#77 的分支仍须在新基线上逐级同步，检查实际冲突并重新运行相关门禁。不得更改 PR base 或批量合并。#77 的 #76 文档修订漂移需在同步时复核。

本记录对应冲突修复前后的本地验证。最新提交的 CI、正式审批和下游状态以 GitHub 实时结果为准。未访问真实金融数据，字段单位和末字段语义继续 UNKNOWN，严格 PIT 保持关闭。
