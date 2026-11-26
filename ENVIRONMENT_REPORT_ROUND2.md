# 第二轮环境
Apple M5，10核，16GB；macOS26.6.2 arm64，CLT已安装；Python3.9.6、Node26.4.0、npm11.17.0、Git2.50.1。
可用磁盘首次观测773865600KiB（约738GiB）；vm_stat自由页很少，不等同应用可用内存，1000万测试前重新评估。
现有隔离Python：DuckDB1.4.2/NumPy2.0.2/psutil7.1.3。FastAPI/Uvicorn/websockets及Rust/Cargo缺失；不下载。
初次受限sysctl/ps拒绝，不扩大权限绕过；授权工程准备进程的观察单独保存ENVIRONMENT.json，不替换初次失败。
端口已有其他应用占用；不终止已有进程。无第二轮测试服务启动。
原始命令/退出码见round2/results/ENVIRONMENT.json。
