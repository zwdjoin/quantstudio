# 可重复执行
在v0.30根目录使用独立正式Python环境.m101/venv（来源为requirements.lock/requirements-quality.lock，不复用历史Python环境），apps/web为独立Node依赖。没有新增Python依赖；macOS快照使用已锁定Rust依赖，review-probe编译特性才开放测试观测与固定目录快照，默认原生构建没有该入口。

```sh
.m101/venv/bin/python -m pip install -r requirements.lock -r requirements-quality.lock
npm ci --prefix apps/web
PYTHONPATH=backend/src .m101/venv/bin/python scripts/m12_prepare.py .m12/market > .m12/prepared.json
PYTHONPATH=backend/src .m101/venv/bin/python scripts/m12_check.py
```

m12_check每次创建唯一目录，实际执行15项新测试、原39项回归、需求治理、安全/契约和前端构建；当前因旧夹具冲突应退出1，不应把非零忽略后宣称全通过。要求表M12_REQUIRED_TESTS.json绑定测试ID、定义哈希和实际断言最小数。旧39项的定义和原绑定未改。

原生构建使用独立.m12/target：
```sh
export CARGO_TARGET_DIR="$PWD/.m12/target"
cargo build --locked --release --manifest-path apps/desktop/Cargo.toml
PYTHONPATH=backend/src .m101/venv/bin/python scripts/m12_launch.py --client desktop
```

Web运行将最后一行改为--client web，在http://127.0.0.1:5184读取页面，配对码从仅本机.m12/runtime/session.json读取，禁止外传；此文件受Git忽略，运行结束清除。0600/0700不代表同用户隔离。

性能及UI测试：设置PFRT_M12_RUN为一个新建docs/quality/m12-runs下目录；m12_benchmark.py自动创建唯一子目录；浏览器用node scripts/m12_browser.mjs独立临时配置。基于正式服务和合成数据，不读个人配置。原生测试特性：cargo build --locked --release --features review-probe；测试应用包放.m12/PFRT M12 Review.app，scripts/m12_native.py采样并调用本应用自身WKWebView快照，不使用其他窗口。其证据不能代表发行版签名/安装/跨平台验收。

目录快照/凭证与依赖构建输出不入Git；代码、契约、测试、失败及关键日志、轻量图片和SHA-256清单入评审包。大型数据按生成器与不可变版本元数据复现，不将合成数据包伪装真实供应商数据。

收尾后的构建与启动以两个独立应用包为准：`scripts/m12_build.py`先构建无观测对象的正式前端及`.m12/PFRT Market.app`，再构建显式review前端及`.m12/PFRT M12 Review.app`。正式启动器只使用前者。当前依赖环境和Cargo下载缓存沿用已锁定的本机工具链，不导入历史PoC业务代码。

```sh
PFRT_M12_RUN="docs/quality/m12-runs/新建唯一运行目录" .m101/venv/bin/python scripts/m12_build.py
PYTHONPATH=backend/src .m101/venv/bin/python scripts/m12_launch.py --client desktop --root .m12/closeout/market
```

构建前创建一个新的运行目录，不复用历史输出。首次复现合成数据时先用m12_prepare.py在`.m12/market`生成基础版本，再执行m12_closeout_prepare.py建立含停牌和缺失的派生版本；旧版本不删除。正式人工步骤与空白记录模板在M12_MANUAL_ACCEPTANCE.md。收尾后完整金融DATA套件51项，行情套件20项，执行入口m12_check.py；总阶段仍含人工NOT_RUN及真实供应商BLOCKED，不表示完整产品通过。
