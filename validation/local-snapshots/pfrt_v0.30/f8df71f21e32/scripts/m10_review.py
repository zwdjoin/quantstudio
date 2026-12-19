from pathlib import Path
import sys,json,csv,hashlib,tarfile,subprocess
R=Path(__file__).resolve().parents[1];run=Path(sys.argv[1]).resolve();gate=json.loads((run/'result.json').read_text());assert json.loads((R/'M10_GATE.json').read_text())['run_id']==gate['run_id']
summary=f'''# M1.0 初始化评审报告
分支mvp/m1.0-initialization；M0.4结束标签m0.4-end-20261128，基线96a03b0。原2642/2606需求记录未改；历史PoC文件逐项hash验证，结果见M10_GATE。
本阶段只交付工程基础与治理/缺陷测试评审材料，不能作为业务模块或产品交付。正式后端不依赖历史PoC；隔离复现工具单独读取历史合成实现，不启用真实数据、交易或研究脚本。
实际运行{gate['run_id']}，分级结果：{json.dumps(gate['stages'],ensure_ascii=False)}，整体{gate['overall']}。正式测试/构建日志和复现actual保留在同一run中。金融缺陷FAIL表示复现出未修复缺陷；不是基础服务单元失败，不能据此宣称整体通过。
本轮文件：apps、backend、packages/contracts、research_sdk、fixtures、docs、scripts、pyproject和requirements.lock，以及根目录要求的治理文件。无生产数据schema迁移；无PoC业务代码迁入。仅.gitignore增加正式开发产物忽略，历史源文件零改动。
许可验证最高优先BLOCKED；MVP范围仍评审稿，部分历史来源是摘要待复核。缺陷按DEFECT_REGISTER依赖实施，正式金融模块/四平台/原生构建和产品发布NOT_RUN项均不外推通过。完成本阶段后停止扩展。
'''
(R/'docs/management/M10_REVIEW_REPORT.md').write_text(summary)
files=[]
for folder in ['apps','backend','packages','research_sdk','fixtures','docs','scripts']:
 for p in (R/folder).rglob('*'):
  if p.is_file() and not p.is_symlink() and not any(x in p.relative_to(R).parts for x in ['node_modules','dist','target','__pycache__','gen']):files.append(p)
files += [R/n for n in ['MVP_IMPLEMENTATION_SCOPE.md','ARCHITECTURE_BASELINE.md','ADR_INDEX.md','PROJECT_STRUCTURE.md','M1_BACKLOG.csv','MVP_TRACEABILITY.csv','DEFECT_REGISTER.csv','TEST_STRATEGY.md','SECURITY_BASELINE.md','DEVELOPMENT_GUIDE.md','M10_GATE.json','pyproject.toml','requirements.lock','.gitignore']]
# Include historical probe dependencies as explicitly marked review references, not production code.
files += [R/n for n in ['round4/core/indicators.py','round4/core/data.py','round4/core/backtest.py','round3/core/hashing.py','SOURCE_REQUIREMENTS.csv','REQUIREMENTS.csv','TRACEABILITY.csv']]
files=sorted(set(files));manifest=R/'M10_MANIFEST.sha256'
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
 return h.hexdigest()
manifest.write_text(''.join(sha(p)+'  '+str(p.relative_to(R))+'\n' for p in files))
with tarfile.open(R/'M10_REVIEW.tar.gz','w:gz') as t:
 for p in files+[manifest]:t.add(p,arcname=str(p.relative_to(R)),recursive=False)
with tarfile.open(R/'M10_REVIEW.tar.gz') as t:
 assert set(t.getnames())=={str(p.relative_to(R)) for p in files+[manifest]}
 for p in files:assert hashlib.sha256(t.extractfile(str(p.relative_to(R))).read()).hexdigest()==sha(p)
print('verified',len(files),'hashed files; manifest itself excluded from self-reference')
