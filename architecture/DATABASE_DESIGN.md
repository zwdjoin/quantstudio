# 物理设计目标与提交协议

下表为演进设计，M1.2 的 master 和 sessions 可来自版本元数据，迁移需双读比对。交易与私人资产独立权限库。括号为唯一键，业务时间区间左闭右开。

层|对象与键|列与约束
---|---|---
目录|publication(request_id)、manifest(version)、part(hash)、membership(version,hash)|载荷哈希、父版本、schema、质量、行数、授权、路径、时间范围；仅 COMMITTED 可见
主数据|instrument(id)、issuer(id)、alias(source,market,code,from)、session(calendar,day,segment)|发行人、类型、上市/失效日、名称、to、时区，别名区间禁止重叠；债券条款、期货乘数和交割、期权标的行权价与到期、基金份额类别单独扩展
事实文件|bar(id,period,event,source,revision)、factor(id,day,method,source,revision)|原价及量额、状态、币种、可用时间；A股量为整股，因子严格正
财报|fact(issuer,period_end,period_type,statement,scope,standard,field,currency,unit,source,revision)|精确金额或 null、披露与可用时刻、撤回标志；保留旧 instrument 关联，迁移多股同发行人必须消歧
事件|action(source,action_id,revision)、member(pool,id,from,revision)|标的、类型、权益参数、可用时刻和生效区间
控制库|job(run)、attempt(run,fence)、outbox(stream,seq)、pin(owner,version)|租约到期、心跳、检查点、输入锁、提交令牌；索引状态及到期时间
用户库|workspace(user,id,rev)、watch(group_id,instrument_id)、note(id,rev)、experiment(id,rev)|布局、排序位置、内容哈希、依赖、权限与附件引用
账本库|intent(account,id)、fill(account,broker_fill_id)、entry(account,event,line)|外部订单号、状态序号、币种、借贷、数量和规则版本；按账户时间索引

1. 可信单写目录。校验请求键和载荷，登记 PREPARING，获取父快照及任务令牌。暂存写完分块哈希、校验行数和模式、同步文件，再同卷原子改名并按平台确保持久化。
2. SQLite 单事务重查父版本与令牌，写成员、COMMITTED、水位及 outbox。响应丢失查 request_id；同载荷返回已有结果，异载荷冲突。读者固定版本，只读清单列出的文件。缺件或哈希不符隔离并报警。
3. 启动核对目录和文件。未提交文件进入孤立清单，宽限后仅在无进行中发布、读租约、实验、备份或其他可达版本引用时审批清理。禁止按日期盲删。缓存键含版本、文件身份、大小与修改元数据；变化或恢复即失效，严格审计重新哈希，不承诺抵御恶意同用户替换。
4. 现有 append 重建整快照。先按数据集、市场、年月、标的桶评测，修订仅重写影响分区，新清单复用其余对象。引用计数用可达性扫描复核，故障注入和并读测试通过前维持原协议。
