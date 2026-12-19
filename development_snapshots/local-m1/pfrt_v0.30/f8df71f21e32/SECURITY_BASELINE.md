# 安全基线
仅127.0.0.1开发健康服务；校验Host，拒绝浏览器Origin与WebSocket，限制总body 64KiB；不含业务API/生产认证/凭证IPC/文件命令能力，不将本机loopback当认证。
不访问个人金融资产和交易账户；不可信Python、实盘禁用。无SIP/Gatekeeper变更、无sudo或完全磁盘访问。日志仅基础事件、端口，不写请求body/token。真实数据授权BLOCKED，SDK只读边界未启用执行。
普通Web与Tauri认证、OS隔离、密钥安全存储、生产网络/服务权限均待专项验收，未通过不得开放外部监听。ASGI测试与平台能力枚举不是跨平台/OS隔离通过。
