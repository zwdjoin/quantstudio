# coding: utf-8
"""Closeout gate and review package from current executed evidence; manual acceptance cannot be fabricated."""
from pathlib import Path
import json,sys,csv,datetime,uuid,hashlib,tarfile,shutil,statistics,os,subprocess
R=Path(__file__).resolve().parents[2];sys.path[:0]=[str(R/'scripts'),str(R/'scripts/quality')]
from m12_fingerprint import fingerprint,digest
from acceptance import effective
run=Path(os.environ.get('PFRT_M12_RUN',(R/'.m12/closeout-run.txt').read_text()));fp=fingerprint();rel=lambda p:str(p.relative_to(R));load=lambda p:json.loads(p.read_text())
def newest(pattern,base=run):
 paths=list(base.glob(pattern));assert paths,pattern;return max(paths,key=lambda p:p.stat().st_mtime_ns)
def bound(path):
 v=load(path);assert v.get('source_fingerprint')==fp,('SOURCE_MISMATCH',str(path));assert v.get('source_unchanged',True),str(path);return v
checkp=newest('M12-CHECK-*/result.json',R/'docs/quality/m12-runs');check=bound(checkp);assert check['status']=='PASS'
market=load(checkp.parent/'tests.json');required_v1=load(R/'docs/quality/contracts/m12-v1/M12_REQUIRED_TESTS.json');assert len(market['tests'])==20
old15=[t for t in market['tests'] if t['test_id'] in required_v1];assert len(old15)==15 and all(t['status']=='PASS' for t in old15)
prodpath=newest('production-*/production.json');production=bound(prodpath);browserpath=newest('browser-*/browser.json');browser=bound(browserpath);nativepath=newest('native-*/native.json');native=bound(nativepath);buildpath=newest('build-*/build.json');build=bound(buildpath)
for v in [production,browser,native,build]:assert v['status']=='PASS'
assert native['binary_sha256']==build['binary_sha256']
benchpath=newest('bench-final-*/aggregation-benchmark.json');bench=bound(benchpath);sortpath=benchpath.parent/'sort-benchmark.json';sort=load(sortpath);assert bench['status']==sort['status']=='PASS';assert bench['aggregation']['baseline']['answer_sha256']==bench['aggregation']['optimized']['answer_sha256']
data=effective();assert data['status']=='PASS';regpath=R/data['evidence'];reg=load(regpath);formal=load(regpath.parent/'formal.json');assert len(formal['tests'])==51 and all(t['status']=='PASS' for t in formal['tests']);original_ids=load(R/'docs/quality/contracts/m12-v1/FINANCIAL_REQUIRED_TESTS.json')['FIN-DATA'];assert len(original_ids)==39 and all(any(t['test_id']==key and t['status']=='PASS' for t in formal['tests']) for key in original_ids)
assert all(reg['gates'][key]=='PASS' for key in ['FIN-DATA','FIN-PIT','FIN-CALENDAR','FIN-ACTION','FIN-DATA-CROSS'])
for old_name in ['FINANCIAL_REQUIRED_TESTS.json','FINANCIAL_ASSERTION_CONTRACTS.json','backend/tests/center/test_center.py']:
 assert (R/'docs/quality/contracts/m12-v1'/old_name).read_bytes()==subprocess.check_output(['git','show','865408a:'+old_name],cwd=R)
old=load(R/'docs/quality/m11-center-runs/CENTER-20261128T055030Z-eb7a9c4f/formal.json');assert sum(t['status']=='PASS' for t in old['tests'])==38 and sum(t['status']=='ERROR' for t in old['tests'])==1
policylog=(run/'acceptance-selftests.log').read_text();assert 'Ran 2 tests' in policylog and policylog.strip().endswith('OK')
prepared=load(R/'.m12/prepared.json')
for path,h in prepared['old_files_sha256'].items():assert digest(R/'.m12/market/data'/path)==h and digest(Path(prepared['root'])/'data'/path)==h
# Refresh only the mutable current view; accepted immutable result.json is not touched.
view=load(R/'M11_GATE.json');view['effective_acceptance']=data;view['acceptance_view_note']='refreshed from explicit ledger; regression evidence remains immutable';(R/'M11_GATE.json').write_text(json.dumps(view,indent=2)+'\n')
tracep=newest('M12-TRACE-*/result.json',R/'docs/quality/m12-runs');trace=load(tracep);assert trace['status']=='PASS' and all(digest(R/name)==h for name,h in trace['sha256'].items())
artifacts={k:rel(p) for k,p in [('local_check',checkp),('production_browser',prodpath),('review_browser',browserpath),('native',nativepath),('build',buildpath),('aggregate_benchmark',benchpath),('sort_benchmark',sortpath),('data_regression',regpath),('trace',tracep),('native_snapshot',nativepath.parent/'native.png'),('production_snapshot',prodpath.parent/'production.png'),('browser_snapshot',browserpath.parent/'browser.png')]}
gates=dict(data_center_current_acceptance=data['status'],financial_data_v2=reg['regression_status'],formal_api_and_market_tests=market['status'],production_browser_interactions=production['status'],review_browser_interactions=browser['status'],native_webview_interactions=native['status'],native_manual_acceptance='NOT_RUN',performance_comparison='PASS' if bench['status']==sort['status']=='PASS' else 'FAIL',resource_observation='PARTIAL_PASS',synthetic_terminal_independent_acceptance='BLOCKED',real_data_authorization='BLOCKED',full_financial_correctness='NOT_RUN',product_release='NOT_RUN')
results=dict(source_fingerprint=fp,contract='M12-FINANCIAL-CONTRACT-2',original_v1={'run_id':'CENTER-20261128T055030Z-eb7a9c4f','PASS':38,'ERROR':1,'preserved':True},original_39_v2={'PASS':39},financial_v2={'PASS':51},market={'PASS':20,'original_15_preserved':True,'overlap_with_data':8},data_acceptance=data,gates=gates,evidence=artifacts,manual='NOT_RUN: instructions only; no human evidence')
(R/'M12_REGRESSION_RESULTS.json').write_text(json.dumps(results,indent=2)+'\n')
def summary(values):
 a=sorted(values);return dict(samples=len(a),p50_ms=statistics.median(a),p95_ms=a[__import__('math').ceil(.95*len(a))-1])
comparison=dict(source_fingerprint=fp,scope='aggregation uses the same persisted synthetic version; sorting uses a separate deterministic 10000-row in-memory decimal fixture; not full-market throughput',aggregation=bench['aggregation'],sorting=sort,actual_ui_samples={k:summary(v) for k,v in native['observation'].get('samples',{}).items() if v},native_resources={'sample_count':native['sample_count'],'peak_observed_rss_bytes':max(s['rss_kib']*1024 for s in native['samples']),'peak_reported_cpu_percent':max(s['cpu_percent'] for s in native['samples']),'attribution':native['resource_attribution'],'status':'PARTIAL_PASS'},limits=['15 samples per aggregation and sort mode; nearest-rank P95=max for n15','Shared host is not exclusive; substantial run-to-run variability is retained, no SLO or general speedup guarantee','RSS is a high-water observation including allocator caches and prior-loop temporaries, not isolated per-request net allocation','Sorting preparation time separately reported, not hidden in sort-only latency','Browser/UI test artifacts contain extra review instrumentation; production artifact separately tested without __PFRT','Native XPC helpers are temporally attributed; no exclusive or exhaustive ownership proof','Eight navigation cycles prove chart disposal counters, not absence of all long-term heap leaks'],evidence=artifacts)
(R/'M12_BENCHMARK_DELTA.json').write_text(json.dumps(comparison,indent=2)+'\n')
gate=dict(stage='M1.2_CLOSEOUT',status='PARTIAL_PASS',exit_code=4,automated_closeout='PASS',source_fingerprint=fp,gates=gates,financial_gates={k:reg['gates'][k] for k in ['FIN-DATA','FIN-PIT','FIN-CALENDAR','FIN-ACTION','FIN-DATA-CROSS']},data_acceptance=data,evidence=artifacts,stop_reason='manual native acceptance NOT_RUN; independent synthetic-terminal review pending; no M1.3 implementation authorized',product_release=False);(R/'M12_GATE.json').write_text(json.dumps(gate,indent=2)+'\n')
rows=list(csv.DictReader((R/'docs/quality/contracts/m12-v1/M12_DEFECT_STATUS.csv').open()));assert len(rows)==16
for row in rows:
 if row['defect_id'].startswith('DEF-DAT-'):
  row.update(current_version='datasets-m12.1',formal_regression_status='PASS',current_effective_acceptance='PASS',formal_evidence_id=reg['run_id'],m12_fix_status='VERIFIED_UNDER_DATA_CONTRACT_V2',m12_regression_status='PASS',m12_acceptance_status='PASS',m12_note='51 formal DATA tests; explicit current-fingerprint acceptance; synthetic scope only')
with (R/'M12_DEFECT_STATUS.csv').open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
lines=['# M1.2收尾报告','', '自动收尾检查PASS；整体PARTIAL_PASS。DATA已恢复当前有效验收，合成行情终端独立验收仍等待人工原生记录与评审。未进入M1.3。','',f'执行源码指纹：{fp}。测试契约：M12-FINANCIAL-CONTRACT-2。Git前序基线865408a，当前收尾分支codex/m1.2-closeout。','', '迁移保留原39项目标及所有既有金融断言；同步清理退市后行情与因子。v1的38 PASS/1 ERROR、旧绑定、旧源码、历史验收没有覆盖。v2金融51项PASS，原15项行情全保留，扩展后20项PASS（与金融套件重叠8项）。独立负向、旧版本哈希、PIT聚合、精确上限/显式分页、总时限及验收失效策略均有真实执行证据。','',f'DATA独立验收：{data["run_id"]}，accepted_at={data["accepted_at"]}，当前指纹={data["fingerprint"]}。这是新事件，不是沿用旧记录。','', '|门禁|状态|','|---|---|']+[f'|{k}|{v}|' for k,v in gates.items()]
lines+=['','实现与验证：','- Decimal精确键预计算并缓存；完整排序结果和独立大数/小数黄金值一致。','- DuckDB执行历史时点/修订选择、计数和最新历史报价聚合，完整结果与原Python方法一致；保留完整性缓存失效及文件变更拒绝。','- 正式构建无__PFRT；独立正式构建交互通过。review构建仅为附加观测，原生DOM事件不冒充人工硬件。','- 八次导航离开/返回验证图表恢复与活动实例归零/恢复；迟到请求测试等待真正的请求发出后再切换。','- 自选/工作空间事务、原始/复权绘图值、停牌空价与缺失无记录、后台进程重启及Web重新配对都有实际断言。','', '本轮新增失败均保留：时限测试短sleep/None替身不稳定，改为受控阻塞及有效返回，并增加响应发送前的总时限检查；公司行动PIT更正在LIMIT后过滤造成漏记录，已加独立复现及修复；新不可变版本测试首次人工计数12应为13；首次迟到请求测试前置状态未切换导致没有待取消请求，调整驱动后重新执行；没有删除断言或改FACTOR_LISTING_PERIOD。','',f'数据规模：10000标的、{prepared["persisted_bars"]}条真实持久化合成日线、{prepared["persisted_factors"]}因子；两只各10000根；INS_SYN_00002含停牌及缺失专项夹具，其余标的大多3条。不是真实全市场历史。基准与派生版本均保留且旧文件哈希一致。','',f'聚合P50：{bench["aggregation"]["baseline"]["p50_ms"]:.3f} → {bench["aggregation"]["optimized"]["p50_ms"]:.3f} ms；P95：{bench["aggregation"]["baseline"]["p95_ms"]:.3f} → {bench["aggregation"]["optimized"]["p95_ms"]:.3f} ms。',f'排序P50：{sort["measurements"]["baseline"]["p50_ms"]:.3f} → {sort["measurements"]["optimized"]["p50_ms"]:.3f} ms；键构建另需{sort["preparation_ms"]:.3f} ms。完整样本、RSS及限制见M12_BENCHMARK_DELTA.json。','',f'原生{native["sample_count"]}次采样；{native["environment"]}，{native["machine"]}，逻辑CPU={native["cpu_count"]}。XPC归属有局限，资源观察PARTIAL_PASS。人工NOT_RUN，操作说明在M12_MANUAL_ACCEPTANCE.md。','', '迁移影响：新发布拒绝不合法因子，旧不可变文件不自动改写，也不据此宣称旧契约的全部数据已按新契约重新验证。个人配置独立SQLite，金融快照不包含自选。真实提供商无授权BLOCKED；保持16项历史缺陷编号及复现记录，不关闭指标/回测等后续缺陷。','', '已停止扩展。分区不可变文件与增量发布仍是正式后续任务；未取消原始需求，未冻结全产品架构。','', '证据索引：']+[f'- {k}: {v}' for k,v in artifacts.items()]
(R/'M12_CLOSEOUT_REPORT.md').write_text('\n'.join(lines)+'\n')
script_paths=list((R/'docs/management').glob('m12_*.py'))+list((R/'scripts').rglob('*.py'))+list((R/'scripts').glob('m12_*.mjs'))+list((R/'scripts').glob('m12_*.js'))+[Path(__file__).resolve()]
(R/'M12_CLOSEOUT_SCRIPT_HASHES.json').write_text(json.dumps({rel(p):digest(p) for p in sorted(script_paths) if '__pycache__' not in p.parts},indent=2)+'\n')
# Package current official sources + relevant new and old evidence; never include credentials/data/toolchains.
folder=R/'review_exports'/('M12_CLOSEOUT_REVIEW-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ'));folder.mkdir(parents=True);included=set()
for name in ['backend/src','backend/tests','apps/web/src','apps/desktop/src','packages/contracts','fixtures/financial_golden','scripts','docs/quality/contracts/m12-v1','docs/quality/m12-closeout-audit','docs/quality/m11-acceptance']:
 included.update(p for p in (R/name).rglob('*') if p.is_file() and '__pycache__' not in p.parts)
included.update(p for p in run.rglob('*') if p.is_file() and p.suffix!='.tiff')
for folder_path in [tracep.parent,checkp.parent,regpath.parent,R/'docs/quality/m11-center-runs/CENTER-20261128T055030Z-eb7a9c4f']:
 included.update(p for p in folder_path.iterdir() if p.is_file())
# Carry all closeout checks, including the transient API failure and intermediate DATA regressions.
for base_name,pattern,cutoff in [('docs/quality/m12-runs','M12-CHECK-*','M12-CHECK-20261128T064000Z'),('docs/quality/m11-center-runs','CENTER-*','CENTER-20261128T064000Z')]:
 for child in (R/base_name).glob(pattern):
  if child.name>=cutoff:included.update(p for p in child.rglob('*') if p.is_file() and p.suffix!='.tiff')
included.update(p for p in (R/'docs/quality/m11-center-runs/CENTER-20261128T043102Z-739be36f').glob('*') if p.is_file())
for pattern in ['M12*.*','MARKET_*.md','WATCHLIST_MODEL.md','WORKSPACE_MODEL.md','FINANCIAL_*.json','FINANCIAL_*.yaml','FINANCIAL_*.csv','requirements*.lock','pyproject.toml','AGENTS.md','MVP_TRACEABILITY.csv','REQUIREMENTS.csv','SOURCE_REQUIREMENTS.csv','M1_BACKLOG.csv','TASK_BACKLOG.csv','TEST_ACCEPTANCE.csv','DEFECT_REGISTER.csv','ARCHITECTURE_BASELINE.md']:
 included.update(p for p in R.glob(pattern) if p.is_file() and p.name not in ['M12_REVIEW_MANIFEST.sha256','M12_REVIEW_PACKAGE.json','M12_CLOSEOUT_REVIEW_MANIFEST.sha256','M12_CLOSEOUT_REVIEW_PACKAGE.json'])
for name in ['apps/web/package.json','apps/web/package-lock.json','apps/web/tsconfig.json','apps/web/index.html','apps/desktop/Cargo.toml','apps/desktop/Cargo.lock','apps/desktop/build.rs','apps/desktop/tauri.conf.json','docs/management/m12_closeout_review.py']:included.add(R/name)
included.update(p for p in (R/'docs/management').glob('m12_*.py'))
manifest=[]
for p in sorted(included):
 dest=folder/p.relative_to(R);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dest);manifest.append(digest(dest)+'  '+rel(p)+'\n')
(folder/'MANIFEST.sha256').write_text(''.join(manifest));(R/'M12_CLOSEOUT_REVIEW_MANIFEST.sha256').write_text(''.join(manifest));archive=folder.with_suffix('.tar.gz')
with tarfile.open(archive,'w:gz') as t:t.add(folder,arcname='M12_CLOSEOUT_REVIEW')
with tarfile.open(archive) as t:
 for row in manifest:
  h,name=row.rstrip('\n').split('  ',1);assert hashlib.sha256(t.extractfile('M12_CLOSEOUT_REVIEW/'+name).read()).hexdigest()==h
(R/'M12_CLOSEOUT_REVIEW_PACKAGE.json').write_text(json.dumps(dict(path=rel(archive),sha256=digest(archive),members=len(manifest),bytes=archive.stat().st_size,status='REVIEW_PENDING_MANUAL_ACCEPTANCE'),indent=2)+'\n');print(json.dumps(dict(automated='PASS',stage='PARTIAL_PASS',archive=str(archive),members=len(manifest),bytes=archive.stat().st_size)))

# Packaging succeeded; the complete stage still returns PARTIAL_PASS (4).
raise SystemExit(gate["exit_code"])
