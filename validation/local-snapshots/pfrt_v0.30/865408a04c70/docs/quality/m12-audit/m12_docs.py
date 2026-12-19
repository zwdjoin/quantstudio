from pathlib import Path
import csv,json
r=Path('/Users/zwd/work/project/qc/qc技术验证/pfrt_v0.30')
docs={
'MARKET_UI_SPEC.md':'''# M1.2 专业行情界面契约
当前实现是合成历史行情研究界面，非实时真实行情终端。React/TypeScript共享前端；Tauri 2本机WebView承载。Lightweight Charts负责日线、成交量、十字光标、缩放、拖动；TanStack Table/Virtual负责完整排序、筛选和有限DOM虚拟行。未实现页面明确显示未实现。

默认深色高密度主窗口：一级导航、代码/名称搜索、左侧行情和自选、中央历史K线、右侧概况、底部连接状态。支持基础浅色主题；自定义主题只保留扩展方向。自选、工作空间均使用instrument_id。当前8个可选展示字段，不声称31字段或流式实时行情验收。

所有金融数据来自正式只读API。行情行标明实际历史条数；显示合成属性、版本、数据源、质量、PIT查询时点、原始/指定基准复权研究口径。当前目录报价是历史查询时点内最后可用日线，非当前实时快照。停牌行有SUSPENDED与空OHLC；无记录显示缺失，不补零。前端Number只用于绘图与排序展示，不作为金融计算结果生产者。

切换标的取消旧请求并以generation检查迟到响应；超时15秒显示错误；后台健康探测每3秒，只读取连接状态，不生成行情。窗口隐藏不影响独立Python后台；后台重启后Web需要重新配对，Tauri在同一受控运行生命周期中使用运行时能力。完整公式、指标叠加、估值与回测不在本轮范围。

验收分浏览器、原生WebView DOM事件、原生真实指针操作三类；不能相互替代。原生截图由本程序WKWebView自身快照获得，不读取其他窗口。''',
'MARKET_API_CONTRACT.md':'''# 本机行情API v1
服务入口为pfrt.market.serve；只绑定127.0.0.1:8785。未接入原基础health服务，业务API需明确启动。运行时注入不同用途随机凭证；无硬编码凭证、真实供应商或交易接口。

先验证Host严格等于127.0.0.1:8785，Origin只允许http://127.0.0.1:5184及macOS tauri://localhost。无Origin、null或通配来源拒绝。Web POST /session用一次性配对码换取HttpOnly、SameSite=Strict的一小时Cookie，仅HTTP本机使用；进程重启会清除会话并要求重新配对。Tauri主窗口从受来源检查的IPC读取仅在内存中的临时Bearer；Web来源不能使用此Bearer。此设计是本机评审边界，不声称抵御同用户恶意进程或已攻陷的WebView。Windows/Linux原生Origin未验收。

请求体累计最大64KiB，未知字段由Pydantic拒绝。查询最大100标的、10000行；K线最大10001行。重型Center/DuckDB查询通过最多2个工作线程执行，等待名额超过200ms返回503，非事件循环内同步计算。生产级进程隔离、持续并发负载与正式远程认证未验收；不开放外部网络服务。

|方法与路径|请求|响应|
|---|---|---|
|GET /api/v1/bootstrap|必填as_of（带时区）|持久化目录及最后可用历史报价、版本/源/质量/合成标记、自选配置|
|GET /api/v1/master|on日期、search≤80字符|含别名历史与历史状态的标的，最多1000条|
|GET /api/v1/calendar|on日期|历史交易时段、前/后一交易日|
|POST /api/v1/bars|instrument_id/start/end/as_of/price_view/anchor|原始或指定基准复权研究日线、成交量/金额及版本元数据|
|POST /api/v1/query|MarketQuery：version/dataset/as_of/instruments/start/end/limit|facts/actions/factors/market_bar原始事实；显式时点且锁定版本|
|GET /api/v1/preferences|无|revision及workspace|
|PUT /api/v1/preferences|expected_revision及workspace|CAS提交后的revision；冲突409|

契约源为正式Pydantic；packages/contracts/market-schema-v1.json、market-openapi-v1.json及market.ts由scripts/m12_contracts.py生成并检查一致性。响应包有正式Schema；多数据集rows的字段和主键沿用DATA_SCHEMA.md，当前OpenAPI rows仍为通用对象，未声称逐字段响应验证已经完备。

错误：401 AUTH_REQUIRED；403 HOST_DENIED/ORIGIN_DENIED；413 BODY_LIMIT；422请求Schema/金融校验/查询范围错误；409 PREFERENCE_CONFLICT；503 CAPACITY_LIMIT。没有发布金融数据、执行脚本或交易接口。

日线成交量单位为股，合法数量为非负整数（Decimal文本，禁止小数股）；成交额CNY。复权价只为研究视图，非账户成交价。财务事实保留原始unit（CNY/CNY_1000）和Decimal文本；不在查询中静默换算。未来标准化视图必须带原始事实引用、目标单位及转换版本，当前未实施。''',
'WATCHLIST_MODEL.md':'''# 自选模型
存放在独立preferences.sqlite的事务表preferences；不混入不可变金融快照或数据中心备份。id=1、revision整数、body JSON。groups是组名到有序instrument_id数组的映射；上限20组、每组1000项，组内禁止重复、未知标的拒绝；组名1–40字符。

支持新建/删除组（保留至少一组）、添加/移除标的、上下移动、按组展示。显式保存工作空间时一并提交；未保存修改只存在内存。保存采用BEGIN IMMEDIATE和expected_revision比较并交换；冲突409由用户处理，绝不静默覆盖。代码或名称改动不改变统一ID。当前单本机用户配置，不声称多用户权限隔离。
''',
'WORKSPACE_MODEL.md':'''# 基础工作空间模型
Workspace Schema记录instrument_id、start/end、显式带时区as_of、raw/adjusted、anchor、theme、fields及groups。由正式Pydantic验证，查询日期范围须有效；原始数据版本在服务启动时锁定并显示，不因恢复工作空间自动切换版本。字段在8个可展示字段白名单中选择，至少1个，不允许重复；主题dark/light。

工作空间和自选共享事务提交及revision；每次连接读取当前配置，首次连接才恢复，断线重连不覆盖尚未保存的界面修改。无财务行情复制进个人配置。后台连接与数据查询错误分开处理，选择切换有取消与generation保护。此轮为单窗口基础布局，不含多标签/分屏布局编辑器。
''',
'M12_DEVELOPMENT_GUIDE.md':'''# 可重复执行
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
''',
'M12_STORAGE_IMPROVEMENT_PLAN.md':'''# 增量存储后续改进任务（实施前候选）
当前Center.append完整重建不可变快照。当前规模测试仅证明该实现可复现，不证明全市场采集效率或多写者安全。

|任务|依赖|验收|
|---|---|---|
|TASK-M12-STOR-01 分区不可变文件与版本清单|数据键/版本契约评审|修订只产生受影响分区，原数据不改|
|TASK-M12-STOR-02 新旧版本引用复用|STOR-01|未变分区引用复用、PIT及完整性一致|
|TASK-M12-STOR-03 增量分区协调发布|STOR-02|发布故障矩阵、幂等、崩溃确认|
|TASK-M12-STOR-04 引用计数与安全清理|STOR-03及研究引用契约|历史研究引用保护、孤立文件宽限、安全备份恢复|
|TASK-M12-STOR-05 真实规模采集前验证|STOR-01至04及合法授权|真实目标规模吞吐/RSS/磁盘/P95、修订影响范围及可信单写者边界|

以上为正式待办，未在本轮全面重写或标为完成；真实全市场采集前必须完成适用验证。'''
}
for f,t in docs.items():(r/f).write_text(t)
# Requirements are derived from existing traceability; never create historical source text.
base=list(csv.DictReader((r/'MVP_TRACEABILITY.csv').open()));selected=[x for x in base if x['m1_task']=='M1-UI' or x['requirement_id'] in ['REQ-PRODUCT-0004','REQ-DATA-0001','REQ-DATA-0002','REQ-DATA-0004','REQ-MASTER-0001']]
with (r/'M12_TRACEABILITY.csv').open('w') as f:
 w=csv.writer(f);w.writerow(['requirement_id','source_ids','confirmation_status','original_task','original_test','original_acceptance','current_task','current_test','current_acceptance','status'])
 for x in selected:w.writerow([x[k] for k in ['requirement_id','source_ids','confirmation_status','original_task','original_test','original_acceptance']]+['TASK-M12-UI' if x['m1_task']=='M1-UI' else 'TASK-M12-API','scripts/m12_tests.py;scripts/m12_browser.mjs;scripts/m12_native_probe.js','AC-M12-SYNTHETIC','PENDING_INDEPENDENT_REVIEW; historical original acceptance unchanged'])
