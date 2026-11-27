from pathlib import Path
import csv,json,hashlib,subprocess
R=Path(__file__).resolve().parents[1];root=R.parent
texts={
'INSTRUMENT_MODEL':'''master 单一归属。instrument_id不可重用；issuer_id与listing_id分离；symbol_alias含市场、起止时间、来源与版本。退市保留实体及有效区间，历史标的池不从今日列表反推。公司行动与复权属于datasets/quotes契约。验收：代码复用、退市、跨交易所别名时点查询。''',
'DATA_DICTIONARY':'''草案 v0.1。bar: instrument_id, trading_date(市场日期), open/high/low/close(原始价格，币种/精度显式), volume(股，来源单位需转换), turnover(币种), suspended(未知不可默认为false)。factor: effective_at,available_at,value,revision。statement: issuer_id,period_end,statement_type,consolidation,currency,unit,published_at,available_at,revision。通用manifest/source/license/schema/hash/quality必填；缺失用null并附质量原因，不是0。''',
'PIT_DATA_CONTRACT':'''datasets提供只读snapshot(manifest_id,as_of,source_policy_version)。available_at为最早可用证据时点，UTC ISO8601规范化；无证据拒绝历史可见性承诺。对每个业务主键选择不晚于as_of的最新可用修订，冲突同时间版本需规则裁决。当前pit函数仅单业务键合成夹具且要求规范化同格式时间；不是生产查询。实验固化历史标的池/日历/因子与规则版本。''',
'INDICATOR_CONTRACT':'''indicators唯一数值归属，语义版本m03-v0.1。窗口满N且无null才输出；EMA首个有效值种子，缺失重置；REF非负整数；RSI为简单窗口涨跌比（平盘分母0返回null），并非通达信SMA平滑RSI；BOLL总体标准差、2倍；MACD(12,26,9)，柱为2*(DIF-DEA)。解析器仅字段、六种函数调用及四则运算，不支持常数广播、赋值、绘图语句、SMA、未来引用与完整通达信。九类指标可直接calc，MACD/RSI/BOLL尚未接公式语法。前缀重算证明因果性，不证明有状态增量性能；有状态增量接口待实现。''',
'RESEARCH_ASSET_MODEL':'''research保存strategy_spec_version,experiment_id,run_id,manifest_hash,formula_version,rule/calendar/cost_version,parameters,seed,environment,code_hash,logs,result_hash。运行记录追加不可覆盖。M0.3-D待实施：t日可用信号→下一交易日原始开盘成交，停牌/缺行情拒绝成交，按历史板块日期配置涨跌停/整手/T+1/费用及现金持仓记账。策略结果不是交易授权；本批未实现回测引擎。''',
'JOB_STATE_MACHINE':'''jobs唯一归属。queued→running→succeeded/failed/cancelled；运行恢复经recovering，支持checkpoint才允许paused。lease包含owner_id,attempt_id,fencing_token,expires_at,heartbeat；恢复CAS领取增加token，提交协调者拒绝旧token，幂等键跨attempt稳定。提交manifest与任务完成事件同SQLite事务。取消已提交结果不得自动删除；租约过期不代表旧进程已停止。待补：双worker争抢/时钟漂移/提交后响应前崩溃测试，不声明本批实现。''',
'API_CONTRACTS':'''草案/api/v1/instruments?as_of&cursor&limit；/bars?manifest&instrument_id&start&end；/fundamentals?as_of&manifest；POST /indicator-runs含formula_version和snapshot；GET /jobs/{id}；POST /jobs/{id}/cancel。返回schema_version/request_id，错误AUTH_REQUIRED/LICENSE_BLOCKED/INVALID_FORMULA/DATA_UNAVAILABLE。limit上限1000候选待压测。WS带epoch,sequence,event_time,snapshot_id；缺口重拉快照；显示批量合并不影响采集。Web与native认证分开评审，不能将现有native get_session复制到普通Web。''',
'SECURITY_BOUNDARIES':'''后台提交协调者唯一写核心数据；研究只读manifest。普通Web拟同源HttpOnly会话、CSRF/Origin/Host检查；native拟最小IPC会话能力、短期认证，绑定安装与来源。二者尚非新增实现。0600不隔离同用户进程。不可信脚本、真实交易保持禁用。平台服务/密钥存储/安装操作通过platform端口注入，非macOS不得执行macOS适配器。升级恢复保留新增manifest及数据，不用旧快照覆盖现有目录。审批外部脚本先展示内容/hash，实际脚本存audit。''',
'UI_WORKSPACE_DESIGN':'''React/TS共享UI，Lightweight Charts 5候选蜡烛/十字光标/缩放及MA20叠加；TanStack Table 8排序筛选，Virtual 3行虚拟化，横向滚动31字段。workspace v0草案tab/split存localStorage，无敏感数据；后续version/schema校验和损坏恢复。每秒更新1000/10000行，合成字段明确标签。后台采集独立于UI；隐藏可降绘制不降采集，本批UI没有后台采集实现。原生WebView、键盘、跨窗口、内存/CPU、P95完整交互仍需实测。'''
}
for name,body in texts.items():(R/'design'/f'{name}.md').write_text(f'# {name}\n\n状态：详细设计草案，未冻结，未取消任何原始需求。\n\n{body}\n')
(R/'M02_CLOSEOUT.md').write_text('''# M0.2收尾及决策建议
收尾提交6ee8652，父基线3073647；仅在v0.30提交，v0.20历史与V0.10原始库未改。
原有成功/失败/BLOCKED日志全部保留；review_exports原目录不删除。
TIMED_FOREGROUND_20261127T121755Z：人工点击至有序WS52ms，20.156秒观察78次前台，焦点未观测，自动前台未执行，分发信任跳过。不能外推自动激活/签名分发通过。
建议继续Python模块化单体、独立后台、React/TS、Tauri候选、FastAPI REST/WS、SQLite/DuckDB/Parquet及独立计算进程。未冻结架构。
风险：跨平台、授权金融数据、同用户隔离、Web认证分离、任务fencing、恢复新增数据保护、专业组件原生性能均需继续。分块hash本批新增复用函数，旧M0.2安装脚本仍含整文件读取，历史代码未批量迁移。
''')
(R/'PROVIDER_MATRIX.csv').write_text('provider,instruments,daily,adjustment,statements,delisted,license,real_api_status,evidence\nRQData,待授权核验,文档有get_price,文档有adjust_type但独立因子待核验,待核验,待核验,未提供授权,BLOCKED,https://www.ricequant.com/doc/rqdata/cli/manual\nTushare Pro,待接口逐项核验,待接口逐项核验,待接口逐项核验,待接口逐项核验,待接口逐项核验,未提供授权,BLOCKED,https://tushare.pro/document/2\nSynthetic,fixture,fixture,fixture,fixture,fixture,项目合成测试专用,NOT_REAL_DATA,fixtures.json\n')
fixture={'synthetic':True,'version':'m03-fixture-v1','license':'project-test-only','instruments':[{'instrument_id':'SYN001','list_date':'2019-01-01','delist_date':'2020-12-31'}],'bars':[{'instrument_id':'SYN001','date':'2020-01-02','open':10,'high':12,'low':9,'close':11,'volume':1000,'suspended':False}], 'factors':[{'effective_at':'2020-01-02','available_at':'2020-01-02T00:00:00Z','value':1}], 'statements':[{'period_end':'2019-12-31','available_at':'2020-03-01T00:00:00Z','revision':1,'revenue':100},{'period_end':'2019-12-31','available_at':'2020-04-01T00:00:00Z','revision':2,'revenue':90}]}
(R/'fixtures.json').write_text(json.dumps(fixture,indent=2))
rows=list(csv.DictReader((root/'REQUIREMENTS.csv').open(encoding='utf-8-sig')))
with (R/'TRACEABILITY_OVERLAY.csv').open('w') as f:
 w=csv.DictWriter(f,fieldnames=['stage','requirement_id','task_id','test_id','acceptance_id','title','evidence','scope']);w.writeheader()
 for stage,terms,ev in [('A',['A股','复权因子','历史退市','财务报表'],'core/test_core.py;PROVIDER_MATRIX.csv'),('B',['K线','行情表','多标签','工作空间'],'ui/src/main.tsx;results/ui-build.log'),('C',['MA指标','EMA','MACD','RSI','BOLL','指标公式','通达信'],'core/test_core.py;results/core.log')]:
  for row in rows:
   if any(t in row['title'] for t in terms):w.writerow(dict(stage=stage,**{k:row[k] for k in ['requirement_id','task_id','test_id','acceptance_id','title']},evidence=ev,scope='仅局部PoC覆盖；不修改原验收状态'))
(R/'PERMISSION_REGISTER.md').write_text('''# 权限登记
项目内读写、Git提交分支、公开官方文档检索、npm公开依赖下载、合成测试已执行。Git元数据写入由沙箱升级审查放行，未扩大系统权限。
未读账户/密钥/个人资产/供应商数据；未申请辅助功能或自动抢焦点权限；未运行未知研究脚本。npm默认缓存访问被拒，改项目任务专用/tmp缓存，不修改用户缓存所有权。
audit/bootstrap.py与design.py保留实际生成脚本；本包MANIFEST.sha256登记逐文件SHA-256，便于评审。
''')
