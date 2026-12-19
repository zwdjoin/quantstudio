from pathlib import Path
import json,sys,csv,tarfile,hashlib,shutil,subprocess
from importlib.metadata import version
R=Path(__file__).resolve().parents[1];g=json.loads((R/'M101_GATE.json').read_text());run=R/'docs/quality/m101-runs'/g['run_id'];assert json.loads((run/'result.json').read_text())==g
assert g['levels']['L1']=='PASS' and g['levels']['L3']=='FAIL' and g['status']=='FAIL' and g['exit_code']==1
assert len([r for r in g['checks'] if r.get('defect_id') and r['status']=='FAIL'])==10
for name in ['python','node','jsonschema','buildtools']:
 source=Path('/private/tmp')/('m101-'+name+'-install.log')
 if source.exists():shutil.copyfile(source,run/('setup-'+name+'.log'))
env={'python':sys.version,'dependency_environment':sys.prefix,'node_modules_is_symlink':(R/'apps/web/node_modules').is_symlink(),'runtime_packages':{n:version(n) for n in ['fastapi','uvicorn','pydantic','duckdb','jsonschema','pip','setuptools']},'node':subprocess.check_output(['node','--version'],text=True).strip(),'cargo_target':'.m101/target'}
assert '.m101' in sys.prefix and not env['node_modules_is_symlink'];(run/'environment.json').write_text(json.dumps(env,indent=2))
(run/'MANIFEST.sha256').write_text(''.join(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+f.name+'\n' for f in sorted(run.iterdir()) if f.is_file() and f.name!='MANIFEST.sha256'))
(R/'GOVERNANCE_CHECK_REPORT.md').write_text('''# 需求及缺陷治理检查
2642来源、2606规范候选与MVP覆盖层原编号/来源/确认状态保持。统一L1执行source/REQ/TASK/TC/AC对应、依赖DAG、完成任务正式证据及验收检查。门禁自测包含错误依赖、伪造确认状态、错误AC、无证据完成和无正式回归关单的实际子进程拒绝测试。
缺陷表保留原描述、优先级与历史证据，增加reproduction/fix/regression/acceptance独立列、severity/module/blocking_gate/evidence_id；金融类CRITICAL阻塞L3，其他HIGH阻塞L2。DEF-DAT-01映射repro_integrity_cache，纠正M1.0误记NOT_RUN，原历史日志/登记在Git保留。DEFECT_STATUS_DELTA始终与f8df71f登记对比，不因重跑丢失原差异。
10条回归矩阵完整且唯一。历史复现FAIL表示缺陷成功复现，不能视为正式修复验收；当前所有修复未实施、正式回归和验收未执行。本阶段不关闭金融缺陷。
''')
(R/'M101_TEST_REPORT.md').write_text(f'''# M1.0.1评审报告
最终执行{g['run_id']}；分级结果{g['levels']}；完整发布{g['status']}/{g['exit_code']}。Foundation真实通过；完整发布保持失败，符合本阶段停止条件，不是产品交付或M1.1实施授权。
实际命令、退出码、逐项日志、源码SHA及原生观察见本run。正式基础单元8项、门禁与治理子进程自测见gate-tests.log（包含六种退出码和兼容入口）；Wheel/React构建、契约安全和历史hash检查均实际执行通过。Tauri正式源代码在独立.m101/target构建并真实启动约10秒，native_observation.json记录PID/平台/时长；只证明空壳启动，不是金融业务UI、签名分发或OS隔离通过。
独立Python/Node环境已建立，版本见requirements-quality.lock及apps/web/package-lock.json；Cargo只复用下载缓存，不复用PoC target或业务代码。构建工具固定，Wheel使用本环境no-build-isolation避免旧pip复制整个仓库。初始化安装输出的SSL版本检查警告保留，未通过关闭证书或系统安全绕过。
Pydantic生成JSON Schema/OpenAPI/TypeScript，L1比对并由tsc构建；GATE_STATE_SCHEMA验证真实报告状态和退出码对应。凭证模式/正式PoC依赖AST/路径逃逸/loopback/业务禁用检查已纳入；生产认证与OS隔离仍未验收。
变更：scripts统一执行/治理/证据工具、分级policy/schema、自测、缺陷覆盖矩阵与状态拆分、契约产物、独立环境忽略及本轮文档。历史PoC、M10_GATE、M1.0日志和原始需求未改，由history门禁验证。无生产schema迁移、无金融业务代码迁入/修复；未重新选择架构。
已知限制：真实供应商授权BLOCKED，正式业务模块NOT_RUN，金融缺陷10项继续FAIL，生产认证/跨平台/OS隔离与完整发布尚未通过。权限见M101_PERMISSION_REGISTER。当前完成门禁工程修复后停止扩展。
''')
files=[]
for folder in ['scripts','backend','apps','packages']:
 for p in (R/folder).rglob('*'):
  if p.is_file() and not p.is_symlink() and not any(x in p.relative_to(R).parts for x in ['node_modules','dist','target','__pycache__','gen']):files.append(p)
files+=list((R/'docs/quality/m101-runs').rglob('*.json'))+list((R/'docs/quality/m101-runs').rglob('*.log'))+list((R/'docs/quality/m101-runs').rglob('*.sha256'))
files += [R/n for n in ['M101_PLAN.md','QUALITY_GATES.md','GATE_POLICY.yaml','GATE_STATE_SCHEMA.json','REGRESSION_MATRIX.csv','DEFECT_STATUS_DELTA.csv','GOVERNANCE_CHECK_REPORT.md','M101_TEST_REPORT.md','M101_GATE.json','M101_PERMISSION_REGISTER.md','DEFECT_REGISTER.csv','M1_BACKLOG.csv','MVP_TRACEABILITY.csv','requirements-quality.lock','requirements.lock','pyproject.toml','.gitignore']]
# Reproduction dependencies are review-only historical references, never formal runtime imports.
files += [R/n for n in ['round4/core/indicators.py','round4/core/data.py','round4/core/backtest.py','round3/core/hashing.py','SOURCE_REQUIREMENTS.csv','REQUIREMENTS.csv','TASK_BACKLOG.csv','TEST_ACCEPTANCE.csv','docs/management/M04_END_SNAPSHOT.json']]
files=sorted(set(files));manifest=R/'M101_MANIFEST.sha256'
def digest(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
manifest.write_text(''.join(digest(p)+'  '+str(p.relative_to(R))+'\n' for p in files))
with tarfile.open(R/'M101_REVIEW.tar.gz','w:gz') as t:
 for p in files+[manifest]:t.add(p,arcname=str(p.relative_to(R)),recursive=False)
with tarfile.open(R/'M101_REVIEW.tar.gz') as t:
 assert set(t.getnames())=={str(p.relative_to(R)) for p in files+[manifest]}
 for p in files:assert hashlib.sha256(t.extractfile(str(p.relative_to(R))).read()).hexdigest()==digest(p)
print('review verified',len(files),'hashed members')
