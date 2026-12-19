# coding: utf-8
from pathlib import Path
import json,csv,subprocess,hashlib,collections,shutil
R=Path('/Users/zwd/work/project/qc/qc技术验证/pfrt_v0.30');T=Path('/private/tmp/quantstudio-inventory');state=json.loads((T/'STATE.json').read_text());items=json.loads((T/'CANDIDATES.json').read_text());rows=list(csv.DictReader((T/'INVENTORY.csv').open()));held=[];copied=[]
buildparts={'native-target','pycache','__pycache__','node_modules','target','build','dist','.cache','.cargo','.rustup','.venv','.m101','.m12','data'}
def generated(p):return bool(set(Path(p).parts)&buildparts) or Path(p).suffix in {'.pyc','.rlib','.rmeta','.d','.dylib','.o','.so'}
works={'A_VALIDATION':R/'review_exports/git-archive-a','B_UI':R/'review_exports/git-archive-b','C_DESIGN_ENGINEERING':R/'review_exports/git-archive-c'}
prefix={'A_VALIDATION':'validation/local-snapshots','B_UI':'prototypes/ui/local-snapshots','C_DESIGN_ENGINEERING':'development_snapshots/local-m1'}
allowed={'.py','.ts','.tsx','.js','.mjs','.css','.html','.json','.md','.csv','.sha256','.txt','.log','.toml','.lock','.yaml','.yml','.rs','.sh','.svg','.d.ts'}
for item in items:
 p=item['path'];reason=''
 if generated(p):reason='GENERATED_CACHE_OR_DATA'
 elif Path(p).suffix=='.png':reason='IMAGE_REQUIRES_VISUAL_PRIVACY_REVIEW'
 elif Path(p).suffix not in allowed and Path(p).name not in ['.gitignore','Cargo.lock']:reason='UNCLASSIFIED_FORMAT_RETAIN_LOCAL'
 elif 'secure-runtime' in p:reason='RUNTIME_LOG_REQUIRES_REVIEW'
 if reason:held.append(dict(item,reason=reason));continue
 data=subprocess.check_output(['git','cat-file','blob',item['blob']],cwd=R) if item['origin']!='filesystem' else (Path(item['repository'])/p).read_bytes()
 assert hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()==item['blob']
 target=Path(prefix[item['category']])/Path(item['repository']).name/item['origin'][:12]/p;dest=works[item['category']]/target;dest.parent.mkdir(parents=True,exist_ok=True);assert not dest.exists();dest.write_bytes(data);copied.append(dict(item,archive_path=str(target),sha256=hashlib.sha256(data).hexdigest()))
for category,work in works.items():
 selected=[r for r in copied if r['category']==category];meta=work/('validation' if category=='A_VALIDATION' else 'prototypes/ui' if category=='B_UI' else 'development_snapshots');meta.mkdir(exist_ok=True,parents=True)
 (meta/'ARCHIVE_INDEX.json').write_text(json.dumps(selected,indent=2))
 (meta/'README_ARCHIVE.md').write_text('''# QuantStudio本地成果归档\n\n此目录是不可直接作为生产实现使用的历史参考副本。源目录和原始Git提交没有移动、删除或重写。\n\n版本/轮次以ARCHIVE_INDEX.json的origin提交及原path为准；filesystem代表盘点时工作区版本。每个唯一Git blob只保存一份，其他重复版本通过盘点CSV中的blob关联；原始相对路径保留在每个快照内。该目录不是已恢复依赖的独立运行工程。\n\n用途：保留验证源码、测试、报告及阶段实现供后续评审。环境：原报告中的macOS/Apple Silicon及Python/Node/Rust候选栈；依赖锁文件、运行条件见相应版本和原报告，不将历史PASS用于新版本。已知限制：原型与M1工程候选成熟度不同；真实供应商和产品发布状态按原证据；本次未重跑任何基础技术验证。\n\n公共能力仍以正式工程契约为准；此归档不会使原型成为正式产品。M1候选的apps/backend源码也只是保存的工程快照，不作为本目录内的生产模块或自动验收。\n\nSHA-256、原始路径、来源仓库与提交见索引；同一文件的跨版本/已在GitHub的重复关系见validation盘点表。截图和敏感候选保留原位置，未经视觉/内容审查不公开。\n''')
A=works['A_VALIDATION'];docs=A/'docs/archive-inventory';docs.mkdir(parents=True)
public=[r for r in rows if not generated(r['path']) and r['category']!='EXCLUDED']
with (docs/'INVENTORY.csv').open('w') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(public)
(docs/'HELD_BACK.json').write_text(json.dumps(held,indent=2));shutil.copy2(T/'RISK_REGISTER.json',docs/'RISK_REGISTER.json');(docs/'STATE.json').write_text(json.dumps(state,indent=2));shutil.copy2(T/'inventory.py',docs/'inventory.py');shutil.copy2(__file__,docs/'archive.py')
counts=collections.Counter(x['category'] for x in copied)
report='''# QuantStudio本地盘点报告\n\n## 范围与现状\n盘点实际存在的qc技术验证/pfrt_v0.10、v0.20、v0.30；/Users/zwd/work/project/pfrt_v0.10不存在，未补造。v0.10不是Git仓库，v0.20有未提交恢复/UI改动，v0.30工作区开始时干净。初始分支codex/m1.2-closeout。\n\n远程已实查main、poc/m0.4-research-loop、recovery/research-workbench及docs/project-baseline。PR #1为草稿，head=a88e4916b649ecd096d50613f0ffa071a3d45e55，目标main。绝不向其head推送、评论、合并或改描述。新增三个草稿PR以该提交所在分支为base，形成增量审阅，只有之后人工合并才会改变基线。\n\n## 差异及版本\n尚无任何远程分支包含的本地提交有6个：f8df71f、3cf5d00、76c5e4e、870acfb、865408a、b08be4b，覆盖M1.0至M1.2收尾。M0.1–M0.4已有远程成果但存在同路径内容差异，不能直接覆盖；CSV按Git blob检查远程所有已获取分支，而非只看main。多个本地版本内容重复只存一份，保留每次来源映射。v0.20工作区逐项见STATE与INVENTORY；未提交不等于远程遗漏。\n\n## 清单与提交建议\nINVENTORY.csv是版本级清单，包含原路径、来源版本、Git blob、大小、状态、分类及风险；同路径多行是历史版本，不是文件重复上传。ARCHIVE_INDEX记录安全复制文件的SHA-256。完整含大体积生成物的原始清单位于本机review_exports，公开清单不混入数万条编译缓存。\n\nA验证：Python验证/自动化脚本、性能及安全检查、金融测试、历史成功/失败/阻塞证据。B界面：前端组件、CSS/图表/交互及源版本。C工程与设计：M1模块化单体候选、契约、需求追踪、ADR和验收材料，保持原成熟度。环境及依赖以每个源码版本/原报告为准，本次没有重跑历史基础验证。\n\n## 安全及不建议提交\n依赖环境、node_modules、Rust产物、pycache、数据库/Parquet/运行凭证、未检查压缩包、大文件均保留本地。二进制图像需要视觉隐私审查，尚未审查的不发布；不删除。风险表只列位置/类别，不打印秘密。模式扫描未发现可直接确认的活跃密钥；这不构成无个人信息或授权问题的保证。数据库和私有runtime未读取内容，供应商及真实账户数据不允许发布。\n\n## 目录及计划\nvalidation/local-snapshots：验证与证据；prototypes/ui/local-snapshots：界面源版本；development_snapshots/local-m1：正式工程候选的历史快照。保留原目录，不移动正式模块、不复制门禁到另一套生产流程。目录副本依赖跨类别文件与原仓库路径，运行时先按来源索引恢复完整版本，不能直接把单个快照子目录当完整构建。\n\nA/B/C各用一个新分支与草稿PR，全部基于a88e491，独立提交、不强推、不改main、不合并。风险和截图部分明确保留待审，未声称全部原始二进制已公开。静态盘点验证仅核对内容哈希、安全模式、原路径和远程差异，无产品功能或重新验收声明。\n'''
(docs/'INVENTORY_REPORT.md').write_text(report+'\n本次安全归档唯一内容数：'+str(dict(counts))+'；未发布候选：'+str(len(held))+'。\n')
(T/'ARCHIVE_RESULT.json').write_text(json.dumps(dict(counts=dict(counts),held=len(held),copied=copied),indent=2));print(json.dumps(dict(counts=dict(counts),held=len(held),bytes=sum(x['bytes'] for x in copied))))
