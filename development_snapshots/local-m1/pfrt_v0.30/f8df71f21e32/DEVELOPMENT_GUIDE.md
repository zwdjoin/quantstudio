# 开发说明
推荐Python3.11/3.12；本机兼容检查可用既有3.9环境，生产解释器版本待平台矩阵确认。Node26已实测；其他平台需CI后确认。
正式安装：python3 -m venv .m1/venv；.m1/venv/bin/python -m pip install -r requirements.lock；.m1/venv/bin/python -m pip install --no-deps -e .（构建隔离会安装pyproject指定setuptools）。Windows用.m1\venv\Scripts\python。锁文件为本次环境解析的精确运行依赖版本，平台包有差异需评审再更新，不声称跨平台锁已验证。
前端：npm ci --prefix apps/web --cache .m1/npm-cache；npm run build --prefix apps/web。开发npm run dev --prefix apps/web。基础服务：PYTHONPATH=backend/src python -m pfrt --port 8785；只开放健康检查，UI本阶段不连接业务服务。
统一检查：PYTHONPATH=backend/src python scripts/m10_check.py；可通过M10_PYTHON指定本地Python测试环境（启动本脚本的解释器即实际测试环境）。输出独立UTC+UUID目录，保留失败。本机可复用round2/.venv/bin/python及既有Node依赖，仅测试环境复用，不import历史业务代码。
桌面：先Web构建，再在apps/desktop执行cargo build --locked --release并设置CARGO_TARGET_DIR=.m1/target绝对路径；使用Tauri CLI构建时--no-bundle，初始化不验证签名分发。Rust/Cargo依赖版本以Cargo.lock为准，macOS/Windows/Linux工具链准备分别待验证。桌面构建未执行则门禁NOT_RUN。
打包：python scripts/m10_review.py <run目录>，按同一文件列表生成manifest与轻量包并重新开包校验。初始化不运行业务数据迁移；后续金融模块按M1_BACKLOG和DEFECT_REGISTER实施。
