# 阻塞登记
B01：Rust/Cargo缺失；需单独批准项目级安装及网络下载，Tauri原生构建BLOCKED。
B02：FastAPI/Uvicorn/websockets缺失；需兼容Python3.9的锁定版本及网络安装授权。
B03：现有目录没有Git仓库；初始化与分支/提交待执行，不能伪造历史。
B04：M0.2-A完整依赖锁未完成；M0.2-B不得越过阶段门禁。
B05：Windows/Linux无测试环境，NOT_RUN。
B06：POC-02独立待执行，无合法数据凭证及授权BLOCKED；不购买不采集。
B07：1亿行未批准资源预算，不执行；不填满系统磁盘。
初次只读sysctl和ps拒绝、mkdir拒绝均作为环境失败记录保留，不当作产品失败或完整通过。

B03实际结果以GIT_SETUP.json及GIT_BRANCH.json为准；已建立独立分支时该项解除。工程准备首次输出解码失败已保留PREPARATION_FAILURE.json。

## 依赖安装增量记录
Python依赖已在round2/.venv安装并按完整版本及SHA256锁定，pip check及导入通过。实际版本：{"fastapi": "0.128.8", "uvicorn": "0.39.0", "websockets": "15.0.1", "duckdb": "1.4.2", "numpy": "2.0.2", "psutil": "7.1.3"}。Rust安装成功：True，详细结果见round2/results/DEPENDENCY_INSTALL_SUMMARY.json。
旧环境检测为安装前事实，B01/B02安装缺失项以此增量记录为准；完整Tauri Cargo锁及第二轮前端工程仍待准备，M0.2-A继续BLOCKED，POC-01/03未执行。

依赖锁补齐后：M0.2-A完整工程门禁退出码0，证据M02A_GATE_AFTER_LOCKS.json/M02A_AFTER_LOCKS_EXIT.json。允许进入M0.2-B；不表示任何完整PoC或产品验收通过。旧BLOCKED快照保留。
