# 独立参考捕获与比较

复用 ProviderRegistry、UsagePolicy、ProviderManagement、TaskQueue、Worker 和 M2.4.5 比较器。Tushare HTTPS 适配器只接受固定官方地址，禁用重定向。每次查询单证券，按自然日窗口分页并限速，校验代码、日期、字段和响应大小。权限及限流错误不打印服务端消息或凭据。

远程结果不具备不可变源快照保证，因此不直接声明可导入 Raw。显式授权后，Worker 将每页记录和响应指纹写入私有断点库，完成后发布只读本地快照并返回文件指纹。续传绑定请求、映射及配置版本。不同页可能来自不同供应商修订，不能据此声称历史时点一致。重新抓取使用新的 operation ID。

比较须先导出私有参考文件，并由独立证据流程绑定其内容指纹、证券身份、单位、价格口径、来源上游和用途。比较 Worker 复用既有签署证据检查及不可变比较结果。定时任务可选依赖执行比较，证据未就绪时失败关闭。MATCH 不提升研究、Standard 或 PIT。

操作入口为 `python -m pfrt.reference_capture --help`。使用仓库外 0600 的 Provider 配置和 0700 工作目录。新增 TUSHARE_DAILY 配置项包括 authorization、capabilities、credential_ref、instruments 和 requests_per_minute。凭据通过 `QUANTSTUDIO_CREDENTIAL_<alias>` 环境引用提供。配置示例和测试中的授权值仅为合成占位，真实使用前须取得适用授权。先 register，再 submit 和 worker。schedule-set 可配置每日回看窗口，worker 持续运行时创建任务。比较另需私有 comparison-config，包含 raw_root、raw_version、store、bundle、policy、evidence_root、source_version。export 生成私有参考文件供签署流程使用，compare-submit 提交比较。调度比较需显式指定 symbol 和 source-id，并保持证据与该次导出内容匹配。

配置变更、撤权和凭据缺失阻断后续任务。健康检查区分本地配置可用与远程请求成功。捕获输出及日志只保存于私有目录。使用现有 Worker 任务状态与重试机制恢复。
