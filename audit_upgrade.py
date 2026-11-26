import csv,collections,pathlib,re,json
P=pathlib.Path(__file__).parent
def read(n):
 with (P/n).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write(n, rows):
 with (P/n).open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
s=read('SOURCE_REQUIREMENTS.csv'); r=read('REQUIREMENTS.csv'); t=read('TRACEABILITY.csv'); b=read('TASK_BACKLOG.csv'); a=read('TEST_ACCEPTANCE.csv')
S={x['source_id']:x for x in s}; R={x['requirement_id']:x for x in r}; B={x['task_id']:x for x in b}; A={x['test_id']:x for x in a}
assert len(S)==len(s) and len(R)==len(r) and len(B)==len(b) and len(A)==len(a)
assert {x['source_id'] for x in t}==set(S) and {x['requirement_id'] for x in t}==set(R)
assert all(S[x['source_id']]['requirement_id']==x['requirement_id'] for x in t)
assert all(B[x['task_id']]['requirement_id']==x['requirement_id'] and A[x['test_id']]['requirement_id']==x['requirement_id'] and A[x['test_id']]['acceptance_id']==x['acceptance_id'] for x in r)
reverse=collections.defaultdict(set)
for y in t: reverse[y['requirement_id']].add(y['source_id'])
assert all(set(x['source_ids'].split('|'))==reverse[x['requirement_id']] for x in r)
# Expected atomic question counts manually checked against visible Q lists, not lexical identity.
expected={'07':[18,20,17,20,22,18,19,22,20,20,20,15,18,16], '08':[15,18,21,22,20,17,19,18,19,17,19,17,14], '09':[17,20,17,20,16,24,20,21,18,24,17,17,17,10], '10':[26,16,18,20,18,15,18,19,20,22,24,23,27,25,14,20,18], '11':[14,16,15,18,18,20,20,20,20,16,18,18,22,18]}
counts=[]
for m, arr in expected.items():
 for i,n in enumerate(arr,1):
  actual=sum(x['module']==m and x['source_type']=='USER' and bool(re.match(rf'^Q{i}(?: |$)',x['question'])) for x in s)
  counts.append(dict(module=m,question=f'Q{i}',expected=n,actual=actual,result='数量一致' if n==actual else '差异',scope='仅数量核对，非逐字校验'))
write('QUESTION_COUNT_AUDIT.csv',counts)
# Only crosswalk visible assistant numbered tables, excluding consolidated overall groups.
links=[]
for x in s:
 m=x['module']; g=x['legacy_prefix']; i=int(x['source_order']); legacy=''; note=''
 if m in ('08','09','10','11','12') and not g.endswith('-G'):
  j=i
  if g=='UI-T' and i>=17:j=i-1
  if g=='TRD-M' and i>=4:j=i-1
  if g=='TRD-K':j=1 if i<=2 else 2 if i<=4 else i-2
  legacy=f'{g}{j:03d}'; note='可见历史表按组顺序核对；合并项允许多对一；仍需语义复核'
  if x['source_type']!='USER':note='可见历史派生/合规表按组顺序定位；不是用户确认'
 links.append(dict(source_id=x['source_id'],requirement_id=x['requirement_id'],legacy_id=legacy,review_status='候选已定位' if legacy else '待原文或总体项映射',note=note))
write('LEGACY_CROSSWALK.csv',links)
# Append supplemental summary rows as separate candidate overlay; preserve canonical IDs and baseline bytes.
supp=[]
for g, m, typ, items in [('IND-G','04','USER_SUMMARY',['通达信、Python、同花顺语言支持','常用函数与语法兼容，明确不支持项','每日、事件及自定义频率跟踪','保留原始历史结果并支持重新计算','手工、导入、公开授权及AI辅助公式来源','具备全市场计算能力，实际范围用户指定','指标跨模块统一复用','指标体系持续演进']),('QNT-X','06','PROPOSED_SUMMARY',['运行唯一标识','配置快照','数据快照锁定','随机种子','引擎版本','运行模式差异说明','快速与精细模式','数据覆盖率','预热期','失败结果标记','资源预算','中断恢复','本地并行','远程节点','数据变化影响','重新验证','模拟与历史差异','结果有效期','风险模型假设','结果完整性']),('EVO','01','USER_SUMMARY',['长期可扩展与持续迭代（原EVO编号组明细待补）'])]:
 for i,item in enumerate(items,1):
  supp.append(dict(supplement_id=f'SUP-{m}-{g}-{i:03d}',module=m,legacy_group=g,source_type=typ,description=item,canonical_requirement_id='',status='摘要补录；待核对旧编号及重复项，不计入规范需求总数'))
write('SUPPLEMENT_CANDIDATES.csv',supp)
# Actual source-to-POC links based on targeted source text, no fabricated product tests.
patterns={'POC06-PIT':['历史时点查询','历史时点数据查询','历史时点数据验证测试','历史数据可用时间验证'],'POC03-COMMIT':['核心数据事务完整性','数据写入中断恢复'],'POC09-SQLITE':['完整金融数据库备份','备份文件完整性验证','全量数据恢复'],'POC07-JOBS':['任务重复执行防护','服务重启后未完成任务恢复'],'POC05-MA':['指标计算一致性测试','常用技术指标'],'POC06-REFERENCE':['量化回测正确性测试'],'EXTRA-FTS':['全文搜索','知识库全文及语义检索性能']}
pr=[]
for test,terms in patterns.items():
 for x in s:
  if x['source_text'] in terms:
   pr.append(dict(poc_id=test,source_id=x['source_id'],requirement_id=x['requirement_id'],evidence='POC_RESULTS.json',status='局部机制证据；产品验收未执行'))
write('POC_TRACEABILITY.csv',pr)
# Candidate grouping by shared capability; ownership only, does not assert equivalence.
owner_groups={'MASTER':'标的与日历','DATA':'数据治理','IO':'数据治理','BACKUP':'数据治理','QUOTE':'行情','FUND':'基本面','IND':'指标公式','QUANT':'量化研究','BACKTEST':'量化研究','RESEARCH':'研究资产','RULES':'交易规则','PERF':'绩效','PORT':'组合资产','RISK':'风险','TRADE':'交易','SCREEN':'筛选','TOOLS':'专业工具','ALERT':'预警','EVENT':'事件','TASK':'任务调度','KNOW':'知识库','AI':'AI','REPORT':'报告','UI':'交互','EXT':'扩展','OPS':'系统运行','PLATFORM':'系统运行','SEC':'安全','QUALITY':'质量','PRODUCT':'产品约束','TRACK':'指标跟踪'}
write('CAPABILITY_OWNERSHIP.csv',[dict(requirement_id=x['requirement_id'],owner=x['owner'],capability=owner_groups.get(x['owner'],x['owner']),current_phase=x['phase_proposal'],review='归属建议，非语义去重；优先级待冻结') for x in r])
summary={'source_records':len(s),'canonical_candidates':len(r),'mapping_records':len(t),'tasks':len(b),'test_templates':len(a),'question_groups_checked':len(counts),'question_groups_count_match':sum(x['result']=='数量一致' for x in counts),'legacy_link_rows':sum(bool(x['legacy_id']) for x in links),'supplement_candidates':len(supp),'poc_links':len(pr),'phase_counts':dict(collections.Counter(x['phase_proposal'] for x in r))}
(P/'AUDIT_RESULTS.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
print(json.dumps(summary,ensure_ascii=False,indent=2))
