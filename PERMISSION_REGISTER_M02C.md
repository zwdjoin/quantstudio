# M0.2-C权限登记
全部写入范围：现有v0.20/round2/m02c及新增本批报告、批准的.gitignore。用户选真实30分钟、延期72小时与真实休眠，确认一次手动关闭窗口。无sudo/真实凭证/真实金融API/付费AI/远程推送/安全设置更改。
|完整命令/入口|目的/授权范围|网络|结果/撤销|
|---|---|---|---|
|python3 /private/tmp/pfrt_m02c/setup.py|hash/隔离代码及项目安装运行目录|无|成功；旧资产保持|
|python3 /private/tmp/pfrt_m02c/build.py；round2/.venv/bin/python -B round2/m02c/build_local.py|缓存离线编译及项目app/dmg，本地ad-hoc，不访问签名密钥|无|成功；无系统修改|
|python3 /private/tmp/pfrt_m02c/copy_tests.py、copy_fixed.py、copy_security.py、copy_upgrade.py、copy_upgrade_runner.py、copy_storage.py、copy_v3.py、copy_real_backup.py、copy_probe.py|保存本批代码/测试|无|成功，仅项目内|
|round2/.venv/bin/python -B round2/m02c/install_test.py；install_fixed.py；install_v3.py；run_upgrade.py|hdiutil verify、readonly attach到项目mounts、ditto到项目install、codesign/spctl原状检查、detach；升级回退|无|初始签名失败保留，修复后完整性/安装升级通过，spctl仍拒绝ad-hoc；挂载正常卸载|
|python3 /private/tmp/pfrt_m02c/fix_packaging.py；prepare_upgrade.py|资源/本地签名/窗口审计及版本|无|成功，无安全机制关闭|
|python3 /private/tmp/pfrt_m02c/fix_session_handoff.py；copy_race_test.py；round2/.venv/bin/python -B round2/m02c/session_race_test.py|原子会话发布/限定自动交接及并发回归，撤销过期立即拒绝|无|60轮换/4并发/180延迟请求通过，旧失败保留|
|round2/.venv/bin/python -B round2/m02c/security_test.py|动态随机会话、权限/路径/越权/日志、单实例/窗口关闭|无|8组通过；仅合成凭证runtime内|
|round2/.venv/bin/python -B round2/m02c/soak.py 1800|回环8766及项目安装副本，独立采集/研究/备份、受限压力/本次进程暂停重启|无|原始多次早停保留；最终后台完整30分钟，UI独立非通过；本次进程清理|
|python3 /private/tmp/pfrt_m02c/prepare_soak.py、fix_mixed.py、restart_soak.py、fix_visibility.py、fix_focus_probe.py、prepare_final_soak.py、correct_scope.py、separate_subtests.py、finish_separation.py、mark_activation_blocker.py|夹具/时长/可见性与独立门禁、工作者存活保护|无|成功；不禁用App Nap/后台节流/系统设置|
|python3 /private/tmp/pfrt_m02c/diagnose.py|仅读本项目匹配崩溃报告异常字段|无|未找到，不读取其他应用报告/凭证，不改项目外文件|
|python3 /private/tmp/pfrt_m02c/diagnose_lifecycle.py；filter_lifecycle.py|定向本项目23:23:30～23:24:10终止日志并剔除聚合无关内容|无|正常退出0证据保留，无系统日志修改|
|round2/.venv/bin/python -B round2/m02c/probe_activation.py；python3 /private/tmp/pfrt_m02c/fix_activation_loop.py|公开AppKit精确PID与CFRunLoop实际前台探测|无|请求接受但active未确认，记录BLOCKED；不申请AX/改系统控制|
|CUA getApp(local.pfrt.round2)|仅本测试应用窗口检查|无|helper不存在，未成功启动控制；未扩大权限|
|round2/.venv/bin/python -B round2/m02c/storage_extended.py；jobs_test.py；real_backup_validation.py|混合规模、备份故障/恢复、取消重放|无|全部通过，源备份不写，故障只隔离合成副本|
|python3 /private/tmp/pfrt_m02c/npm_audit.py|只发送公开Node依赖名/版本，缓存项目内|registry.npmjs.org安全审计端点|0漏洞；不安装/升级依赖、不外发业务数据|
|python3 /private/tmp/pfrt_m02c/preflight.py|基线、旧10+新10门禁测试、pip一致性|无|通过|
|python3 /private/tmp/pfrt_m02c/review_completed_batch.py|最终证据/报告/秘钥排除、独立本地测试与评审提交|无|见本批提交，不推送|
所有安装、缓存、合成数据与会话路径Git忽略。无后台系统服务或安全设置需撤销；可另获清理授权后清理测试运行数据，历史证据保留。界面激活和正式分发阻塞不绕过，替代为保留非通过结论。
