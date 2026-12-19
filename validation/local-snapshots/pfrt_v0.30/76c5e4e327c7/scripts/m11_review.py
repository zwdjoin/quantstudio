from pathlib import Path
import json,csv,sys,tarfile,hashlib,subprocess
R=Path(__file__).resolve().parents[1];g=json.loads((R/'M11_GATE.json').read_text());run=R/'docs/quality/m11-runs'/g['run_id'];formal=json.loads((run/'formal.json').read_text());assert formal['tests'] and all(t['status']=='PASS' for t in formal['tests'])
register=list(csv.DictReader((R/'FINANCIAL_DEFECT_REGISTER.csv').open()));data=[r for r in register if r['defect_id'].startswith('DEF-DAT-')];assert len(data)==5 and all(r['fix_status']=='FIXED' and r['formal_regression_status']=='PASS' and r['acceptance_status']=='PASS' for r in data)
(R/'FINANCIAL_TEST_REPORT.md').write_text(f'''# M1.1数据中心金融正确性专项报告
本轮范围DEF-DAT-01至05，正式实现backend/src/pfrt/datasets，未改历史PoC或原始2642/2606需求库，未实施指标/回测业务。金融语义与范围以FINANCIAL_CORRECTNESS_SPEC为准；验收仅自动强制测试和合成数据契约，不是完整产品/真实供应商验收。

执行{g['run_id']}：{len(formal['tests'])}项正式金融测试通过，基础回归23项（其中包含金融测试）、治理/历史保护及L1工程门禁另见本轮m101-runs日志。DEF-DAT-01缓存与同大小/mtime恢复篡改、替换、restart、strict/缺失/路径拒绝；DEF-DAT-02排序唯一日历；DEF-DAT-03多键PIT/单位来源/修订/null/时区；DEF-DAT-04合法行动与非法比例/现金/重复；DEF-DAT-05多故障点、真实进程硬退出、独立恢复及孤立引用宽限保护。批量与实际append_facts增量一致，重复修订拒绝。SHA-256分块读，缓存命中不重复全文件hash，strict研究核验不跳过。

五项技术缺陷FIXED、正式回归PASS、契约范围自动验收PASS；正式证据与历史证据字段分离，formal_acceptance.json引用不可变result/data_acceptance与SHA，历史复现仍FAIL/NOT_RUN。历史脚本改为保留正式fix/regression/acceptance字段，不能将复现结果覆盖正式修复。L3 --module DATA独立通过；ALL保留其他金融模块FAIL/NOT_RUN；真实来源无授权BLOCKED。

独立参考：人工十进制/PIT固定列表、简单内存按时点选择、动作参数人工结果及事务协议不变量。FINANCIAL_GOLDEN_TESTS列明容差0，未放宽任何历史测试。15项测试含大量异常/故障subtests，不把简单动作算例说成账户/回测引擎。

真实失败已保留：首轮macOS系统临时目录符号链接误判导致路径拒绝；工程回归中旧“DATA未实施返回3”的夹具过期，在DATA正式实施后调整为IND仍返回3并新增DATA返回0断言，未删除测试/降低标准。早期PENDING_REVIEW记录保留；最终技术验收依本轮授权执行的正式强制测试登记，产品独立评审仍单列。

边界：只接受显式合成来源/许可；不含真实供应商/生产认证/金融业务网络接口。stat缓存是可信本地单写目录优化，不是对抗同用户或OS控制者的持续密码学监控；strict=True、引用登记和恢复必须hash。Windows持久化适配未验证则拒绝；Linux正式平台验收NOT_RUN。复杂行动、财务比率、指标递推、T+1账本/退市/绩效留给后续阶段。单写假设、SQLite目录权威和孤立清理边界详见契约，不宣称完整多写者GC安全。无生产数据schema迁移，新增独立测试数据目录，旧研究版本不删除。

需求/任务/TC/AC关联见FINANCIAL_REGRESSION_MATRIX，原始验收状态未改。当前缺陷任务已按正式证据DONE，M1-DATA更大真实数据范围尚未完成。环境与代码文件hash在M11_GATE/result；所有历史及失败记录保留。关闭本阶段后不自行推进M1.3/M1.5；DEF-BT-01/02含义差异已记录，不擅改历史ID。
''')
files=[]
for folder in ['backend/src/pfrt/datasets','backend/tests/financial','fixtures/financial_golden','FINANCIAL_GOLDEN_TESTS','docs/quality/m11-runs']:
 for p in (R/folder).rglob('*'):
  if p.is_file() and '__pycache__' not in p.parts:files.append(p)
# All new engineering gate logs in this stage, without bundling prior M1.0.1 snapshots twice.
baseline_logs=set(subprocess.check_output(['git','ls-tree','-r','--name-only','3cf5d00','docs/quality/m101-runs'],cwd=R,text=True).splitlines())
for p in (R/'docs/quality/m101-runs').rglob('*'):
 if p.is_file() and str(p.relative_to(R)) not in baseline_logs:files.append(p)
files += [R/n for n in ['FINANCIAL_CORRECTNESS_SPEC.md','FINANCIAL_GATE_POLICY.yaml','FINANCIAL_REGRESSION_MATRIX.csv','FINANCIAL_DEFECT_REGISTER.csv','FINANCIAL_TEST_REPORT.md','M11_GATE.json','DEFECT_REGISTER.csv','DEFECT_STATUS_DELTA.csv','M1_BACKLOG.csv','docs/quality/formal_acceptance.json','scripts/financial_gate.py','scripts/financial_test_driver.py','scripts/m11_review.py','scripts/quality_gate.py','scripts/quality/sync_defects.py','scripts/quality/test_gates.py']]
files=sorted(set(files));manifest=R/'M11_MANIFEST.sha256'
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
manifest.write_text(''.join(sha(p)+'  '+str(p.relative_to(R))+'\n' for p in files))
with tarfile.open(R/'M11_REVIEW.tar.gz','w:gz') as t:
 for p in files+[manifest]:t.add(p,arcname=str(p.relative_to(R)),recursive=False)
with tarfile.open(R/'M11_REVIEW.tar.gz') as t:
 for p in files:assert hashlib.sha256(t.extractfile(str(p.relative_to(R))).read()).hexdigest()==sha(p)
print('verified',len(files),'hashed members')
