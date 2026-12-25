# Integration V1.2 系统集成评审

基线为 73de53f。验收范围为本地隔离合成后端和 Chrome，不含生产服务验收。

## 服务边界

| 服务 | 核查结果 |
|---|---|
| Master | 搜索携带有效日期和可选版本，API 与 DEMO 显式选择。 |
| Market | 日线版本、PIT、价格口径和行质量校验，日历版本不一致时缺日未知。 |
| Watchlist | 复用 Preferences，保存采用 revision，冲突重新读取并重放操作。读取时解析主数据版本。 |
| Fundamentals | 显式版本、证券与 PIT，检查披露及可用时间，缺失值保留。 |
| Research | 同步筛选、配置及运行快照。列表摘要和详情分开。配置及历史恢复现已回填 PIT。 |
| Strategy | 单标的日线回测快照与复现。API 支持原始价格和固定手续费，研究与回测没有关联字段。DEMO 继续使用原型适配器，避免改变演示策略语义。 |
| QC | 读取版本质量元数据，文件校验复用预览。独立 QC 执行和正式证据归档不可用。 |
| DataManagement | 版本列表、预览和同步导入，校验摘要及回执。导入幂等，质量状态来自后端。 |

各服务保留自己的错误类型和校验。认证通过现有授权提供函数或浏览器 Cookie。旧版工作区仍有通用 HTTP 辅助函数，各 API Adapter 仍分别管理超时和取消，后续可收敛传输层。DEMO 与 API 使用显式模式，API 失败不切换数据源。策略与 QC 的演示逻辑仍由原型适配器承担。

## 系统验证

research_workbench_http_test.mjs 启动隔离合成后端，在真实 Chrome 中依次调用主数据、自选、行情、基本面、研究配置与运行、回测与复现、版本质量证据。校验证券、交易所、版本和 PIT；检查取消及无效版本拒绝。文件预览、导入、幂等重试和重启持久化由 import_http_browser_test.mjs 覆盖。

后端未提供研究与回测的关联字段，也未提供正式 QC 报告。测试验证共享上下文及版本元数据，不代表存在跨域证据归档或正式验收。

## 真实环境准备

- 运行目录由后端启动参数 --root 指定，需要已发布且有许可的数据快照。
- Native 使用 PFRT_NATIVE_TOKEN，Web 使用 PFRT_WEB_ENROLLMENT 一次性配对并取得 Cookie。凭证明文不得记录。
- 核对服务地址 127.0.0.1:8785、Web Origin 127.0.0.1:5184、版本清单、证券与日历覆盖。
- 本次检查 PFRT_ROOT、PFRT_DATA_ROOT、PFRT_NATIVE_TOKEN、PFRT_WEB_ENROLLMENT 均未配置，8785 未监听。没有可核实的生产运行目录或许可。生产联调 Pending。现有 API 仅接受 project-test-only 的 synthetic-m11 数据。
