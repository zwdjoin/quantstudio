from pathlib import Path
import json,csv,hashlib,tarfile,subprocess,sys
from quality.acceptance import effective,latest,fingerprint
from quality.core import aggregate,CODES,sha
R=Path(__file__).resolve().parents[1];accepted=effective();reg=latest();assert accepted['status']=='PASS' and reg['status']=='PASS' and reg['fingerprint']==fingerprint()
report=json.loads((R/reg['report_path']).read_text());formal=json.loads((R/reg['report_path']).parent.joinpath('formal.json').read_text());assert all(t['status']=='PASS' for t in formal['tests'])
# Verify protected historical records from the stage snapshot, including the explicitly named FIN evidence.
protected=subprocess.check_output(['git','ls-tree','-r','--name-only','76c5e4e','poc','round2','round3','round4','docs/quality/m10-runs','docs/quality/m101-runs','docs/quality/m11-runs','SOURCE_REQUIREMENTS.csv','REQUIREMENTS.csv','TASK_BACKLOG.csv','TEST_ACCEPTANCE.csv','TRACEABILITY.csv','M11_REVIEW.tar.gz','M11_MANIFEST.sha256'],cwd=R,text=True).splitlines()
for name in protected:assert sha(R/name)==hashlib.sha256(subprocess.check_output(['git','show','76c5e4e:'+name],cwd=R)).hexdigest(),name
benchmarks=[]
for p in (R/'docs/quality/m11-center-benchmarks').glob('*/benchmark.json'):
 b=json.loads(p.read_text())
 if b.get('status')=='PASS' and b.get('code_hashes') and all(sha(R/name)==h for name,h in b['code_hashes'].items()):benchmarks.append(p)
benchmarks.sort(key=lambda p:p.stat().st_mtime_ns);assert benchmarks,'no benchmark for current implementation';benchmark=json.loads(benchmarks[-1].read_text())
for name,value in benchmark['code_hashes'].items():assert sha(R/name)==value,('stale benchmark source',name)
(R/'M11_BENCHMARK_RESULTS.json').write_text(json.dumps(benchmark,indent=2))
# Immutable acceptance history is separate from the current effective view.
old=list(csv.DictReader((R/'FINANCIAL_DEFECT_REGISTER.csv').open()));base_defects={x['defect_id']:x for x in csv.DictReader((R/'DEFECT_REGISTER.csv').open())};assert len(old)==16
with (R/'M11_DEFECT_STATUS.csv').open('w') as f:
 fields=['defect_id','description','historical_reproduction_status','historical_evidence_id','recorded_previous_version','current_version','formal_regression_status','current_effective_acceptance','priority','blocking_gate','formal_evidence_id','historical_test_plan','historical_test_reference','required_current_tests'];w=csv.DictWriter(f,fieldnames=fields,lineterminator='\n');w.writeheader()
 for row in old:
  data=row['affected_module']=='DATA';w.writerow(dict(defect_id=row['defect_id'],description=row['description'],historical_reproduction_status=row['historical_reproduction_status'],historical_evidence_id=row['historical_evidence_id'],recorded_previous_version=row['implementation_version'],current_version='datasets-m11.2' if data else 'NOT_IMPLEMENTED',formal_regression_status='PASS' if data else row['formal_regression_status'],current_effective_acceptance=accepted['status'] if data else 'NOT_RUN',priority='P0' if data else 'future-stage; original priority retained',blocking_gate='FIN-DATA/FIN-PIT/FIN-CALENDAR/FIN-ACTION/FIN-DATA-CROSS' if data else row['affected_module'],formal_evidence_id=reg['run_id'] if data else row['formal_evidence_id'],historical_test_plan=base_defects[row['defect_id']]['acceptance_test_plan'],historical_test_reference=base_defects[row['defect_id']]['test_reference'],required_current_tests='FINANCIAL_REQUIRED_TESTS.json:FIN-DATA' if data else 'DEFECT_REGISTER.csv:'+row['defect_id']))
# Locate the last full L1 execution rather than self-test fixtures.
foundation=[]
for p in (R/'docs/quality/m101-runs').glob('*/result.json'):
 d=json.loads(p.read_text())
 if d.get('gate')=='L1' and any(c['id']=='history' for c in d.get('checks',[])):foundation.append((p,d))
fp,fd=sorted(foundation,key=lambda pair:pair[1]['run_id'])[-1];assert fd['status']=='PASS'
levels={'specialist_data_regression':'PASS','synthetic_data_center_acceptance':accepted['status'],'real_supplier_acceptance':'BLOCKED','full_cross_module_financial':'NOT_RUN','product_release_acceptance':'NOT_RUN'}
status=aggregate(list(levels.values()));gate=dict(stage='M1.1 remaining data center',status=status,exit_code=CODES[status],levels=levels,product_release=False,regression=report,acceptance=accepted,foundation={'run_id':fd['run_id'],'status':fd['status']},benchmark={'path':str(benchmarks[-1].relative_to(R)),'status':benchmark['status']},historical_assets={'checked_files':len(protected),'status':'PASS'})
(R/'M11_GATE.json').write_text(json.dumps(gate,indent=2))
single=benchmark['single'];multi=benchmark['multi_10_instruments'];fin=benchmark['financial_pit']
(R/'M11_TEST_REPORT.md').write_text(f'''# M1.1剩余数据中心建设评审

当前范围：正式master、market_bar、独立因子、财务维度、PIT时钟、单写发布/备份恢复、统一本地Python查询、供应商授权协议、回归与验收分离。无新增外部金融API、无完整终端、指标或回测业务；真实供应商仍BLOCKED。

实际回归{reg['run_id']}，{len(formal['tests'])}项正式金融测试通过，必需编号与断言清单FINANCIAL_REQUIRED_TESTS.json；同run的governance/history检查通过。L1实际执行{fd['run_id']}：PASS。源码/测试/黄金/policy指纹{report['fingerprint']}，明确验收记录{accepted['run_id']}；不是回归自动覆盖验收。最新失败/源码变化使当前有效状态失效，事件历史保留。原M0.1至M1.1的{len(protected)}个受保护文件hash一致，包括FIN-20261128T034841Z-52f191c9；原始2642来源/2606候选及原TC/AC状态未改。

新增测试覆盖：稳定标的及发行人/历史别名/退市/市场日历session；非法OHLC、重复键、无效标的/期间/非交易日、停牌与缺失；多标的/范围查询和资源限制；原始价/独立因子调整视图；跨日时区、修订和未知available_at；母公司/合并、CAS、单位及null；复杂公司行动拒绝；幂等发布、提交后响应丢失确认、在线备份期间新发布、旧备份恢复保护新增资产、恢复中断重试、staging宽限；未经授权供应商无网络调用。旧15项专项测试完整保留。

性能：100标的×1000合成weekday session，10万bar+10万factor+200财务行；不是实际交易所假期或全市场数据。发布{benchmark['publish_seconds']:.3f}s；单标的1000行P50/P95={single['p50_ms']:.3f}/{single['p95_ms']:.3f}ms，多标的10×1000行={multi['p50_ms']:.3f}/{multi['p95_ms']:.3f}ms，财务PIT={fin['p50_ms']:.3f}/{fin['p95_ms']:.3f}ms，各20次。进程峰值RSS {benchmark['peak_process_rss_bytes']}bytes，含Python夹具/深拷贝/发布；两版本磁盘{benchmark['disk_bytes_two_versions']}bytes（高度可压缩合成数据）。首次hash4次，60次warm查询后仍4次；一条修订采用完整不可变快照重建{benchmark['increment_one_revision_seconds']:.3f}s，不宣称分区增量优化。
首轮128MB发布预算OOM原始日志已保留；该探索失败未在异常前捕获完整逐文件源码hash，后续成功性能样本均与当前实现hash核对。512MB有界预算同规模复测通过；查询256MB，原schema1仍128MB。性能没有清空OS页缓存且非独占性能实验，可能与工程检查短暂重叠；不能从此推出真实供应商数据/完整金融终端SLA。

修改：backend/src/pfrt/master及datasets正式模块；schema1发布owner以hook复用（不复制历史PoC），本地时间校验修复；Query契约产物；显式acceptance ledger、门禁/断言测试、黄金fixture与文档。schema2为新不可变版本，无自动覆盖schema1/旧研究记录；恢复仅补缺、不回滚新增资产。单写可信目录、文件stat缓存和备份范围详见DATA_PUBLICATION_PROTOCOL，不声称恶意同用户隔离或多写者安全。
16项历史缺陷/计划保留，DATA当前P0强制门禁；DEF-BT-01继续为成交时点、DEF-BT-02继续为T+1。FIN-DATA-CROSS仅数据局部，完整FIN-CROSS保持NOT_RUN。源供应商授权、真实市场日历及披露历史、复杂行动、其他资产、Windows/Linux持久化与跨模块验收仍未完成。

复现：PYTHONPATH=backend/src .m101/venv/bin/python scripts/financial_gate.py --module DATA --regression-only；显式验收--accept <当前run_id>；L1入口scripts/quality_gate.py --gate L1；性能脚本scripts/m11_center_benchmark.py <全新结果目录>。默认模块检查不自动验收。所有新日志和失败保留，M11_GATE区分专项/合成模块/供应商/产品；总体{status}，不是完整产品发布。
''')
files=[]
for folder in ['backend','packages/contracts','FINANCIAL_GOLDEN_TESTS','fixtures/financial_golden','docs/quality/m11-center-runs','docs/quality/m11-center-benchmarks','docs/quality/m11-acceptance']:
 for p in (R/folder).rglob('*'):
  if p.is_file() and '__pycache__' not in p.parts:files.append(p)
# Keep only this phase's engineering logs, with stable membership after Git commit.
prior=set(subprocess.check_output(['git','ls-tree','-r','--name-only','76c5e4e','docs/quality/m101-runs'],cwd=R,text=True).splitlines())
files += [p for p in (R/'docs/quality/m101-runs').rglob('*') if p.is_file() and str(p.relative_to(R)) not in prior]
files+=list((R/'scripts').glob('*.py'))+list((R/'scripts/quality').glob('*.py'))
files += [R/n for n in ['INSTRUMENT_MODEL.md','DATA_DICTIONARY.md','DATA_SCHEMA.md','PIT_DATA_CONTRACT.md','DATA_SOURCE_MATRIX.csv','DATA_PUBLICATION_PROTOCOL.md','M11_TEST_REPORT.md','M11_BENCHMARK_RESULTS.json','M11_TRACEABILITY.csv','M11_DEFECT_STATUS.csv','M11_PERMISSION_REGISTER.md','M11_GATE.json','SOURCE_REQUIREMENTS.csv','REQUIREMENTS.csv','TASK_BACKLOG.csv','TEST_ACCEPTANCE.csv','TRACEABILITY.csv','DEFECT_REGISTER.csv','FINANCIAL_DEFECT_REGISTER.csv','REGRESSION_MATRIX.csv','FINANCIAL_REGRESSION_MATRIX.csv','FINANCIAL_ASSERTION_CONTRACTS.json','FINANCIAL_REQUIRED_TESTS.json','FINANCIAL_GATE_POLICY.yaml','M1_BACKLOG.csv']]
files=sorted(set(files));manifest=R/'M11_CENTER_MANIFEST.sha256';manifest.write_text(''.join(sha(p)+'  '+str(p.relative_to(R))+'\n' for p in files))
with tarfile.open(R/'M11_CENTER_REVIEW.tar.gz','w:gz') as t:
 for p in files+[manifest]:t.add(p,arcname=str(p.relative_to(R)),recursive=False)
with tarfile.open(R/'M11_CENTER_REVIEW.tar.gz') as t:
 assert set(t.getnames())=={str(p.relative_to(R)) for p in files+[manifest]}
 for p in files:assert hashlib.sha256(t.extractfile(str(p.relative_to(R))).read()).hexdigest()==sha(p)
print(json.dumps({'status':status,'module':accepted['status'],'tests':len(formal['tests']),'hashed_files':len(files)}))
