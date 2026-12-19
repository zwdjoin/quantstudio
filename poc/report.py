# -*- coding: utf-8 -*-
"""Generate evidence overlay without updating requirement registries."""
import csv,hashlib,json
from pathlib import Path
P=Path(__file__).resolve().parent; R=P.parent
base=json.loads((P/'BENCHMARK_RESULTS.json').read_text()); front=json.loads((P/'FRONTEND_RESULTS.json').read_text())
base['frontend']=front
base['dependency_audit']=json.loads((P/'NPM_AUDIT.json').read_text())['metadata']['vulnerabilities']
files=['AGENTS.md','PRD.md','SYSTEM_ARCHITECTURE.md','MVP_SCOPE.md','REQUIREMENTS.csv','TRACEABILITY.csv','AUDIT_V0.10.md','POC_REPORT.md','POC_RESULTS.json','COVERAGE_AUDIT.md','OPEN_QUESTIONS.md']
base['baseline_sha256']={f:hashlib.sha256((R/f).read_bytes()).hexdigest() for f in files}
base['reproduction']=['poc/.venv/bin/python poc/run.py','node poc/browser-test.mjs','python3 poc/report.py']
(R/'BENCHMARK_RESULTS.json').write_text(json.dumps(base,ensure_ascii=False,indent=2)+'\n')
rows=list(csv.DictReader((R/'REQUIREMENTS.csv').open(encoding='utf-8-sig')))
trace=list(csv.DictReader((R/'TRACEABILITY.csv').open(encoding='utf-8-sig')))
ids={'POC-01':['REQ-PRODUCT-0038','REQ-PRODUCT-0076'],'POC-03':['REQ-OPS-0095','REQ-OPS-0104'],'POC-04':['REQ-QUOTE-0002'],'POC-05':['REQ-QUALITY-0070'],'POC-06':['REQ-DATA-0077','REQ-QUALITY-0071'],'POC-07':['REQ-TASK-0014','REQ-TASK-0072'],'POC-08':['REQ-SEC-0040','REQ-SEC-0064'],'POC-09':['REQ-BACKUP-0001','REQ-BACKUP-0009','REQ-BACKUP-0015']}
with (P/'TRACEABILITY_OVERLAY.csv').open('w') as f:
 writer=csv.writer(f);writer.writerow(['poc','requirement_id','title','task_id','test_id','acceptance_id','source_ids','confirmation_status','evidence','scope'])
 for poc, reqs in ids.items():
  for id in reqs:
   row=next(x for x in rows if x['requirement_id']==id)
   assert any(x['requirement_id']==id for x in trace)
   writer.writerow([poc,id,*[row[k] for k in ['title','task_id','test_id','acceptance_id','source_ids','confirmation_status']],'BENCHMARK_RESULTS.json','局部探针关联；正式验收未执行'])
lines=['# PoC 测试报告','',f"本次机器：{base['environment']['hardware']}。全部为合成数据；完整PoC门禁均未通过，状态为局部证据加待验证项。",'', '|PoC/用例|局部结果|耗时ms|采样峰值RSS MiB|','|---|---|---:|---:|']
for x in base['results']:
 if x['test']=='remaining-gate': continue
 rss=x['peak_sampled_process_tree_rss_bytes'];lines.append(f"|{x['poc']} / {x['test']}|{x['status']}|{x['elapsed_ms']}|{round(rss/1048576,2) if rss is not None else '未测得'}|")
a=front['actual'];lines+=['',f"Chrome无头：{a['rows']}行、{a['sortSamples']}排序样本，P95 {a['sortP95Ms']:.3f}ms；{a['frameSamples']}帧，P95 {a['frameP95Ms']:.3f}ms，平均{a['fps']:.2f}fps。排序不含React绘制；60fps为观测目标，不据平均值宣告持续达到目标。",'', '复现、输入及预期见 POC_EXECUTION_PLAN.md 和 BENCHMARK_RESULTS.json；原始逐用例实际值、错误栈、时间及RSS均在JSON。5ms RSS采样可能漏短峰值，进程和子进程求和会包含共享页及历史保留内存；不是各用例独立分配量。浏览器CDP仅给JS堆及累计进程CPU时间，未测浏览器整体峰值RSS/CPU占用率。', '', 'POC-01：真实React/TS构建与Python进程HTTP通信通过，Tauri未构建。POC-03：DuckDB真实Parquet及SQLite中断恢复局部通过。POC-04：自制虚拟列表和Canvas缩放/键盘事件冒烟，未验证成熟图表库及原生多窗口。POC-05/06：参考口径通过，不是通用公式或回测引擎。POC-07：进程恢复和同事务效果去重通过，软内存终止存在超调。POC-08：可信负向探针通过，不可信代码保持禁用。POC-09：静止快照恢复与DDL失败回滚通过，非安装包回退。POC-02无凭证阻断。', '', '首次受限环境API与sandbox失败保留于 poc/INITIAL_SANDBOX_RESULTS.json；获准限制外重跑后局部探针通过。初始Vite审计高危保留于INITIAL_NPM_AUDIT，更新7.3.8后当前audit总数为0；构建和浏览器已复测。', '', '需求关联：poc/TRACEABILITY_OVERLAY.csv 为只读登记库生成的增量覆盖层，包含现有REQ/TASK/TC/AC及来源确认状态；关联仅作定位，不表示该需求已满足。权限关联仍不能表示整个脚本/AI安全边界通过。', '', '修改文件：新增poc/内原型、固定依赖、运行与报告脚本、结果和截图；根目录新增用户要求的7份交付文件。原登记库、旧PoC证据及架构文件保持原样，本目录无Git仓库，未执行提交。', '', '迁移影响：仅临时合成SQLite/Parquet目录，测试结束删除；没有修改用户数据或软件安装。升级前快照回退不保留之后新增数据。', '', '未完成事项和强制门禁见 BLOCKERS.md；这批文件是技术验证过程与局部证据交付，不是产品通过声明。']
(R/'POC_TEST_REPORT.md').write_text('\n'.join(lines)+'\n')
(R/'ENVIRONMENT_REPORT.md').write_text('# 实际环境报告\n\n'+json.dumps(base['environment'],ensure_ascii=False,indent=2)+'\n\nNode v26.4.0；npm 11.17.0；Vite 7.3.8；React 19.2.0；TypeScript 5.9.3；Playwright-core 1.56.1。macOS 26.6.2 build25G83，MacBook Air M5，10核（4性能/6能效），16GB统一内存。Chrome版本见FRONTEND_RESULTS用户代理。已安装CommandLineTools，Rust/Cargo不在PATH；PyArrow未安装。本次Parquet完全通过DuckDB执行。系统硬件标识不入报告。\n\n网络依赖通过获准访问下载到poc隔离目录；未全局安装或修改系统服务。普通受限执行无法绑定loopback/枚举进程/应用嵌套sandbox，真实测试获准限制外运行。依赖固定见requirements和package-lock。\n')
print('Generated root reports and trace overlay; registry untouched')
