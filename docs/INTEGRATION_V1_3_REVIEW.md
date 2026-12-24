# V1.3 Production Integration Readiness

## 结论

生产联调 Pending。当前 shell 未配置 PFRT_NATIVE_TOKEN、PFRT_WEB_ENROLLMENT、PFRT_ROOT 或 PFRT_DATA_ROOT，127.0.0.1:8785 未监听。未启动服务，未获取或生成凭证，未核实生产主数据、行情版本及许可。

## 启动与授权

后端入口为 backend/src/pfrt/market/serve.py。启动需要显式 --root，目录下使用 data 和 preferences.sqlite。两项运行时凭证均须至少 32 字符。Web 使用一次性 enrollment 换取 Cookie，Native 使用 Bearer。凭证通过获准的本机安全渠道提供，禁止写入仓库或日志。

使用 python3 scripts/production_readiness.py 检查环境。该脚本只输出存在性和请求状态。退出码 2 表示未就绪。服务已由获准人员启动后，可用 --on YYYY-MM-DD --search 查询只读主数据。脚本检测到合成版本会停止生产判定。许可及来源仍须独立核实。

当前 market API 和前端 Adapter 明确限定 synthetic-m11、project-test-only、VALIDATED_SYNTHETIC。生产接入需要后端提供受支持的生产来源、许可、版本和质量契约，并由 Adapter 明确支持。不能通过修改标志绕过范围限制。

## 垂直验收记录

| 业务 | 端点 | 生产状态 | 本地合成证据 |
|---|---|---|---|
| 证券主数据 | GET /api/v1/master | Pending | Chrome 搜索与版本传递 |
| 日线 | POST /api/v1/bars | Pending | Chrome 四图、PIT、复权与版本 |
| 自选 | GET/PUT /api/v1/preferences | Pending | 共享自选、revision 与重启持久化 |
| 基本面 | POST /api/v1/query | Pending | facts 的证券和可用时点校验 |
| 研究 | POST /api/v1/screen、/research-runs | Pending | 配置、快照、查询和复现 |
| 回测 | POST /api/v1/backtest-runs | Pending | 单标的原始日线、成本、快照及复现 |
| 文件 | POST /api/v1/preview、/imports | Pending | 摘要、隔离、幂等回执、版本持久化 |

以上证据来自隔离的合成后端，不能作为生产数据验收。真实请求、响应、来源、版本和浏览器结果须在授权环境逐项记录，导入使用获准文件。

## 后端缺口

Research Run 与 Backtest Run 没有持久关联字段。独立 QC 执行、规则报告、证据归档和历史查询接口尚未提供。策略版本管理、组合回测、滑点及异步任务取消和日志也没有对应完整契约。需要后端正式设计和授权后才能接入。

## 验证

research_workbench_http_test.mjs 和 import_http_browser_test.mjs 在隔离合成服务上通过。npm run build --prefix apps/web 和 git diff --check 通过。就绪探针在当前环境返回 2，符合阻塞预期。
