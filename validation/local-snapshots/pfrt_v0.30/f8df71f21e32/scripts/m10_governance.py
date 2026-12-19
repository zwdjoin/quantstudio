from pathlib import Path
import csv,json,hashlib,subprocess
R=Path(__file__).resolve().parents[1]
def put(p,s): (R/p).write_text(s)
def read(p):return list(csv.DictReader((R/p).open(encoding='utf-8-sig')))
if (R/'docs/management/M04_END_SNAPSHOT.json').exists():raise SystemExit('One-time baseline bootstrap; do not overwrite reviewed governance assets. Edit governance through review.')
req=read('REQUIREMENTS.csv');sources=read('SOURCE_REQUIREMENTS.csv');assert(len(req),len(sources))==(2606,2642)
ids=['REQ-MASTER-0001','REQ-DATA-0001','REQ-DATA-0002','REQ-DATA-0004','REQ-DATA-0007','REQ-DATA-0068','REQ-BACKTEST-0001','REQ-BACKTEST-0002','REQ-PRODUCT-0004','REQ-PRODUCT-0017','REQ-UI-0001','REQ-TASK-0001','REQ-TASK-0006','REQ-TASK-0007','REQ-SEC-0001','REQ-SEC-0006','REQ-SEC-0007','REQ-OPS-0095','REQ-BACKUP-0015']
with (R/'MVP_TRACEABILITY.csv').open('w') as f:
 cols=['requirement_id','source_ids','confirmation_status','source_types','owner','title','m1_priority','m1_task','original_task','original_test','original_acceptance','m1_test','acceptance_criteria','dependencies','scope_status'];w=csv.DictWriter(f,fieldnames=cols,lineterminator='\n');w.writeheader()
 for x in req:
  if x['requirement_id'] not in ids:continue
  module=x['owner'];task='M1-'+module
  w.writerow(dict(**{k:x[k] for k in cols[:6]},m1_priority='P0候选（非原始优先级改写）',m1_task=task,original_task=x['task_id'],original_test=x['test_id'],original_acceptance=x['acceptance_id'],m1_test='TC-M1-'+module,acceptance_criteria='详细见TEST_STRATEGY模块出口；M1.0仅基础工程，不验收本业务条目',dependencies='M1-FOUNDATION;M1-DATA-AUTH;对应缺陷修复',scope_status='MVP实施范围评审候选，模块未实施/未验收'))
entries=[('M1-FOUNDATION','基础配置/无业务健康服务/输入边界/可重复检查','本轮','无','backend/tests/test_foundation.py','基础测试与Web构建通过，历史零修改'),('M1-DATA-AUTH','合法供应商许可/凭证/字段/退市/PIT验证','最高优先级','授权','NOT_RUN','独立许可记录和真实五类数据证据，无授权BLOCKED')]
for owner in sorted(set(x['owner'] for x in req if x['requirement_id'] in ids)):
 entries.append(('M1-'+owner,'设计并实施选定'+owner+'候选需求（详见覆盖层）','后续分批','M1-FOUNDATION;相关DEF任务','TC-M1-'+owner,'对应模块契约、独立黄金、集成/恢复/安全及模块评审完成'))
with (R/'M1_BACKLOG.csv').open('w') as f:
 w=csv.writer(f,lineterminator='\n');w.writerow(['task_id','description','iteration','dependencies','tests','acceptance']);w.writerows(entries)
defects=[
('DEF-IND-01','滚动和混合数量级精度','无','MA大数独立参考/长期随机fsum窗口','repro_ma_precision'),
('DEF-IND-02','HHV/LLV去除无关求和状态','DEF-IND-01','两点1e308极值应有限','repro_extrema'),
('DEF-IND-03','长序列误差与随机黄金','DEF-IND-01','固定seed，对独立窗口/高精度参考比对误差','repro_random'),
('DEF-IND-04','自动修订失效与重建','DEF-DAT-05','新manifest事件使旧缓存失效并全量重建，无手动触发','NOT_RUN'),
('DEF-DAT-01','完整性校验缓存与失效','无','首次hash、命中缓存、外部篡改/替换/重启失效','NOT_RUN'),
('DEF-DAT-02','交易日历排序唯一性','无','乱序及重复日历拒绝发布','repro_calendar'),
('DEF-DAT-03','财务业务键/字段/来源/单位','DEF-DAT-02','未知来源、缺字段/重复业务键/非法值拒绝','repro_fact_source'),
('DEF-DAT-04','公司行动数据验证','DEF-DAT-02','负拆分/无效日期/重复及来源拒绝','repro_action'),
('DEF-DAT-05','版本发布恢复与孤立文件','DEF-DAT-01','各崩溃点故障矩阵、引用保护、宽限GC、幂等恢复','NOT_RUN'),
('DEF-BT-01','成交事件/数据可用时点分离','DEF-DAT-03','成交后可用的修订不能改变此前成交','repro_fill_revision'),
('DEF-BT-02','总持仓/可卖/冻结及T+1','DEF-BT-01','同一执行日买入后卖出必须拒绝，账本恒等式','repro_t_plus_one'),
('DEF-BT-03','现金费用/公司行动/退市估值','DEF-BT-02;DEF-DAT-04','缺价及退市显式处置，独立人工账本逐笔对账','NOT_RUN'),
('DEF-BT-04','统一指标和筛选信号','DEF-IND-04;DEF-BT-03','锁定指标版本与时点，无未来数据访问','NOT_RUN'),
('DEF-API-01','请求响应Schema及规模上限','无','本轮基础schema边界；业务API待模块实施','backend/tests/test_foundation.py'),
('DEF-JOB-01','重计算独立进程/持久租约fencing','DEF-DAT-05','竞争领取/旧worker提交拒绝/心跳丢失恢复','NOT_RUN'),
('DEF-EXP-01','实验受控发布与恢复','DEF-JOB-01','中断不可见/原子发布/重复提交/孤立清理','NOT_RUN')]
with (R/'DEFECT_REGISTER.csv').open('w') as f:
 w=csv.writer(f,lineterminator='\n');w.writerow(['defect_id','description','dependencies','acceptance_test_plan','test_reference','status','implementation_iteration']);
 for d in defects:w.writerow([*d,'OPEN（未声明修复）','M1.0复现/计划；后续按依赖实施'])
texts={
'MVP_IMPLEMENTATION_SCOPE.md':'''# MVP实施范围评审稿
本阶段用户授权为正式工程初始化，不是业务全量实施授权。保留2642来源、2606规范候选，所有原状态不改。MVP_TRACEABILITY.csv提取19项明确候选作为首批设计锚点，保留原来源/确认状态/归属和原TASK/TC/AC；不是完整MVP冻结清单。历史摘要仍待原文复核，长期多资产、分钟线、知识及个人资产等完整需求继续保留于原库，不因本批未选而取消。
M1.0实际实施仅M1-FOUNDATION：项目结构、基础服务、边界Schema/安全/平台接口、共享Web及Tauri空壳、测试和证据工具、关键PoC缺陷复现。金融数据/指标/回测/任务/认证仅契约、任务与测试计划，正式业务实现未启用。
后续MVP候选闭环：授权A股标的/日线/PIT财务→不可变数据→统一指标→行情/自选→可配日线研究→实验及恢复。M1-DATA-AUTH最高优先，缺授权BLOCKED。后续每模块评审应细化验收条件和依赖后分批实施。
出口：基础测试、Web构建、需求计数/基线hash一致、缺陷真实复现、评审包校验；已知金融缺陷存在时整体门禁不得全PASS。完成初始化后停止扩展。
''',
'ARCHITECTURE_BASELINE.md':'''# 正式工程架构实施基线（未冻结）
Python模块化单体+独立后台；FastAPI REST/WebSocket；React/TS共享前端+Tauri2；SQLite事务目录、不可变Parquet、DuckDB只读分析；Lightweight Charts及TanStack Table/Virtual；统一指标状态机和受控公式；持久任务与有界独立进程。上述为沿用方向，不重新选型或引入微服务。
正式代码不import poc/round2/round3/round4；PoC只作为独立复现对象。生产迁入必须有ADR/版本语义/黄金与安全及迁移验收，不能把历史局部门禁外推。
领域归属：master标的/日历，datasets标准化/PIT/manifest及发布，indicators唯一口径，backtest记账/成交事件，jobs租约与fencing，platform认证/审计/恢复；接口跨域，无跨域直写。独立工作进程只读快照、写staging，主提交协调者权威发布；租约不等于进程已停止。
平台边界backend/src/pfrt/platform.py仅报告未验证能力；macOS/Windows/Linux服务安装、密钥和沙箱适配待实现。0600不隔离同用户。Web/原生认证分别设计，初始化无业务IPC/外部API。完整性缓存需绑定文件身份/尺寸/时间/manifest/验证级别，不能将mtime缓存冒充密码学防篡改；对抗性同用户修改和恢复策略仍候选。
''',
'ADR_INDEX.md':'''# ADR索引
正式记录位于docs/architecture/adr。ADR-001沿用单体/共享前端/独立后台（方向采纳，模块验收未完成）；ADR-002不可变发布与单写归属（候选，待故障矩阵）；ADR-003PoC隔离及生产迁入评审（采纳）；ADR-004增量精度/修订事件与缓存（候选）；ADR-005多时点成交与T+1账本（候选）；ADR-006任务fencing和受控实验发布（候选）。候选细节未冻结。
''',
'PROJECT_STRUCTURE.md':'''# 正式工程结构
apps/web：React/TS共享UI入口与锁文件；apps/desktop：Tauri2空壳/独立target（构建时设置.m1/target）；backend/src/pfrt：正式基础服务、schema与平台边界；backend/tests：正式单元及ASGI集成；packages/contracts：由Schema生成的跨端契约；research_sdk：只读边界预留；fixtures：合成数据政策；docs/{requirements,architecture,quality,management}：治理入口；scripts：统一检查、依赖锁与评审包工具。
根目录保留交付文档入口，避免移动历史库；docs相应目录索引指向根文档并记录原因。历史PoC目录和既有需求原地只读保留。研发环境/target在.m1忽略目录，证据在docs/quality/m10-runs唯一run_id目录；前端node_modules仅本地复用，不入Git。Tauri图标和依赖锁是沿用技术资产，未迁入任何历史业务源码。
''',
'TEST_STRATEGY.md':'''# 分级测试与门禁
L0原型局部验证：历史结果不改；本轮新增隔离PoC缺陷复现，失败真实记FAIL，不用expectedFailure隐藏。
L1正式工程：基础health/禁用业务、Origin/Host、chunked与声明body上限、严格Schema/平台能力、PoC依赖隔离、需求与历史hash一致、Web类型检查/构建。实际退出码生成状态；唯一run记录命令、日志、环境及结果。
L2模块验收：数据需PIT多业务键/授权与公司行动/日历、发布故障与缓存篡改；指标需独立高精度随机窗口和长期增量/自动修订；回测需事件时点和T+1持仓分层/费用行动/退市账本；任务需持久租约、fencing/抢占/恢复；所有细化测试见DEFECT_REGISTER。未实现一律NOT_RUN，不以基础schema通过替代业务模块通过。
L3MVP发布：四平台适用功能矩阵、真实数据许可、认证隔离、数据迁移/备份升级、端到端与独立评审；存在FAIL/BLOCKED/NOT_RUN不可标记整体通过。
兼容与安全：无真实资产/密钥，不可信脚本禁用。M1.0没有生产数据schema迁移，无核心数据写入。缺陷计划按数据发布→修订事件→指标缓存→回测记账→任务/实验依赖实施，不在初始化扩展全部业务。
''',
'SECURITY_BASELINE.md':'''# 安全基线
仅127.0.0.1开发健康服务；校验Host，拒绝浏览器Origin与WebSocket，限制总body 64KiB；不含业务API/生产认证/凭证IPC/文件命令能力，不将本机loopback当认证。
不访问个人金融资产和交易账户；不可信Python、实盘禁用。无SIP/Gatekeeper变更、无sudo或完全磁盘访问。日志仅基础事件、端口，不写请求body/token。真实数据授权BLOCKED，SDK只读边界未启用执行。
普通Web与Tauri认证、OS隔离、密钥安全存储、生产网络/服务权限均待专项验收，未通过不得开放外部监听。ASGI测试与平台能力枚举不是跨平台/OS隔离通过。
''',
'DEVELOPMENT_GUIDE.md':'''# 开发说明
推荐Python3.11/3.12；本机兼容检查可用既有3.9环境，生产解释器版本待平台矩阵确认。Node26已实测；其他平台需CI后确认。
正式安装：python3 -m venv .m1/venv；.m1/venv/bin/python -m pip install -r requirements.lock；.m1/venv/bin/python -m pip install --no-deps -e .（构建隔离会安装pyproject指定setuptools）。Windows用.m1\\venv\\Scripts\\python。锁文件为本次环境解析的精确运行依赖版本，平台包有差异需评审再更新，不声称跨平台锁已验证。
前端：npm ci --prefix apps/web --cache .m1/npm-cache；npm run build --prefix apps/web。开发npm run dev --prefix apps/web。基础服务：PYTHONPATH=backend/src python -m pfrt --port 8785；只开放健康检查，UI本阶段不连接业务服务。
统一检查：PYTHONPATH=backend/src python scripts/m10_check.py；可通过M10_PYTHON指定本地Python测试环境（启动本脚本的解释器即实际测试环境）。输出独立UTC+UUID目录，保留失败。本机可复用round2/.venv/bin/python及既有Node依赖，仅测试环境复用，不import历史业务代码。
桌面：先Web构建，再在apps/desktop执行cargo build --locked --release并设置CARGO_TARGET_DIR=.m1/target绝对路径；使用Tauri CLI构建时--no-bundle，初始化不验证签名分发。Rust/Cargo依赖版本以Cargo.lock为准，macOS/Windows/Linux工具链准备分别待验证。桌面构建未执行则门禁NOT_RUN。
打包：python scripts/m10_review.py <run目录>，按同一文件列表生成manifest与轻量包并重新开包校验。初始化不运行业务数据迁移；后续金融模块按M1_BACKLOG和DEFECT_REGISTER实施。
'''
}
for p,s in texts.items():put(p,s)
for folder,target in [('requirements','MVP_IMPLEMENTATION_SCOPE.md'),('architecture','ARCHITECTURE_BASELINE.md'),('quality','TEST_STRATEGY.md'),('management','M1_BACKLOG.csv')]:put('docs/'+folder+'/README.md',f'# 文档入口\n\n见仓库根目录[{target}](../../{target})；根目录交付入口保留以避免移动历史需求。\n')
for i,title,status in [(1,'架构方向沿用','方向采纳；模块未验收'),(2,'单写和不可变发布','候选'),(3,'PoC隔离与迁入评审','采纳'),(4,'精度修订与完整性缓存','候选'),(5,'成交时点和T+1账本','候选'),(6,'任务fencing和实验提交','候选')]:put(f'docs/architecture/adr/ADR-{i:03}.md',f'# ADR-{i:03} {title}\n\n状态：{status}。\n理由及边界见ARCHITECTURE_BASELINE与DEFECT_REGISTER。采纳技术方向不代表冻结实现；候选必须通过相应故障、黄金、安全及迁移测试后评审。\n')
# Protected file snapshot, excluding generated formal assets.
protected=subprocess.check_output(['git','ls-files'],cwd=R,text=True).splitlines()
manifest={p:hashlib.sha256((R/p).read_bytes()).hexdigest() for p in protected if p!='.gitignore'}
put('docs/management/M04_END_SNAPSHOT.json',json.dumps(dict(commit='96a03b04797eae499c53cece62abed95e8394357',tag='m0.4-end-20261128',files=manifest,source_count=2642,requirement_count=2606),indent=2))
