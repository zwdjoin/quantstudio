from pathlib import Path
import csv,json,hashlib,tarfile,io,sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT));from round4.core.gate import aggregate
run=Path(sys.argv[1]).resolve();result=json.loads((run/'result.json').read_text());states={c['id']:c['status'] for c in result['cases']}
a_runs=sorted((ROOT/'round4/runs').glob('A-*/result.json'));a=json.loads(a_runs[-1].read_text())
def status(*names):return aggregate([states.get(x,'NOT_RUN') for x in names])
def read(p):return json.loads((run/p).read_text()) if (run/p).exists() else {}
stages={'A':aggregate([a['status'],states.get('m03_regression','NOT_RUN')]),'B_synthetic':status('core','api_contract'),'C':status('core','indicator_benchmark'),'D_browser':status('ui_build','browser'),'D_native_observation':status('native_build','native_run'),'E_synthetic':status('core','api_contract','browser'),'real_provider':'BLOCKED','native_full_interactions':'NOT_RUN','cross_platform':'NOT_RUN','OS_isolation':'NOT_RUN'}
gate=dict(run_id=result['run_id'],stages=stages,local_executable_gate=aggregate([states.get(k,'NOT_RUN') for k in ['core','m03_regression','indicator_benchmark','ui_build','api_contract','browser','native_build','native_run']]),overall=aggregate(list(stages.values())),product_release=False,architecture_frozen=False,untrusted_scripts_enabled=False,real_trading_enabled=False)
(ROOT/'M04_GATE.json').write_text(json.dumps(gate,indent=2))
benchmark=dict(run_id=result['run_id'],indicator=read('indicator_benchmark.json'),browser=read('browser.json'),native=read('native_metrics.json'),resources=read('native_resources.json'));(ROOT/'M04_BENCHMARK_RESULTS.json').write_text(json.dumps(benchmark,indent=2))
rows=list(csv.DictReader((ROOT/'REQUIREMENTS.csv').open(encoding='utf-8-sig')));sources=list(csv.DictReader((ROOT/'SOURCE_REQUIREMENTS.csv').open(encoding='utf-8-sig')))
assert len(rows)==2606 and len(sources)==2642
out=io.StringIO();cols=['m04_task','requirement_id','task_id','test_id','acceptance_id','source_ids','confirmation_status','title','evidence','scope'];w=csv.DictWriter(out,fieldnames=cols,lineterminator='\n');w.writeheader()
links={'REQ-MASTER-0001':('M04-B','round4/tests/test_pipeline.py'),'REQ-DATA-0068':('M04-B','round4/core/data.py'),'REQ-PRODUCT-0004':('M04-D','round4/ui/test.mjs'),'REQ-PRODUCT-0009':('M04-E','round4/tests/test_pipeline.py'),'REQ-PRODUCT-0017':('M04-A/C','round4/tests/test_indicators.py'),'REQ-OPS-0095':('M04-A/B','round4/audit/run_a.py'),'REQ-BACKUP-0015':('M04-A','round4/audit/run_a.py')}
for row in rows:
 if row['requirement_id'] in links:
  task,ev=links[row['requirement_id']];w.writerow(dict(m04_task=task,**{k:row[k] for k in cols[1:8]},evidence=ev,scope='局部合成验证，不更改原始需求/测试/验收状态'))
(ROOT/'M04_TRACEABILITY.csv').write_text(out.getvalue())
(ROOT/'M04_REQUIREMENT_AUDIT_DELTA.md').write_text(f'''# M0.4 需求审计增量
来源记录{len(sources)}条、规范候选{len(rows)}条，与基线一致。本轮未修改SOURCE_REQUIREMENTS/REQUIREMENTS/TASK_BACKLOG/TEST_ACCEPTANCE/TRACEABILITY，V0.10未写入。历史摘要及转录待复核状态保持，不冒充完整原始需求。
新增仅M04覆盖层，将本轮任务关联现有REQ/TASK/TC/AC及来源状态；关联不代表完整验收，也不将助手建议转为用户确认。细化计算/数据/API/记账与验收见round4/DESIGN_CONTRACTS.md、M04_PLAN.md及实际测试脚本。仍需原文补齐、语义复核与完整跨平台/许可验收。\n''')
b=benchmark['browser'];n=benchmark['native'];resources=benchmark['resources'];api=read('api_assertions.json')
(ROOT/'M04_TECHNICAL_REVIEW.md').write_text(f'''# M0.4 技术评审

继续v0.30/M0.3，未创建无关项目。独立运行{result['run_id']}；局部执行门禁{gate['local_executable_gate']}，总体{gate['overall']}，不作为产品验收或架构冻结。

本轮任务与原始REQ/TASK/TC/AC关联见M04_TRACEABILITY.csv；范围/依赖/验收见M04_PLAN.md。新增round4的统一指标状态机、数据发布、API、可配置回测、共享UI、独立Tauri构建/测试及唯一runs证据；round3指标入口转为兼容导入，历史实现及全部日志仍在Git/原目录。未改原始需求库和V0.10。

A实际运行{a['run_id']}：{a['status']}，包含数值边界、M0.3黄金、M0.2门禁和流式hash相关存储/备份/恢复/损坏拒绝/新增版本保护。首次测试加载失败记录保留。完整DMG安装及千万行性能本轮NOT_RUN。

数据闭环为合成fixture→JSON标准化及质量校验→不可变Parquet→SQLite目录→DuckDB多业务键PIT→FastAPI→专业UI。合成标的包含报告期/修订/退市/停牌/缺价/复权与公司行动。真实数据供应商无授权BLOCKED。API独立断言：{api}。

逐项实际执行：{json.dumps(states,ensure_ascii=False)}。测试日志均在round4/runs/{result['run_id']}。指标性能、浏览器/原生原始采样与环境见M04_BENCHMARK_RESULTS.json，状态不是手填PASS。

浏览器：{b.get('status','NOT_RUN')}；万行31字段、每秒后台1000行更新；全量排序、精确筛选、标的K线联动、后台MA、自选恢复、缩放逻辑区间、十字光标事件、断线重连和界面发起实验均由断言记录；排序10样本P95 {b.get('sort_p95_ms')}ms。RAF时延只代表调度观测，不是物理绘制。原生采样{len(n.get('samples',[]))}，资源样本{len(resources.get('samples',[]))}，峰值宿主RSS {resources.get('peak_rss')}字节；CPU/RSS环境/原始序列在结果中。原生完整鼠标/排序/筛选断言NOT_RUN，不能从Chrome外推。

最小回测接受配置与显式信号，无内置策略；下一交易日原始开盘成交，分离信号/成交时间，Decimal资金费用与持仓、停牌/上市/现金/整手/PIT/公司行动检查。独立人工参考：1000初始，Jan3买10@11费用1.10现金888.90；Jan8拆股成20股；Jan9卖20@15费用3，末值1185.90、收益18.59%、最大回撤0.11%。完整账本和锁定manifest/数据hash、指标/代码/规则版本保存在本次实验JSON，重复运行结果一致。实际市场涨跌停/复杂公司行动/完整PIT策略SDK不在已验收范围，未知规则拒绝。

缺陷和限制详见M04_QUALITY_FINDINGS.md；数据/API/指标/回测契约见round4/DESIGN_CONTRACTS.md；架构变更建议M04_ADR_PROPOSALS.md；权限见M04_PERMISSION_REGISTER.md。Chrome默认禁沙箱仅本地合成临时profile，不声明OS隔离通过。无真实账户、无不可信脚本、无实盘。

迁移影响：新增独立PoC数据目录，无生产schema迁移；旧calc/evaluate调用转统一m04.1语义，浮点路径变更需按版本重算，不能沿用旧指标缓存。历史研究依然锁定旧语义版本，未批量重写旧实验。所有已有失败/阻塞证据保留。当前闭环达到局部可评审后停止扩展，剩余项作为独立评审输入，不冻结架构。
''')
# One complete list drives both SHA-256 manifest and archive membership.
files=[]
for p in (ROOT/'round4').rglob('*'):
 if p.is_file() and not p.is_symlink() and not any(x in p.relative_to(ROOT/'round4').parts for x in ['node_modules','native-target','dist','pycache','__pycache__']) and p.suffix not in ['.parquet','.staging','.sqlite','.sqlite-wal','.sqlite-shm']:files.append(p)
files += list(ROOT.glob('M04_*.md'))+list(ROOT.glob('M04_*.json'))+[ROOT/'M04_TRACEABILITY.csv',ROOT/'.gitignore']
files += list((ROOT/'round2/m02c').glob('*.py'))+[ROOT/'round3/core'/p for p in ['hashing.py','providers.py','test_core.py','indicators.py']]
files += [ROOT/p for p in ['PRD.md','COVERAGE_AUDIT.md','MVP_SCOPE.md','OPEN_QUESTIONS.md','SYSTEM_ARCHITECTURE.md','SOURCE_REQUIREMENTS.csv','REQUIREMENTS.csv','TRACEABILITY.csv']]
files=sorted(set(files));manifest=ROOT/'round4/MANIFEST.sha256'
files=[p for p in files if p!=manifest]
def digest(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
manifest.write_text(''.join(digest(p)+'  '+str(p.relative_to(ROOT))+'\n' for p in files))
archive=ROOT/'M04_REVIEW.tar.gz'
with tarfile.open(archive,'w:gz') as t:
 for p in files+[manifest]:t.add(p,arcname=str(p.relative_to(ROOT)),recursive=False)
with tarfile.open(archive) as t:
 expected={str(p.relative_to(ROOT)):digest(p) for p in files}
 assert set(t.getnames())==set(expected)|{'round4/MANIFEST.sha256'}
 for name,h in expected.items():assert hashlib.sha256(t.extractfile(name).read()).hexdigest()==h,name
print(json.dumps(gate,indent=2));print('archive verified',len(files),'hashed members')
