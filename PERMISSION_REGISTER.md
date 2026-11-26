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
