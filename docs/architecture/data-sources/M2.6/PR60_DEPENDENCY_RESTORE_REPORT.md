# PR #60 冲突修复与依赖链恢复

## 基线与范围

main 为 `30d53c46a4637721bda62c915f12cedfdc16d2d6`。#59 已合入 main；#63、#64、#78 的合并提交已在 #62 及后续分支的祖先链中。#60、#61、#62 和下游 PR 仍开放。此次仅将上游合入各功能分支，没有合并 PR、修改 PR base 或启用自动合并。

## 冲突处理

- #60 的 EVIDENCE_REGISTRY.json 存在 schema 1 与 main schema 2 冲突。保留 main 的 20 条证据范围、等级及默认拒绝逻辑，追加 9 条 M2.3 研究证据并设置空 applicability。仅更新合成契约的时间字段说明。新增两项反向测试验证公告不能授予权限，TDX 不能发布字段或启用严格 PIT。
- #62 的研究 HTTP 测试保留 #61 的统一 browserExecutable 选择器和 #62 的测试断言。
- #65 的 main.tsx 保留 main 的工作区 UI，并移植原分支的 VITE_PFRT_API_PORT 配置。TaskQueue 保留来源启停门禁和已有 BEGIN IMMEDIATE，避免覆盖或重复事务。
- #66 的 HTTP 测试改用实际 API 工作区入口，保留数据中心和 Worker 状态断言。#67–#77 的上游分支合并无内容冲突。

## 依赖与 CI 快照

下表为报告提交前的 PR head。每一对相邻分支已用 Git 祖先关系核实，#77 报告提交仅增加本文件。最新 CI 和正式审批以 GitHub 为准。

| PR | Base | Head SHA | CI |
|---|---|---|---|
| #60 | `main` | `d5be783f4ca90628902750825f9dc24a07f6a7c8` | [SUCCESS](https://github.com/zwdjoin/quantstudio/actions/runs/51692644206/job/159794570895) |
| #61 | `feature/18-m2.3-evidence-closure` | `be6b27a8665f26896378ea058b5e3f18028add3c` | [SUCCESS](https://github.com/zwdjoin/quantstudio/actions/runs/51693120330/job/159796155665) |
| #62 | `feature/cloud-m241-contracts` | `f51d5d57242d93f628114ad68b08e35205751a2c` | [SUCCESS](https://github.com/zwdjoin/quantstudio/actions/runs/51693709272/job/159798123690) |
| #65 | `feature/m24-anomaly-analyzer` | `0ebbc8cc4d6374b90a1728bd9283b76dfb52ad11` | [SUCCESS](https://github.com/zwdjoin/quantstudio/actions/runs/51693916532/job/159798829831) |
| #66 | `feature/m27-data-center` | `79d99e89e9f2e714ddd1dfc3881f379104619723` | [SUCCESS](https://github.com/zwdjoin/quantstudio/actions/runs/51694261429/job/159799991559) |
| #67 | `feature/m27-worker-monitoring` | `68166b212b08d349acaf1ca584e0982d95044f5d` | [SUCCESS](https://github.com/zwdjoin/quantstudio/actions/runs/51694521942/job/159800819432) |
| #68 | `feature/m27-lineage` | `379eaba49f4dde6a144b5827dcbccad4a3ff886a` | [SUCCESS](https://github.com/zwdjoin/quantstudio/actions/runs/51694610052/job/159801108153) |
| #69 | `feature/m281-provider-access` | `2524091bf447eac7dd3cfec7a380c789319c3707` | [SUCCESS](https://github.com/zwdjoin/quantstudio/actions/runs/51694700875/job/159801407431) |
| #70 | `feature/m282-calendar-quality` | `b2aa148268b4e588b09c2f11481f082c6887c0e5` | [SUCCESS](https://github.com/zwdjoin/quantstudio/actions/runs/51694796247/job/159801716537) |
| #71 | `feature/m283-storage-reliability` | `27cf8dc8c22065f015c33ad3ff0b05f7ab0a69f9` | [SUCCESS](https://github.com/zwdjoin/quantstudio/actions/runs/51694883519/job/159802009603) |
| #74 | `feature/m28-provider-preview` | `f3265495c20af724c179eb1f96cce0a68869a11d` | [SUCCESS](https://github.com/zwdjoin/quantstudio/actions/runs/51694981583/job/159802326684) |
| #75 | `feature/m291-provider-ingestion` | `373ddbc72d2db8d0f922b78ef0cdb095d3273fb7` | [SUCCESS](https://github.com/zwdjoin/quantstudio/actions/runs/51695082103/job/159802665986) |
| #76 | `feature/m292-ingestion-checkpoints` | `fe4f39c5425cbac166f9bdd322b17cef9c57ddb4` | [IN_PROGRESS](https://github.com/zwdjoin/quantstudio/actions/runs/51695174948/job/159802984310) |
| #77 | `feature/m292-ingestion-performance` | `dbf77927e5f104c0d621f60a38df4474ce1816c0` | [IN_PROGRESS](https://github.com/zwdjoin/quantstudio/actions/runs/51695269549/job/159803292124) |

## 验证

- #60：Admission 26、证据合并 2、金融与 Center 149、Level 2 12、Level 2B 31、Research 15、Backtest 7 项通过。M2.3 审计 4 项通过。Web 构建、导入和研究 HTTP、预览浏览器通过。
- #61：金融与 Center、交易日历、用途政策测试通过。#62：金融与 Center、Worker、TaskQueue、Handler、DayStore、Level 2/2B、Web 构建和 Chrome HTTP 通过。
- #65–#77 每个更新后的分支均运行金融与 Center、Web TypeScript/Vite 构建、实际 Worker/Handler/DayStore 的 Chrome HTTP 测试。#77 另通过 Provider 12、检查点 6、Worker、队列、Handler、DayStore、Level 2/2B、Research 和 Backtest。
- 安全独立 Reviewer 对 #60 证据和权限边界未发现 P0/P1/P2。复审不代替 GitHub 正式批准。所有测试使用合成数据。

## 待办与风险

正式审批和合并仍需维护者授权。各 PR 的 CI 应绑定最新 head。#45 旧 Worker 保持开放，继续使用 #64 的 fencing 和幂等发布实现。真实数据使用、字段单位、末字段、PIT 证据和 Adapter 准入仍有独立门禁。Standard Dataset 不自动发布。

后续真实数据验证需核对获准目录、用途和本机隔离输出；先保留 Raw-only、来源与版本血缘，未知字段保持 UNKNOWN。未执行真实数据扫描或导入。

## 复审补充

独立复审未发现 P0/P1。原有 HTTP 测试的行情响应等待存在无超时风险。#60 提交 `0f3ac7cabd0c40b668102259f7d456756d1c9c7c` 将等待限制为 20 秒，保留原断言，成功和失败均释放计时器。复审通过。修复已逐级合入本分支，各分支重新执行 Chrome HTTP 测试。最新 CI 结果以 GitHub 对应 head 为准。
