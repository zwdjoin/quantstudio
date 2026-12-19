# 复现说明（导出说明，未在本次执行）
原目录结构位于 project/。先将其复制到新的可写工作目录；不要在唯一证据副本上跑会写入results的脚本。

## 环境
macOS Apple Silicon、CLT，以及记录版本的Python/Node/Rust工具链。依赖目录和系统工具不随包分发；离线有缓存时优先使用缓存，网络下载及系统工具安装需另行授权。
```sh
cd project
python3 -m venv round2/.venv
round2/.venv/bin/python -m pip install --require-hashes -r round2/requirements-python.lock
cd round2
npm ci
cd ..
python3 -B -m unittest discover -s round2 -p 'test_*.py' -v
cd round2/m02c
../.venv/bin/python -B -m unittest -v test_acceptance
```
以上依赖安装会下载，导出任务没有执行它们。锁文件保留真实内容；若当前平台无对应wheel，应报告缺依赖而不绕过锁。

## 源码及路径
部分脚本硬编码旧绝对路径，在导出副本中统一替换为 <PROJECT_ROOT> / <USER_HOME>，这些是脱敏标记，不是可运行路径。先在单独复现副本中逐项替换为新目录，保持审计记录；勿把脱敏导致的基线hash差异判定为原始项目损坏。FILE_MANIFEST.csv同时提供原始和导出hash。
原始63项基线校验器需要原始字节及原始文件布局；脱敏包不是字节完全相同的基线备份。本轮已有BASELINE_VERIFY/FINAL_QUALITY证据保留，本次未重跑。

## 本轮实际脚本入口（需要重建应用及建立独立合成目录，按顺序选择执行）
```sh
round2/.venv/bin/python -B round2/storage_test.py
round2/.venv/bin/python -B round2/protocol_scale_test.py
round2/.venv/bin/python -B round2/native_completion_test.py
round2/.venv/bin/python -B round2/m02c/build_local.py
round2/.venv/bin/python -B round2/m02c/storage_extended.py
round2/.venv/bin/python -B round2/m02c/session_race_test.py
round2/.venv/bin/python -B round2/m02c/soak.py 1800
round2/.venv/bin/python -B round2/m02c/timed_foreground_test.py
```
构建先用现有TypeScript/Vite生成dist，再用Cargo/Tauri构建；Cargo.lock及tauri.conf.json保留。build_local.py默认离线、2编译任务，完整命令可见原脚本及BUILD记录。安装/升级脚本依赖既有多版本DMG；该包排除了DMG，不能直接重跑这部分，必须先按原版本源码和配置分别重建。历史Git对象未包含，单靠当前源码无法还原全部旧版本；提交号见审计索引，完整历史需项目方提供。资源coalition为macOS测试接口，Windows/Linux须另行适配及实测，历史Linux局部参考证据不能冒充第二轮Linux验证。
real_backup_validation.py依赖历史soak备份；该数据未包含，必须先在独立目录重建合成数据和备份，不能把新生成结果当旧证据。
计时脚本需要人工操作原生窗口；52ms是click处理器到新连接首条有序WS消息，不含OS点击派发延迟，也不是窗口focus恢复时间。

## 合成数据
- storage_test.py: range(n)，id及100+i%100；先1,000,000后10,000,000；无随机数，seed不适用。
- publication.py/protocol_scale_test.py: range(n)，value=id*2；同上两种规模；无随机数，seed不适用。
- m02c/storage_extended.py: 1m/10m分钟行 + 10,000发行人×2财务修订=20,000行；确定性公式、PIT及每20个NULL；无随机数。
- m02c/mixed_store.py: 每版本20,000分钟行、1,000发行人×2=2,000财务行，收入包含版本v；无随机数。
现存每个排除数据文件的字节数/SHA256、Parquet记录数/模式见audit/EXCLUDED_DATA_INVENTORY.csv及SCHEMAS。模式读取失败如实保留，可能是故障夹具。临时目录已被历史测试清理的百万/千万数据无法补录原始单文件hash，已有测试JSON中的目录总大小、manifest/hash与生成公式是现存证据，不重新生成补齐。UUID、随机会话不是数据生成seed，凭证不导出。没有保存的随机seed不得推断。
