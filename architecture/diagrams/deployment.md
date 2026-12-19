# 部署与文件访问

```mermaid
flowchart LR
 subgraph Local[本机]
 T[Tauri WebView] -->|loopback| B[Python 后台]
 W[浏览器] -->|loopback| B
 B --> S[(SQLite)]
 B -->|只读查询| P[(Parquet)]
 B -->|派发| K[隔离工作进程]
 K -->|只读快照| P
 K --> G[暂存区]
 B -->|发布并回收| G
 B -->|单写| P
 end
 B -.经许可采集.-> V[供应商]
 B -.未来独立认证.-> R[Linux 计算节点]
```
