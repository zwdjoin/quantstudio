# M12 合成导入验证记录补充

本轮最终 CI 顺序在 `run.json` 中全部通过。准备阶段保留了两项环境/启动问题：npm 默认缓存目录不可创建，设置 `npm_config_cache=/tmp/quantstudio-npm-cache` 后 `npm ci` 成功；市场门禁在缺少 editable 安装时因 `pfrt` 导入失败，门禁把 `_FailedTest` 处理成了 `StopIteration`，按 workflow 顺序执行 `pip install -e recovery/m12` 后 25 项含绑定市场测试通过。它们没有改变产品代码或预期值。

独立只读代码审查未发现阻塞性缺陷。审查确认 schema v2/合成来源许可校验、请求边界、Center 原子事务提交和相同字节幂等回执均落在既有基础设施上。维护边界：幂等键为原始字节 SHA-256；相同语义但不同空白/键顺序会作为不同上传并可能因业务修订冲突；发布锁是进程内锁，服务应维持当前单 worker；当前注入故障覆盖 `before_rename`，发布后响应丢失后的独立恢复用例尚未新增。既有 Center 恢复机制没有因此被宣称覆盖正式验收。

范围仅为合成 M1.2 schema v2 日线。真实供应商数据、其他格式、正式数据接受、完整 M1.2 历史门禁及 macOS/Tauri 验收均未执行。
