# 研究调用顺序

```mermaid
sequenceDiagram
 participant U as 研究工作区
 participant A as 用例层
 participant D as 数据中心
 participant J as 任务协调者
 participant W as 研究进程
 U->>A: 指定历史池与时点
 A->>D: 授权并固定版本
 D-->>A: 快照引用
 A->>J: 提交策略及输入锁
 J-->>U: 经用例层返回 run_id
 J->>W: 分配租约和快照
 W->>D: 按历史时钟读数据
 W->>W: 指标与筛选、规则与记账
 W-->>J: 暂存摘要和令牌
 J->>J: 校验后提交实验
 U->>A: 读取实验并关联笔记
```
