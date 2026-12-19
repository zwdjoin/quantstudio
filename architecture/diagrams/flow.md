# 金融数据流向

```mermaid
flowchart LR
 Source[授权来源] --> Raw[原始批次]
 Raw --> Check[主数据与口径校验]
 Check -->|失败| Q[隔离及差异报告]
 Check -->|通过| F[不可变事实文件]
 F --> M[事务发布清单]
 M --> PIT[按时点和池读取]
 PIT --> View[行情及报表]
 PIT --> Derived[指标与因子]
 Derived --> E[实验及结果]
 E --> Note[报告与知识链接]
```
