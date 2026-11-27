# JOB_STATE_MACHINE

状态：详细设计草案，未冻结，未取消任何原始需求。

jobs唯一归属。queued→running→succeeded/failed/cancelled；运行恢复经recovering，支持checkpoint才允许paused。lease包含owner_id,attempt_id,fencing_token,expires_at,heartbeat；恢复CAS领取增加token，提交协调者拒绝旧token，幂等键跨attempt稳定。提交manifest与任务完成事件同SQLite事务。取消已提交结果不得自动删除；租约过期不代表旧进程已停止。待补：双worker争抢/时钟漂移/提交后响应前崩溃测试，不声明本批实现。
