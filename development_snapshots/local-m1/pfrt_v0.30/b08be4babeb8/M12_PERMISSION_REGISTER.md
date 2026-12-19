# M1.2权限及操作登记

授权范围：用户M1.2任务明确允许当前v0.30正式前后端开发、合成数据生成、测试、构建及本地原生运行；不涉及真实交易或未授权供应商。

|操作|路径/网络目标|实际边界|
|---|---|---|
|代码/契约/文档/证据写入|当前v0.30|历史测试与V0.10需求不编辑；保留旧验收事件|
|本地Git阶段快照与分支|本项目.git|m11-center-end-20261128；mvp/m1.2-market-terminal；独立提交，不强制推送|
|正式Python及Node|.m101/venv；apps/web/node_modules|独立正式环境，无新增Python依赖；历史Cargo仅复用下载缓存|
|原生编译|.m12/target|锁定Rust依赖，review-probe仅增加本应用测试观测及自身快照；默认构建无测试观测入口|
|浏览器验证|独立临时配置；127.0.0.1:5184/8785|Chromium sandbox启用；不复用个人浏览器配置，不访问真实金融站点|
|本地API|仅127.0.0.1:8785|精确Origin/Host、Web Cookie/Tauri临时Bearer分界，未开放外部监听|
|原生运行与资源采样|本项目应用及其WebKit辅助进程|按次自动审批启动/读取进程元数据；无sudo、全盘、辅助功能或系统保护更改|
|原生内容快照|本项目WKWebView→docs/quality/m12-runs内固定文件|不截取其他窗口；CUA工具超时记录保留；不扩大系统截图权限|
|真实供应商/账户/不可信脚本|未访问|BLOCKED/DISABLED|

脚本原文保存在scripts/m12_*.py/.mjs/.js，最终执行文件SHA-256见M12_SCRIPT_HASHES.json及M12_REVIEW/MANIFEST.sha256。涉及启动和重启的仅是本轮创建的API/浏览器/原生进程；凭证以运行时随机值传递，不写入源码、Git或结果日志。.m12运行时文件0600/0700只是文件权限，不是同用户隔离。

未申请永久扩权；未关闭SIP、Gatekeeper或浏览器sandbox；未使用sudo。macOS以外平台、正式签名安装、远程认证与产品安全隔离未验收。

收尾增量：本轮用户明确批准退市夹具契约迁移。旧源码和绑定另存docs/quality/contracts/m12-v1，并保留收尾前Git标签m12-pre-closeout-865408a。新旧测试断言不降低。DATA回归与--accept为分离操作，新的独立验收事件保存在原账本。

合成数据派生版本仅发布至`.m12/closeout/market`，基础不可变版本文件在原目录和备份目录按哈希核对。正式/Review应用、独立浏览器及本机HTTP静态服务只访问127.0.0.1:5184/8785；新脚本与执行源码哈希列入M12_CLOSEOUT_REVIEW清单及M12_CLOSEOUT_SCRIPT_HASHES.json。人工原生操作没有代做或扩权，维持NOT_RUN。原日志原有空白不为格式检查重写；仅本轮CSV使用LF。
