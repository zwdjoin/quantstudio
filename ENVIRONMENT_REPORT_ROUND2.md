# 第二轮环境
Apple M5，10核，16GB；macOS26.6.2 arm64，CLT已安装；Python3.9.6、Node26.4.0、npm11.17.0、Git2.50.1。
可用磁盘首次观测773865600KiB（约738GiB）；vm_stat自由页很少，不等同应用可用内存，1000万测试前重新评估。
现有隔离Python：DuckDB1.4.2/NumPy2.0.2/psutil7.1.3。FastAPI/Uvicorn/websockets及Rust/Cargo缺失；不下载。
初次受限sysctl/ps拒绝，不扩大权限绕过；授权工程准备进程的观察单独保存ENVIRONMENT.json，不替换初次失败。
端口已有其他应用占用；不终止已有进程。无第二轮测试服务启动。
原始命令/退出码见round2/results/ENVIRONMENT.json。

## 依赖安装增量记录
Python依赖已在round2/.venv安装并按完整版本及SHA256锁定，pip check及导入通过。实际版本：{"fastapi": "0.128.8", "uvicorn": "0.39.0", "websockets": "15.0.1", "duckdb": "1.4.2", "numpy": "2.0.2", "psutil": "7.1.3"}。Rust安装成功：True，详细结果见round2/results/DEPENDENCY_INSTALL_SUMMARY.json。
旧环境检测为安装前事实，B01/B02安装缺失项以此增量记录为准；完整Tauri Cargo锁及第二轮前端工程仍待准备，M0.2-A继续BLOCKED，POC-01/03未执行。

M0.2-B实际结果：Rust/Cargo1.100.0、Tauri CLI2.12.6；Node/Rust完整依赖锁已建立。真实原生app/dmg编译成功；百万/千万测试前磁盘剩余约738GiB，未执行1亿。全部资源测量为运行观测，不是系统硬限制。最终使用包版本及锁见round2目录。

## 未完成项重新执行后的增量评审
补测未新增网络依赖。macOS资源归属通过libproc proc_pidinfo flavor20（40字节coalition结构）实际验证；WebKit辅助进程ppid=1，同coalition归属可测。测试全程使用现有项目级工具链。磁盘空间预算/临时数据约束未变。
