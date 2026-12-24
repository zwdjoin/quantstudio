# 本地 Provider 与用途证据

M2.8.1 复用 ProviderRegistry，支持只读 CSV 顺序分页和静态 SQLite 主键分页。每个文件绑定一个 dataset/frequency。SQLite 的 bars 表必须使用 INTEGER PRIMARY KEY 行标识，不接受活动 WAL 或回滚日志。输入文件必须在读取期间保持稳定。

服务通过 --local-provider-config 指定受信任的本地配置。配置包含 providers 和 usage_evidence 数组。每个 provider 包含 type（CSV 或 SQLITE）、path、authorization 和单项 capabilities。authorization 使用现有 Authorization 契约。每项 usage_evidence 包含 provider、dataset、use、evidence_sha256、approved_by、status 和可选 expires_at。

用途包括 read_local、retain_local、derive、display_local、cloud_sync、ai_process。缺失、冲突、撤销或过期证据默认拒绝。用途声明不会自动授予其他用途。授权证据由操作者核实，程序不验证供应商合同真伪。不要将配置或凭据提交到仓库。

Data Center 可查询能力和用途状态，执行授权后的连接检查。分页读取通过 ProviderAccess 提供取消、速率和页数限制及无原始记录的日志。此切片未启用外部供应商、自动导入或云端处理。

只读预览接口要求同时具备 read_local 和 display_local，返回前再次核验。单批响应限制为 1 MiB，超限拒绝。访问成功、拒绝和失败仅记录来源、数据集、状态和行数，不记录原始字段。预览不会创建导入版本。

已配置来源可在界面暂停或启用。开关只限制访问，不授予许可。连接检查与分页读取在结束前复核开关，设置变更及连接检查写入本地审计。源路径和授权证据仍由受信任的本地配置管理。
