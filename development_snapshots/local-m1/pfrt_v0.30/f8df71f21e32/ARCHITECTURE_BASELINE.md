# 正式工程架构实施基线（未冻结）
Python模块化单体+独立后台；FastAPI REST/WebSocket；React/TS共享前端+Tauri2；SQLite事务目录、不可变Parquet、DuckDB只读分析；Lightweight Charts及TanStack Table/Virtual；统一指标状态机和受控公式；持久任务与有界独立进程。上述为沿用方向，不重新选型或引入微服务。
正式代码不import poc/round2/round3/round4；PoC只作为独立复现对象。生产迁入必须有ADR/版本语义/黄金与安全及迁移验收，不能把历史局部门禁外推。
领域归属：master标的/日历，datasets标准化/PIT/manifest及发布，indicators唯一口径，backtest记账/成交事件，jobs租约与fencing，platform认证/审计/恢复；接口跨域，无跨域直写。独立工作进程只读快照、写staging，主提交协调者权威发布；租约不等于进程已停止。
平台边界backend/src/pfrt/platform.py仅报告未验证能力；macOS/Windows/Linux服务安装、密钥和沙箱适配待实现。0600不隔离同用户。Web/原生认证分别设计，初始化无业务IPC/外部API。完整性缓存需绑定文件身份/尺寸/时间/manifest/验证级别，不能将mtime缓存冒充密码学防篡改；对抗性同用户修改和恢复策略仍候选。
