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
