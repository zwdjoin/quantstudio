# M1.2计划
范围顺序：A金融数据收尾和原39项回归→B受控loopback只读API→C共享高密度深色行情界面→D/E/F自选/工作空间/K线→G浏览器及真实Tauri分别验证。保留M1.1结束标签与CENTER-20261128T043102Z-739be36f历史，原始需求不改；不实现指标/回测/估值或真实交易。
API准入：独立Web/Tauri会话能力、精确Origin/Host、请求Schema与资源限额、只读数据服务与事务用户配置分离；真实提供商BLOCKED。只允许显式PIT/版本，迟到响应不得串标的。
验收：数据新回归+旧39项、认证/错误/资源/事务集成、真实持久化目录及历史规模、正确排序筛选/切换/图表交互、工作空间恢复、断线恢复、实际Tauri截图/进程树资源。局部PASS与金融全门禁/发布分离；未完成如实NOT_RUN/BLOCKED。

|任务|范围与依赖|测试及验收|
|---|---|---|
|TASK-M12-API|A数据收尾及B本机只读API，依赖正式Center/Master|test_data_completion及test_api；旧39项全部执行；认证、资源、PIT及数据语义不得放宽|
|TASK-M12-UI|C至F共享行情、自选、K线及工作空间，依赖TASK-M12-API|m12_browser及m12_native_probe实际交互；不以浏览器替代原生|
|TASK-M12-PERF|G持久化规模及原生资源，依赖前两项|m12_benchmark、m12_build、m12_native；记录规模、样本、P50/P95和归属限制|

本轮AC-M12-SYNTHETIC是待独立评审的合成行情终端验收编号，条件为适用数据回归、接口、安全、界面及原生门禁均满足；不是原始需求验收状态改写。当前旧39项存在失败，因此此验收保持BLOCKED。2642/2606需求来源与长期候选不变；M12_TRACEABILITY只建立增量映射。

收尾增量：上段失败是v1阶段记录。用户批准夹具迁移后，新增AC-M12-DATA-V2，仍属TASK-M12-API。保留原39项目标，执行50项金融契约回归并单独恢复DATA有效验收；详情见M12_CONTRACT_MIGRATION.md及M12_CLOSEOUT_REPORT.md。AC-M12-SYNTHETIC继续等待人工原生记录与独立评审，不随DATA验收自动通过。没有进入M1.3。
