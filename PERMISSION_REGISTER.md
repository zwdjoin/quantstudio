# 权限登记
|项|原因/范围|命令|网络目标|结果|撤销|
|---|---|---|---|---|---|
|初次写入|创建round2|Python Path.mkdir|无|沙箱拒绝Operation not permitted|无需|
|目录创建|仅第二轮结果目录|mkdir -p /Users/zwd/work/project/qc/qc技术验证/pfrt_v0.20/round2/results|无|批准并成功|目录可移除；证据须保留|
|工程准备|生成基线/治理/报告，仅v0.20|python3 /private/tmp/pfrt_round2_a.py|无|本登记由已批准准备脚本生成|无系统修改|
|本地Git|现有项目初始化、基线提交、独立分支|另行批准实际命令并保留输出|无|待执行|保留历史，不自动删除|
|依赖下载及Rust|原生编译和FastAPI缺失|待确定完整版本及命令再申请|pypi.org/files.pythonhosted.org、registry.npmjs.org、static.rust-lang.org、crates.io等需逐项确定|未申请/未执行|若安装仅项目级|
禁止系统服务、真实数据/付费AI、远程推送、系统设置更改；没有此类授权。

已批准执行 python3 /private/tmp/pfrt_round2_finalize_a.py：仅本地Git初始化、历史快照提交、第二轮分支、治理自测、证据保存和阶段提交；无网络。执行记录GIT_SETUP.json。无后台服务或系统配置需要撤销。

Python依赖重装：批准命令 python3 /private/tmp/pfrt_round2_install_python.py；作用域round2/.venv、round2/.cache/pip、锁和独立结果；网络pypi.org/files.pythonhosted.org；仅二进制wheel，完整传递依赖版本/hash锁；执行记录PYTHON_INSTALL_20261126T143150Z.json。第一轮环境保留；无系统配置需撤销。

Rust安装：批准执行 python3 /private/tmp/pfrt_round2_install_rust.py；bootstrap SHA256 d890e2fef6fa991b19cde2e608199bc1dca4e37f41f884edf8849ff693048de6；下载static.rust-lang.org；项目级.cargo/.rustup，--no-modify-path及minimal；实际Rust 1.100.0已锁定；记录RUST_INSTALL_20261126T143257Z.json。无系统服务或shell设置修改。

批准执行 python3 /private/tmp/pfrt_round2_lock.py：仅round2复制历史PoC代码并建立第二轮Node/Rust完整锁；npm安装关闭scripts；网络registry.npmjs.org、index.crates.io；不运行原型、不构建安装包、不改第一轮；执行证据DEPENDENCY_LOCK_20261126T143503Z.json。

## M0.2-B已批准操作登记
以下命令均以项目v0.20为工作目录，仅修改round2和第二轮报告。每项均无系统配置需撤销，后台/原生测试进程已清理；环境/编译缓存可在另获清理授权后移除，证据应保留。
|完整命令|目的/路径|网络目标|执行结果|
|---|---|---|---|
|python3 /private/tmp/pfrt_round2_lock.py|隔离Node/Rust依赖及锁round2|registry.npmjs.org/index.crates.io|成功，DEPENDENCY_LOCK记录|
|python3 /private/tmp/pfrt_round2_pass_a.py|门禁复核/本地阶段提交|无|退出0，8d85c59|
|round2/.venv/bin/python -B round2/storage_test.py|合成存储/故障注入，仅round2/data|无|前三次失败证据保留，最终百万/千万成功；临时数据已清理|
|python3 /private/tmp/pfrt_round2_fix_storage.py|修复SQL别名|无|成功，历史失败不改|
|python3 /private/tmp/pfrt_round2_fix_storage_copy.py|修复DuckDB COPY接口|无|成功，历史失败不改|
|python3 /private/tmp/pfrt_round2_fix_sampler.py|修复已退出子进程采样竞态|无|成功，仍保留采样局限|
|python3 /private/tmp/pfrt_round2_prepare_native.py|FastAPI/React/CSP原型|无|成功，限定127.0.0.1|
|python3 /private/tmp/pfrt_round2_build.py|Tauri实际编译/app与dmg打包；项目target|index.crates.io/static.crates.io|首次缺图标失败保留，第二次成功|
|python3 /private/tmp/pfrt_round2_fix_icon.py|生成合成图标/复制测试脚本|无|成功，无金融图片或真实数据|
|round2/.venv/bin/python -B round2/api_native_test.py|回环服务/真实原生启动及终止、认证与异常|无|局部通过，资源项BLOCKED，退出2；测试进程已停止|
|python3 /private/tmp/pfrt_round2_report_b.py|汇总证据、复核、第二轮报告和本地Git提交|无|执行记录见最终Git提交|
替代方案均为相应测试保持BLOCKED；未使用真实数据API、付费AI、sudo、系统服务、系统安全设置更改或远程Git推送。

补测准备：python3 /private/tmp/pfrt_completion/apply.py，仅更新round2原生重连/API与补测代码，保留旧结果与代码提交；无网络/真实数据。原始63项基线另行持续复核。

## 未完成项补测授权及执行记录
所有命令作用于现有v0.20/round2及第二轮报告，未使用外网下载、sudo、系统设置更改或远程推送。测试进程结束清理，无后台系统服务需撤销；合成数据自动清理，证据/代码保留。
|完整命令|原因及范围|执行结果|
|---|---|---|
|ps -L|只读确定系统资源字段|初次沙箱拒绝后获准成功；无写入|
|python3 /private/tmp/pfrt_completion/apply.py|补齐重连/资源/提交协议及测试，保留修改前hash|成功|
|round2/.venv/bin/python -B round2/fault_completion_test.py|仅合成目录，12处SIGKILL、8异常、恢复等|两次23/23 PASS|
|env CARGO_NET_OFFLINE=true python3 /private/tmp/pfrt_round2_build.py|沿用锁与缓存离线app/dmg构建|两次成功，无网络|
|round2/.venv/bin/python -B round2/native_completion_test.py|真实原生/回环后台/coalition只读CPU-RSS/Apple Event正常退出|首次6/6，最终7/7 PASS；本次进程清理|
|round2/.venv/bin/python -B round2/api_native_test.py|认证/API/生命周期回归|初次TIME_WAIT探针误判保留，修复后9实际项PASS，资源NOT_RUN由专项覆盖，局部退出2|
|python3 -c 'import socket; s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); s.bind(("127.0.0.1",8765)); print("REUSEADDR port probe succeeded"); s.close()'|区分TIME_WAIT与真实监听，不驱逐服务|成功；短暂绑定后关闭|
|python3 /private/tmp/pfrt_completion/refine.py|探针/遥测串行/CPU差值/重复打开测试|成功|
|python3 /private/tmp/pfrt_completion/apply_scale.py|同一故障协议参数化并保存规模测试|成功|
|round2/.venv/bin/python -B round2/protocol_scale_test.py|同协议百万后千万、4独立读者与发布并行|2/2 PASS|
|python3 /private/tmp/pfrt_completion/fix_legacy_status.py|修正旧脚本资源未执行状态而非伪造通过|成功|
|python3 /private/tmp/pfrt_completion/finalize.py|基线/治理/作用域门禁/原因分析/报告、本地Git提交|结果见最新提交及COMPLETION_*证据|
可替代方案为相应条目NOT_RUN，旧结果不改；不存在需要撤销的系统权限放宽。外部障碍与实现未完成已分别归类。
