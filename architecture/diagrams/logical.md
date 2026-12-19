# 逻辑边界

```mermaid
flowchart TD
 Client[桌面与本机 Web] --> API[会话与用例层]
 API --> Read[行情与历史查询]
 API --> Jobs[持久任务]
 Jobs --> Work[计算与研究进程]
 Work --> Read
 Read --> Data[版本化数据中心]
 API --> Assist[受限 AI 代理]
 Assist --> Read
 Assist --> Notes[知识检索]
 Human[另行授权的人] --> Gate[独立交易风控]
 Gate --> Exec[交易执行器]
```
