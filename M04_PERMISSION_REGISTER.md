# M0.4 权限登记
操作范围：v0.30内源代码、测试、唯一runs目录和round4/native-target；读取既有Python/Node/Rust环境、既有需求与历史证据。未访问真实账户、密钥、个人资产、供应商API或V0.10写入。
集成测试明确申请后经自动审查放行：项目脚本启动127.0.0.1:8784合成API和127.0.0.1:5184本地前端、独立临时Chrome profile、Tauri合成窗口，结束仅终止本次进程；Chrome/Tauri应用二进制及临时缓存是附加读取/执行范围。离线Cargo编译，未添加外部金融网络目标。前端页面含TradingView署名链接，不主动请求真实行情。
浏览器Playwright默认禁用Chromium沙箱，仅可信本地合成页面+临时profile；原因/限制写browser.json，不将其作为OS安全隔离通过。未开启辅助功能/完全磁盘访问、未更改Gatekeeper/SIP、无sudo、无自动抢焦点。
会话token由run_all随机生成，只进本次子进程环境和临时浏览器sessionStorage，不写证据日志/源码；合成测试凭证不作为正式Web/原生认证设计验收。
实际执行脚本保留round4/audit及ui/test.mjs；评审包MANIFEST.sha256登记脚本与所有附带源码。Git提交的元数据写入按需单独审查，提交仅本轮明确文件，不纳入已有review_exports。
