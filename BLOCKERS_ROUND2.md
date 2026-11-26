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
