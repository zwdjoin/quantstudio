# SECURITY_BOUNDARIES

状态：详细设计草案，未冻结，未取消任何原始需求。

后台提交协调者唯一写核心数据；研究只读manifest。普通Web拟同源HttpOnly会话、CSRF/Origin/Host检查；native拟最小IPC会话能力、短期认证，绑定安装与来源。二者尚非新增实现。0600不隔离同用户进程。不可信脚本、真实交易保持禁用。平台服务/密钥存储/安装操作通过platform端口注入，非macOS不得执行macOS适配器。升级恢复保留新增manifest及数据，不用旧快照覆盖现有目录。审批外部脚本先展示内容/hash，实际脚本存audit。
