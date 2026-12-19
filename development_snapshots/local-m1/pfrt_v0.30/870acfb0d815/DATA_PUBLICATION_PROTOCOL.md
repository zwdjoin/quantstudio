# 单写发布、保护与恢复
可信本地单写协调者；未验证多写者/跨主机文件系统，不声称完整并发写入安全。publish_request绑定request_id及规范化输入hash；同标识同内容重试返回原版本，内容不同拒绝。PREPARING状态先持久化，文件/manifest写staging并fsync，再rename到versions、目录fsync，最后SQLite FULL事务发布。请求确认读取实际已提交manifest，即使提交后丢响应也不会重复发布；失败前提交不存在则可重试，新UUID不覆盖旧文件。
未提交孤立及staging恢复仅报告、校验，不立即删除。孤立文件保留24小时宽限，任何已提交或历史研究引用版本拒绝删除；staging清理须先确认没有PREPARING请求，再满足24小时。restore_missing不覆盖现有版本或数据，冲突显式拒绝；恢复旧备份只能补缺，不回滚新资产。备份用SQLite在线backup固定目录后复制其引用的不可变文件，期间新发布不进入旧快照；独立恢复后强校验。
完整性缓存继续绑定manifest hash/dev/inode/size/mtime_ns/ctime_ns，严格读取、恢复和引用登记执行hash；修改、文件替换、重启均失效。stat缓存仅适用可信目录，不是OS隔离或对抗已控制SQLite及文件的同用户。QUARANTINED快照可保留隔离分析证据，但统一查询拒绝；缺损/篡改引用拒绝返回，不填0或忽略坏文件。
当前无生产数据迁移；不自动升级或覆盖旧schema-v1和FIN-20261128T034841Z-52f191c9证据。回归只写新run/最新回归指针。显式验收操作验run_id、当前源码/测试/policy指纹、必需编号及assertions、证据hash和最新PASS；代码变化、最新FAIL或证据变化使有效验收失效，但验收event历史文件不变。

明确操作：`scripts/financial_gate.py --module DATA --regression-only`只执行回归并记录最新回归，不写验收记录；`--module DATA --accept <run_id>`才授予当前指纹的合成模块验收。新失败、源码/测试/黄金/policy变化或验收证据篡改会产生有效失效；即使其后回归再次PASS，也须显式重新验收，不能自动复活旧记录。验收event与旧记录仍保留。

必需测试按完整编号、测试函数AST摘要及实际断言调用下限绑定（FINANCIAL_REQUIRED_TESTS.json与FINANCIAL_ASSERTION_CONTRACTS.json）；减少断言、修改测试主体或跳过测试均不能用相同编号满足既定门禁。更新这些契约会改变验收指纹，必须重新执行回归和显式验收。
