# coding: utf-8
"""Generate a review draft from actual immutable run reports; cannot grant acceptance."""
from pathlib import Path
import json,hashlib,statistics,datetime,csv,shutil,tarfile,subprocess,sys,os
R=Path(__file__).resolve().parents[2];sys.path.insert(0,str(R/'scripts'));from m12_fingerprint import digest,fingerprint
rel=lambda p:str(p.relative_to(R));load=lambda p:json.loads(p.read_text())
def latest(pattern):
 rows=list((R/'docs/quality/m12-runs').glob(pattern));return max(rows,key=lambda p:p.stat().st_mtime_ns)
cp=latest('M12-CHECK-*/result.json');check=load(cp);tests=load(cp.parent/'tests.json');bp=latest('M12-*/browser-*/browser.json');browser=load(bp);np=latest('M12-*/native-*/native.json');native=load(np);buildp=latest('M12-*/build-*/build.json');build=load(buildp);dp=latest('M12-*/data-bench-*/benchmark.json');data=load(dp);center=load(R/'M11_GATE.json');formal=load(R/center['report_path']).get('formal_sha256');center_tests=load((R/center['report_path']).parent/'formal.json')['tests']
assert len(center_tests)==39 and len(tests['tests'])==15
tracep=latest('M12-TRACE-*/result.json');trace=load(tracep)
assert trace.get('status')=='PASS'
assert all(digest(R/name)==value for name,value in trace['sha256'].items()),'trace input changed'
actual=dict(trace_governance=rel(tracep),current_source=fingerprint(),local_check=rel(cp),browser=rel(bp),native=rel(np),build=rel(buildp),data_benchmark=rel(dp),data_regression=center['report_path'])
# Evidence must match current source. No expected status may override executed results.
source_valid=all(x.get('source_fingerprint')==fingerprint() and x.get('source_unchanged',True) for x in [check,browser,native,build]);binary_valid=native.get('binary_sha256')==build.get('binary_sha256')
def perf(values):
 v=sorted(values);return dict(n=len(v),p50_ms=statistics.median(v),p95_ms=v[max(0,__import__('math').ceil(.95*len(v))-1)],max_ms=max(v)) if v else {'n':0}
obs=native.get('observation') or {};samples=native.get('samples',[])
bench=dict(scope='synthetic persisted history; no real market or all-market ingestion claim',data=data,browser={k:perf(v) for k,v in browser.get('samples',{}).items()},native={k:perf(v) for k,v in obs.get('samples',{}).items()},native_resources=dict(samples=len(samples),peak_observed_rss_bytes=max((s['rss_kib']*1024 for s in samples),default=0),peak_reported_cpu_percent=max((s['cpu_percent'] for s in samples),default=0),attribution=native['resource_attribution'],status='PARTIAL_PASS'),evidence=actual)
(R/'M12_BENCHMARK_RESULTS.json').write_text(json.dumps(bench,indent=2)+'\n')
gates={'m12_trace_governance':trace['status'],'formal_new_15':tests['status'],'decimal_display_order':next(x['status'] for x in check['checks'] if x['id']=='decimal-display-order'),'original_39':center['regression_status'],'governance':next(x['status'] for x in check['checks'] if x['id']=='governance'),'history_protection':next(x['status'] for x in check['checks'] if x['id']=='history-protection'),'locked_builds':build['status'],'browser_built_artifact':browser['status'],'native_webview_dom_interactions':obs.get('status','NOT_RUN'),'evidence_source_binding':'PASS' if source_valid and binary_valid else 'FAIL','native_hardware_pointer_acceptance':'NOT_RUN','native_exhaustive_process_attribution':'PARTIAL_PASS','synthetic_terminal_independent_acceptance':'BLOCKED' if center['regression_status']!='PASS' else 'NOT_RUN','real_financial_quotes':'BLOCKED','full_financial_correctness':'NOT_RUN','product_release':'NOT_RUN'}
status='FAIL' if 'FAIL' in gates.values() else 'PARTIAL_PASS';report=dict(stage='M1.2',status=status,exit_code=1 if status=='FAIL' else 4,scope='development review draft; no module or product acceptance granted',gates=gates,evidence=actual,original_39_counts={s:sum(t['status']==s for t in center_tests) for s in set(t['status'] for t in center_tests)},new_tests=len(tests['tests']),known_blocker='Original M1.1 delisting fixture retains a factor on/after delisting; strict new rule rejects it. Original test unchanged; independent review required.',effective_data_acceptance=center['effective_acceptance'],history_base='870acfb0d81541de19924ade75c9e1eaa2fb481e',branch=subprocess.check_output(['git','branch','--show-current'],cwd=R,text=True).strip());(R/'M12_GATE.json').write_text(json.dumps(report,indent=2)+'\n')
lines=['# M1.2测试报告（独立评审稿）','',f'阶段状态：{status}。没有授予新的正式模块验收。', '',f'正式新回归：{len(tests["tests"])}项，状态{tests["status"]}；原39项：{report["original_39_counts"]}。原退市夹具与新增因子期间契约冲突，原测试及断言绑定未改。当前有效数据验收已失效，旧验收事件和CENTER-20261128T043102Z-739be36f证据继续保留。','','|检查|实际状态|','|---|---|']+[f'|{k}|{v}|' for k,v in gates.items()]
lines+=['','新测试绑定M12_REQUIRED_TESTS.json中的ID、AST定义哈希及执行断言数。源码指纹与当前树一致：'+str(source_valid)+'；原生二进制与构建证据一致：'+str(binary_valid)+'。','', '浏览器完整交互断言：']+['- '+s for s in browser.get('checks',[])]+['','原生WebView断言（受控DOM事件，不等同硬件指针验收）：']+['- '+s for s in obs.get('checks',[])]+['',f'原生采样{len(samples)}次；环境{native["environment"]}，{native["machine"]}，CPU逻辑数{native["cpu_count"]}。新出现的非子进程WebKit为时间关联，不能证明独占、穷尽归属，性能验收保持PARTIAL_PASS。','','持久化规模：10000标的/49994日线/49994因子，2只各10000日线，其余9998只各3条。不是万只各万根或真实全市场数据。合成weekday日历不是真实历史交易所日历。',f'批量发布{data["publication_seconds"]:.3f}秒；单条修订全快照重建{data["one_bar_full_snapshot_append_seconds"]:.3f}秒。独立数据查询每类15次；P95用nearest rank。无吞吐SLO或全市场性能通过宣称。','','证据：']+[f'- {k}: {v}' for k,v in actual.items()]+['','原生图像：'+rel(np.parent/'native.png'),'','质量限制及迁移：新发布会拒绝原先允许的退市后因子；旧不可变版本仍可读取，未静默删除或改写历史数据。个人配置新建独立SQLite，不迁移至金融快照。Web后端重启需重新配对，原生凭证仅用于受控运行生命周期。','', '保留16项历史缺陷，不实现M1.3指标、估值或M1.5回测。真实供应商无授权BLOCKED；跨平台、签名安装、正式远程认证和产品发布未验收。全部失败与NOT_RUN保留；详见M12_QUALITY_FINDINGS.md。']
(R/'M12_TEST_REPORT.md').write_text('\n'.join(lines)+'\n')
# Hash actual submitted/audited scripts (not ephemeral values).
script_files=list((R/'scripts').glob('m12_*'))+list((R/'docs/quality/m12-audit').glob('*.py'))+list((R/'docs/management').glob('m12_*.py'));(R/'M12_SCRIPT_HASHES.json').write_text(json.dumps({rel(p):digest(p) for p in sorted(script_files) if p.is_file()},indent=2)+'\n')
# Add a lightweight archive with every included source listed and hashed, retaining run failures.
folder=R/'review_exports'/('M12_REVIEW-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ'));folder.mkdir(parents=True);included=set()
for pat in ['M12*.*','MARKET_*.md','WATCHLIST_MODEL.md','WORKSPACE_MODEL.md','requirements*.lock','pyproject.toml','AGENTS.md','ARCHITECTURE_BASELINE.md','MVP_IMPLEMENTATION_SCOPE.md','MVP_TRACEABILITY.csv','M1_BACKLOG.csv','REQUIREMENTS.csv','SOURCE_REQUIREMENTS.csv','TASK_BACKLOG.csv','TEST_ACCEPTANCE.csv','DEFECT_REGISTER.csv','TEST_STRATEGY.md','SECURITY_BASELINE.md','FINANCIAL_*.json','FINANCIAL_*.yaml','FINANCIAL_*.csv','M11_GATE.json']:
 included.update(p for p in R.glob(pat) if p.is_file())
for base_name in ['backend/src','backend/tests','apps/web/src','apps/desktop/src','packages/contracts','fixtures/financial_golden','scripts','docs/quality/m12-runs','docs/quality/m12-audit','docs/quality/m11-acceptance']:
 for p in (R/base_name).rglob('*'):
  if p.is_file() and '__pycache__' not in p.parts and p.suffix not in ['.pyc','.tiff']:included.add(p)
for name in ['apps/web/package.json','apps/web/package-lock.json','apps/web/tsconfig.json','apps/web/index.html','apps/desktop/Cargo.toml','apps/desktop/Cargo.lock','apps/desktop/build.rs','apps/desktop/tauri.conf.json','docs/management/m12_review_pack.py','docs/management/m12_trace_check.py']:included.add(R/name)
for p in (R/'docs/quality/m11-center-runs').rglob('*'):
 if p.is_file() and p.parent.name>='CENTER-20261128T050000Z':included.add(p)
# Accepted original evidence is explicitly carried, without changing it.
included.update(p for p in (R/'docs/quality/m11-center-runs/CENTER-20261128T043102Z-739be36f').glob('*') if p.is_file())
included={p for p in included if p.name not in ['M12_REVIEW_MANIFEST.sha256','M12_REVIEW_PACKAGE.json']}
manifest=[]
for p in sorted(included):
 target=folder/p.relative_to(R);target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,target);manifest.append(digest(target)+'  '+rel(p)+'\n')
(folder/'MANIFEST.sha256').write_text(''.join(manifest));(R/'M12_REVIEW_MANIFEST.sha256').write_text(''.join(manifest));archive=folder.with_suffix('.tar.gz')
with tarfile.open(archive,'w:gz') as tar:tar.add(folder,arcname='M12_REVIEW')
for line in manifest:
 h,name=line.rstrip('\n').split('  ',1);assert digest(folder/name)==h
(R/'M12_REVIEW_PACKAGE.json').write_text(json.dumps(dict(path=rel(archive),sha256=digest(archive),bytes=archive.stat().st_size,members=len(manifest),manifest=rel(R/'M12_REVIEW_MANIFEST.sha256'),status='REVIEW_DRAFT_NOT_ACCEPTED'),indent=2)+'\n')
print(json.dumps(dict(status=status,archive=str(archive),bytes=archive.stat().st_size,members=len(manifest),source_valid=source_valid,binary_valid=binary_valid)))
