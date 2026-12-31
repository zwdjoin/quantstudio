# DS-07B：剩余工作区迁移

> 状态：实施中
> 分支：`feature/design-system-ds07b-migration`
> 基线：DS-07A PR #138 head `4cc7d423b76aa18d99c5f378e1149d954e97eb8b`
> 目标：将 QC、数据中心、独立标的筛选和指标页面接入统一工作区页头与语义 Token；复用现有运行状态展示，不改变服务与业务能力。

## 1. 页面范围与现状

| 页面 | 现有入口/组件 | 本阶段处理 |
|---|---|---|
| QC 验证中心 · DEMO | `PrototypeQcView` | 使用统一页头，明确标注 DEMO 与模拟 QC 来源；保留模拟验证和历史记录交互 |
| QC 验证中心 · API | `DataApiWorkspace(mode="qc")` | 使用统一页头，展示 API、数据版本、PIT 和标的上下文；保留 QCService 与质量报告流程 |
| 数据中心 · DEMO | `PrototypeDataView` | 使用统一页头，明确本机文件只读预览，不上传 |
| 数据中心 · API | `DataApiWorkspace(mode="data")` | 使用统一页头，展示合成数据版本上下文；导入仍由既有预览/确认流程负责 |
| 运行状态 | `RuntimeStatus` / `RuntimeStatusPanel` | 复用 DS-03 已有展示组件；健康检查、轮询、会话授权和重试仍留在工作区编排层，不重复实现 |
| 标的池/筛选 | `PoolScreenPanel` | 使用统一页头和 Token 样式；保留版本、证券有效日期、PIT、条件筛选、保存与复现 |
| 指标研究 | `IndicatorPanel` | 使用统一页头和 Token 样式；保留公式版本、指标计算及行情图叠加 |

## 2. 共享页头契约

新增 `WorkspacePageHeader`，组合 DS-05 `PageHeader` 与 DS-02 `Badge/Tag`：

- 模式只接受 API / DEMO / LOCAL，并使用独立语义色。
- 来源、版本、PIT、证券有效日期和标的 ID 均为可选字段；缺失时不构造默认值。
- 通过稳定的 `data-workspace-mode`、`data-source`、`data-version`、`data-as-of`、`data-effective-on`、`data-instrument-id` 属性支持业务验收。
- 页面操作由调用方注入，页头不请求服务、不保存状态。
- 新样式只使用 DS Token；不新增宽泛标签选择器或新 UI 依赖。

## 3. 业务边界

**保持不变：**

- QCService、DataManagementService、导入预览/确认和数据版本目录。
- 研究筛选 API、筛选条件模型、研究快照与历史复现。
- 指标公式保存/加载、受限公式解释器、PIT 和价格口径。
- RuntimeStatus 健康检查、轮询、认证和重试逻辑。
- DEMO 合成数据标识与 project-test-only 授权边界。

**不包含：**

- 不新增真实 Provider 或数据写入权限。
- 不扩展 QC 算法、数据质量规则、指标公式能力或筛选范围。
- 不把运行状态弹层改造成第二套服务管理系统。
- 不新增未实现的二级导航入口；仅保留当前已开放的标的筛选与指标研究入口。

## 4. 验收

- DEMO / API 的 QC 和数据中心页头模式、来源及上下文正确。
- 标的筛选和指标研究独立页面显示正确版本与 PIT；指标页显示标的 ID。
- 运行状态继续复用 DS-03 `RuntimeStatusPanel`，无重复轮询或认证请求。
- 深浅主题使用语义 Token；桌面与窄屏不出现页面级横向溢出。
- Playwright Business E2E 覆盖上述页头契约，既有 QC 报告、数据版本、筛选快照、公式保存/加载测试保持。
- 不改变任何 Service/API/Provider/PIT/研究复现契约。

## 5. 实施进展

- [x] 新增共享 `WorkspacePageHeader`。
- [x] DEMO/API QC 与数据中心接入共享页头。
- [x] 独立标的筛选和指标研究接入共享页头。
- [x] 新增 DS Token 驱动的剩余页面样式。
- [x] 新增 DEMO/API 上下文及独立研究页面 E2E 断言。
- [x] 修复真实 HTTP 导入浏览器检查中的旧指标页标题定位器，改为通过共享页头 test id 定位；修复提交 `bc86300` 已触发新的 CI Run `52770677726`。
- [x] 修复策略实验室日线回测结果与工作区上下文不同步：根据 `backtest_run_id` 恢复持久化详情，并在 HTTP 回归中断言工作区引用与页面所选运行一致。
- [x] 修复回测/研究复现的一致性比较：使用 SQLite 持久化后规范化的结果快照进行比较，避免内存结果与 JSON 读取结果的类型差异造成误判；补充后端与浏览器端持久化结果一致性断言。
- [x] 修复复现操作的前端状态顺序：先呈现复现接口的真实一致性结果，再独立刷新历史列表；列表刷新失败不再覆盖已完成的复现结果，并保留刷新失败提示。
- [x] 修复日线回测复现状态未稳定展示：将复现一致性标记与当前已选运行记录一并保存和渲染；同一运行已在当前状态时跳过重复详情恢复请求；增加复现后选择状态断言。
- [x] 收紧行情浏览器请求诊断：仅允许被替代的证券主数据 GET 出现 `net::ERR_ABORTED`，并要求对应主数据请求最终返回 HTTP 200；其他请求失败仍阻断验收。
- [ ] TypeScript / Vite build 与浏览器回归；作为异步质量反馈，不阻塞后续研发。
- [ ] 关键视口深浅主题截图评审。
