from pathlib import Path
import os,sys,json,csv,hashlib,gzip,re,subprocess,datetime,collections,zipfile,shutil,sqlite3,io
R=Path('<PROJECT_ROOT>')
STAMP=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
OUT=R/'review_exports'/STAMP; S=OUT/'PFRT_ROUND2_REVIEW';S.mkdir(parents=True,exist_ok=False)
rows=[];excluded=[];redactions=[];snap={};dedup={};datasets=[];meta_cache={};statusrows=[]
def sha(b):return hashlib.sha256(b).hexdigest()
def dump(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
def csvout(p,fields,data):
 with p.open('w',newline='',encoding='utf-8-sig') as f:
  w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(data)
def git(*args):return subprocess.check_output(['git',*args],cwd=R,text=True)
HEAD=git('rev-parse','HEAD').strip();branch=git('branch','--show-current').strip();git_before=git('diff','--binary','HEAD');status_before=git('status','--short')
# Read only project synthetic session secrets for exact-value redaction; never emit values.
secrets=set()
for p in (R/'round2/m02c/runtime').rglob('session.json'):
 try:
  v=json.loads(p.read_text()).get('token');
  if isinstance(v,str) and len(v)>=12:secrets.add(v)
 except (ValueError,OSError):pass
rules=[
 ('private_key',re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----.*?-----END (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----',re.S),'<REDACTED_PRIVATE_KEY>'),
 ('provider_token',re.compile(r'\b(?:sk-(?:proj-)?[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[A-Z0-9]{16}|xox[baprs]-[A-Za-z0-9-]{16,})\b'),'<REDACTED_API_TOKEN>'),
 ('bearer_value',re.compile(r'(?i)(\bBearer[ \t]+)([A-Za-z0-9_.~+/=-]{8,})'),lambda m:m[1]+'<REDACTED_TOKEN>'),
 ('json_credential',re.compile(r'''(?i)(["'](?:access_token|refresh_token|api_key|apikey|password|passwd|secret|session_token|token)["']\s*:\s*["'])([^"'\r\n]{8,})(["'])'''),lambda m:m[1]+'<REDACTED_VALUE>'+m[3]),
 ('header_value',re.compile(r'''(?im)^([ \t]*(?:Authorization|Proxy-Authorization|Cookie|Set-Cookie)\s*:\s*)[^\r\n]+'''),lambda m:m[1]+'<REDACTED_HEADER>'),
 ('url_password',re.compile(r'(?i)(https?://)[^\s/@:]+:[^\s/@]+@'),lambda m:m[1]+'<REDACTED_USERINFO>@'),
 ('email',re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b'),'<REDACTED_EMAIL>'),
]
def clean(text,src,log=True):
 counts=collections.Counter()
 for v in secrets:
  count=text.count(v)
  if count:text=text.replace(v,'<REDACTED_SYNTHETIC_SESSION>');counts['known_synthetic_session']+=count
 for label,pattern,repl in rules:
  text,n=pattern.subn(repl,text);counts[label]+=n
 text,n=re.subn(re.escape(str(R)),'<PROJECT_ROOT>',text);counts['project_absolute_path']+=n
 text,n=re.subn(r'<USER_HOME>/\s"\'<>:,)\\]+','<USER_HOME>',text);counts['user_home']+=n
 text,n=re.subn(r'<USER_HOME>/\s"\'<>:,)\\]+','<USER_HOME>',text);counts['other_user_home']+=n
 text,n=re.subn(r'(?:/private)?/var/folders/[A-Za-z0-9_./-]+','<SYSTEM_TMP_PATH>',text);counts['system_tmp']+=n
 if log:
  redactions.extend({'source_path':src,'rule':k,'replacements':v,'scope':'export copy only'} for k,v in counts.items() if v)
 return text
SKIP={'.git':'Git object database; selected history/diff exported separately','.venv':'project Python environment','venv':'Python environment','node_modules':'Node dependencies','target':'Rust compiled artifacts','dist':'frontend compiled output','build':'compiled output','__pycache__':'Python cache','.cargo':'Cargo toolchain and registry cache','.rustup':'Rust toolchain/cache','.npm':'npm cache','.cache':'dependency cache','install':'installed native application bundles','artifacts':'Tauri media and binaries','mounts':'mounted installation media','review_exports':'review export output (excluded from source snapshot)'}
allowed={'.md','.json','.jsonl','.csv','.txt','.py','.tsx','.ts','.js','.mjs','.cjs','.rs','.toml','.lock','.html','.css','.yaml','.yml','.sh','.xml','.png','.icns','.ico','.gz','.log','.svg'}
datafiles=[];candidates=[]
for root,dirs,files in os.walk(R,followlinks=False):
 base=Path(root)
 for d in list(dirs):
  p=base/d;rel=p.relative_to(R).as_posix()
  if p.is_symlink():excluded.append({'source_path':rel,'kind':'symlink','reason':'no symlink dereference'});dirs.remove(d)
  elif d in SKIP:excluded.append({'source_path':rel+'/','kind':'directory','reason':SKIP[d]});dirs.remove(d)
 for name in sorted(files):
  p=base/name;rel=p.relative_to(R).as_posix()
  if p.is_symlink():excluded.append({'source_path':rel,'kind':'symlink','reason':'no symlink dereference'});continue
  issecret=name.startswith('.env') or name.lower() in {'id_rsa','id_ed25519','session.json'} or p.suffix.lower() in {'.pem','.key','.p12','.pfx','.keychain','.keychain-db'} or any(x in name.lower() for x in ('credentials','secrets'))
  if issecret:excluded.append({'source_path':rel,'kind':'file','bytes':p.stat().st_size,'reason':'credential/private runtime file; contents not exported'});continue
  isdata='/data/' in '/'+rel or '/runtime/' in '/'+rel
  if isdata and p.suffix.lower() not in {'.json','.jsonl','.log','.csv','.md'}:
   datafiles.append(p);continue
  if name in {'.gitignore'} or p.suffix.lower() in allowed:candidates.append(p)
  else:excluded.append({'source_path':rel,'kind':'file','bytes':p.stat().st_size,'reason':'non-source temporary/unknown binary'})
print('inventory',len(candidates),'export candidates;',len(datafiles),'data/runtime files for metadata only',flush=True)
# Preserve complete evidence; identical logs represented by a content-addressed mapping.
for p in sorted(candidates):
 rel=p.relative_to(R).as_posix();raw=p.read_bytes();h=sha(raw);snap[rel]=h;outrel='project/'+rel;trans=[]
 isgz=p.suffix=='.gz'
 if isgz:
  try:payload=gzip.decompress(raw)
  except Exception:payload=raw;isgz=False
 else:payload=raw
 if p.suffix.lower() not in {'.png','.icns','.ico'}:
  try:
   t=payload.decode('utf-8')
   if p.suffix=='.json':
    try:
     obj=json.loads(t)
     def clean_json(x):
      if isinstance(x,dict):
       out={}
       for k,v in x.items():
        if k.lower() in {'access_token','refresh_token','api_key','apikey','password','passwd','secret','session_token','token'} and isinstance(v,str) and len(v)>=8:
         v='<REDACTED_VALUE>';redactions.append({'source_path':rel,'rule':'json_credential_value','replacements':1,'scope':'export copy only'})
        out[clean(k,rel)]=clean_json(v)
       return out
      if isinstance(x,list):return [clean_json(v) for v in x]
      return clean(x,rel) if isinstance(x,str) else x
     updated=clean_json(obj);t2=json.dumps(updated,ensure_ascii=False,indent=2)+'\n' if updated!=obj else t
    except json.JSONDecodeError:t2=clean(t,rel)
   else:t2=clean(t,rel)
   payload=t2.encode()
   if t2!=t:trans.append('redacted export copy; JSON reserialized if needed')
  except UnicodeDecodeError:
   try:t=payload.decode('utf-8',errors='backslashreplace');payload=clean(t,rel).encode();trans.append('invalid UTF-8 represented with backslash escapes')
   except Exception:raise RuntimeError('unhandled encoding '+rel)
 if isgz:payload=gzip.compress(payload,compresslevel=9,mtime=0);trans.append('gzip recompressed after content scan')
 islog=p.suffix=='.log' or isgz
 key=sha(payload)
 if islog and key in dedup:
  outrel=dedup[key];trans.append('exact exported log duplicate; see canonical export_path');excluded.append({'source_path':rel,'kind':'duplicate_log','bytes':len(raw),'source_sha256':h,'reason':'canonical full log retained at '+outrel})
 else:
  dest=S/outrel;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(payload)
  if islog:dedup[key]=outrel
 rows.append({'source_path':rel,'export_path':outrel,'category':'historical/context' if rel.startswith('poc/') or '/' not in rel else 'round2 evidence/source','original_bytes':len(raw),'original_sha256':h,'export_bytes':len(payload),'export_sha256':key,'transformation':'; '.join(trans) or 'byte-identical'})
 if p.suffix=='.json' and ('/results/' in rel or rel in {'POC_RESULTS.json','BENCHMARK_RESULTS.json'}):
  try:
   obj=json.loads(raw)
   def visit(x,ptr=''):
    if isinstance(x,dict):
     for k,v in x.items():
      at=ptr+'/'+k.replace('~','~0').replace('/','~1')
      if k=='status' and isinstance(v,str):statusrows.append({'source_path':rel,'json_pointer':at,'status':v})
      visit(v,at)
    elif isinstance(x,list):
     for i,v in enumerate(x):visit(v,ptr+'/'+str(i))
   visit(obj)
  except ValueError:pass
# Excluded synthetic data: content hashes and size; DuckDB only reads Parquet footer metadata.
import duckdb
con=duckdb.connect(':memory:');con.execute('set threads=1');con.execute("set memory_limit='128MB'")
schemas={};schema_keys={};db_cache={}
for i,p in enumerate(sorted(datafiles)):
 rel=p.relative_to(R).as_posix();raw=p.read_bytes();h=sha(raw);size=len(raw);del raw
 record={'source_path':rel,'bytes':size,'sha256':h,'records':'','schema_id':'','metadata_note':'not exported; synthetic data or runtime fixture'}
 if p.suffix=='.parquet' or p.suffix=='.staging':
  if h not in meta_cache:
   try:
    count=con.execute('select num_rows from parquet_file_metadata(?)',[str(p)]).fetchone()[0]
    desc=con.execute('describe select * from read_parquet(?)',[str(p)]).fetchall();schema=[{'name':x[0],'type':x[1],'nullable':x[2]} for x in desc];sh=sha(json.dumps(schema,sort_keys=True).encode());sid=schema_keys.setdefault(sh,'schema-'+str(len(schema_keys)+1));schemas[sid]=schema;meta_cache[h]=(count,sid,'Parquet footer and schema read only; not a test rerun')
   except Exception as e:meta_cache[h]=('','','metadata unreadable (fixture may be intentionally corrupt): '+type(e).__name__)
  record['records'],record['schema_id'],record['metadata_note']=meta_cache[h]
 elif p.suffix in {'.sqlite','.db'}:
  if h not in db_cache:
   c=None
   try:
    c=sqlite3.connect(p.as_uri()+'?mode=ro&immutable=1',uri=True)
    tables=c.execute("select name,sql from sqlite_master where type='table' and name not like 'sqlite_%'").fetchall();tab=[];ns={}
    for name,sql in tables:
     count=c.execute('select count(*) from "'+name.replace('"','""')+'"').fetchone()[0];ns[name]=count;tab.append({'table':name,'ddl':sql})
    sh=sha(json.dumps(tab,sort_keys=True).encode());sid=schema_keys.setdefault(sh,'schema-'+str(len(schema_keys)+1));schemas[sid]=tab
    db_cache[h]=(json.dumps(ns,sort_keys=True),sid,'read-only immutable SQLite main-file metadata; WAL ignored, counts are main-file snapshot only, not historical latest-WAL counts')
   except Exception as e:db_cache[h]=('','','SQLite main-file metadata unavailable: '+type(e).__name__+'; historical results/schema retained')
   finally:
    if c:c.close()
  record['records'],record['schema_id'],record['metadata_note']=db_cache[h]
 elif p.suffix=='.duckdb':
  record['metadata_note']='database bytes excluded; schema/generator and historical integrity assertions retained'
 datasets.append(record)
 if i%5000==0:print('data inventory',i,'/',len(datafiles),flush=True)
con.close()
# Export-only audit material. No test execution and no source report rewrite.
audit=S/'audit';audit.mkdir()
(audit/'GIT_HISTORY.txt').write_text(clean(git('log','--all','--date=iso-strict','--format=%H %ad %s','--stat'),'generated:git history'))
(audit/'GIT_STATUS.txt').write_text(clean('HEAD '+HEAD+'\nBRANCH '+branch+'\n'+status_before,'generated:git status'))
(audit/'UNCOMMITTED_TRACKED.diff').write_text(clean(git_before,'generated:tracked diff'))
missing=[]
requested=['POC_ROUND2_PLAN.md','POC_ROUND2_REPORT.md','ENVIRONMENT_REPORT_ROUND2.md','PERMISSION_REGISTER.md','QUALITY_GATE_REPORT.md','SECURITY_TEST_REPORT.md','BLOCKERS_ROUND2.md','ARCHITECTURE_REVIEW_ROUND2.md','ADR_PROPOSALS_ROUND2.md','REQUIREMENT_AUDIT_DELTA.md']
for name in requested:
 if not (R/name).is_file():missing.append(name)
dump(audit/'REQUESTED_REPORTS.json',{'present':[n for n in requested if (R/n).is_file()],'missing':missing,'related_real_files':{'ADR_PROPOSALS_ROUND2.md':['ADR_PROPOSALS.md (existing proposal, not round2 substitute)'],'REQUIREMENT_AUDIT_DELTA.md':['AUDIT_V0.10.md','COVERAGE_AUDIT.md','TRACEABILITY_OVERLAY_ROUND2.csv','TRACEABILITY_OVERLAY_M02C.csv']},'note':'No replacement report fabricated; original report dates/scopes retained.'})
csvout(audit/'EXCLUDED_DATA_INVENTORY.csv',['source_path','bytes','sha256','records','schema_id','metadata_note'],datasets)
dump(audit/'EXCLUDED_DATA_SCHEMAS.json',schemas)
csvout(audit/'EXCLUSIONS.csv',['source_path','kind','bytes','source_sha256','reason'],excluded)
csvout(audit/'REDACTIONS.csv',['source_path','rule','replacements','scope'],redactions)
csvout(audit/'EVIDENCE_STATUS_INDEX.csv',['source_path','json_pointer','status'],statusrows)
counts=collections.Counter(x['status'] for x in statusrows)
dump(audit/'EVIDENCE_STATUS_COUNTS.json',{'unit':'raw status fields in original evidence JSON; NOT unique tests or acceptance counts','counts':counts,'warning':'Repeated gates, historical reruns and nested status fields are counted separately; do not interpret as independent test totals.'})
# These are explicitly export-time review classifications, not edits to requirements or acceptance.
pocs=[
 ('POC-01','BLOCKED','PARTIAL_PASS','macOS native REST/WS/reconnect/resources and configured install proven; full cross-platform gate blocked; automatic foreground still unresolved','round2/results/COMPLETION_FULL_POC01_GATE.json;round2/m02c/results/BATCH_SUMMARY.json;round2/m02c/results/TIMED_FOREGROUND_20261127T121755Z.json'),
 ('POC-02','BLOCKED','BLOCKED','No licensed real data credentials or explicit API authorization; no collection performed','BLOCKERS_ROUND2.md'),
 ('POC-03','PARTIAL_PASS','PARTIAL_PASS','1m/10m, independent readers/publisher, immutable versions, software faults and restore pass; 100m/physical power loss not run','round2/results/PROTOCOL_SCALE_20261126T145546Z.json;round2/results/FAULT_COMPLETION_20261126T145607Z.json;round2/m02c/results/STORAGE_EXTENDED.json'),
 ('POC-04','NOT_RUN','PARTIAL_PASS','Round1 browser chart/list smoke only; no new round2 full chart/native multiwindow validation','POC_TEST_REPORT.md;poc/FRONTEND_RESULTS.json'),
 ('POC-05','NOT_RUN','PARTIAL_PASS','Round1 MA golden reference only; no controlled parser or complete formula engine','POC_TEST_REPORT.md;POC_RESULTS.json'),
 ('POC-06','PARTIAL_PASS','PARTIAL_PASS','Synthetic PIT revisions/NULL/joins checked; real dual backtest engines not run','round2/m02c/results/STORAGE_EXTENDED.json;POC_TEST_REPORT.md'),
 ('POC-07','PARTIAL_PASS','PARTIAL_PASS','1800.566s backend, task cancellation/checkpoint/dedup, process pause/restart and soft memory guard;72h/real sleep/external exactly-once not run','round2/m02c/results/SOAK_20261127T001303Z.json;round2/m02c/results/JOBS_CANCEL_RESUME.json'),
 ('POC-08','PARTIAL_PASS','PARTIAL_PASS','Auth/session/Host/Origin/path/file modes and known-token checks pass; same-user untrusted code OS isolation unproven and disabled','round2/m02c/results/SECURITY.json;round2/m02c/results/SESSION_RACE_TEST.json'),
 ('POC-09','PARTIAL_PASS','PARTIAL_PASS','Configured DMG upgrade/rollback/backup tests pass; formal Developer ID notarization skipped by user and previous rejection retained; cross-platform production recovery not run','round2/m02c/results/UPGRADE.json;round2/m02c/results/ACTUAL_BACKUP_RESTORE.json;round2/m02c/results/INSTALL_V3.json')]
pocrows=[dict(zip(['poc_id','round2_review_status','cumulative_review_status','scope_and_limits','evidence'],x)) for x in pocs]
csvout(audit/'POC_STATUS_REVIEW.csv',list(pocrows[0]),pocrows)
# Reproducibility limitations are part of export, not new execution evidence.
(S/'REPRODUCTION.md').write_text('''# 复现说明（导出说明，未在本次执行）
原目录结构位于 project/。先将其复制到新的可写工作目录；不要在唯一证据副本上跑会写入results的脚本。

## 环境
macOS Apple Silicon、CLT，以及记录版本的Python/Node/Rust工具链。依赖目录和系统工具不随包分发；离线有缓存时优先使用缓存，网络下载及系统工具安装需另行授权。
```sh
cd project
python3 -m venv round2/.venv
round2/.venv/bin/python -m pip install --require-hashes -r round2/requirements-python.lock
cd round2
npm ci
cd ..
python3 -B -m unittest discover -s round2 -p 'test_*.py' -v
cd round2/m02c
../.venv/bin/python -B -m unittest -v test_acceptance
```
以上依赖安装会下载，导出任务没有执行它们。锁文件保留真实内容；若当前平台无对应wheel，应报告缺依赖而不绕过锁。

## 源码及路径
部分脚本硬编码旧绝对路径，在导出副本中统一替换为 <PROJECT_ROOT> / <USER_HOME>，这些是脱敏标记，不是可运行路径。先在单独复现副本中逐项替换为新目录，保持审计记录；勿把脱敏导致的基线hash差异判定为原始项目损坏。FILE_MANIFEST.csv同时提供原始和导出hash。
原始63项基线校验器需要原始字节及原始文件布局；脱敏包不是字节完全相同的基线备份。本轮已有BASELINE_VERIFY/FINAL_QUALITY证据保留，本次未重跑。

## 本轮实际脚本入口（需要重建应用及建立独立合成目录，按顺序选择执行）
```sh
round2/.venv/bin/python -B round2/storage_test.py
round2/.venv/bin/python -B round2/protocol_scale_test.py
round2/.venv/bin/python -B round2/native_completion_test.py
round2/.venv/bin/python -B round2/m02c/build_local.py
round2/.venv/bin/python -B round2/m02c/storage_extended.py
round2/.venv/bin/python -B round2/m02c/session_race_test.py
round2/.venv/bin/python -B round2/m02c/soak.py 1800
round2/.venv/bin/python -B round2/m02c/timed_foreground_test.py
```
构建先用现有TypeScript/Vite生成dist，再用Cargo/Tauri构建；Cargo.lock及tauri.conf.json保留。build_local.py默认离线、2编译任务，完整命令可见原脚本及BUILD记录。安装/升级脚本依赖既有多版本DMG；该包排除了DMG，不能直接重跑这部分，必须先按原版本源码和配置分别重建。历史Git对象未包含，单靠当前源码无法还原全部旧版本；提交号见审计索引，完整历史需项目方提供。资源coalition为macOS测试接口，Windows/Linux须另行适配及实测，历史Linux局部参考证据不能冒充第二轮Linux验证。
real_backup_validation.py依赖历史soak备份；该数据未包含，必须先在独立目录重建合成数据和备份，不能把新生成结果当旧证据。
计时脚本需要人工操作原生窗口；52ms是click处理器到新连接首条有序WS消息，不含OS点击派发延迟，也不是窗口focus恢复时间。

## 合成数据
- storage_test.py: range(n)，id及100+i%100；先1,000,000后10,000,000；无随机数，seed不适用。
- publication.py/protocol_scale_test.py: range(n)，value=id*2；同上两种规模；无随机数，seed不适用。
- m02c/storage_extended.py: 1m/10m分钟行 + 10,000发行人×2财务修订=20,000行；确定性公式、PIT及每20个NULL；无随机数。
- m02c/mixed_store.py: 每版本20,000分钟行、1,000发行人×2=2,000财务行，收入包含版本v；无随机数。
现存每个排除数据文件的字节数/SHA256、Parquet记录数/模式见audit/EXCLUDED_DATA_INVENTORY.csv及SCHEMAS。模式读取失败如实保留，可能是故障夹具。临时目录已被历史测试清理的百万/千万数据无法补录原始单文件hash，已有测试JSON中的目录总大小、manifest/hash与生成公式是现存证据，不重新生成补齐。UUID、随机会话不是数据生成seed，凭证不导出。没有保存的随机seed不得推断。
''')
# Export script itself is audit tooling, not prototype source or test result.
export_tool=Path(__file__).read_text();(audit/'EXPORT_TOOL.py').write_text(clean(export_tool,'generated:export tool'))
csvout(audit/'REDACTIONS.csv',['source_path','rule','replacements','scope'],redactions)
# Verification script validates SHA256SUMS without imports from the project.
(S/'VERIFY_EXPORT.py').write_text('''from pathlib import Path
import hashlib,sys
root=Path(__file__).resolve().parent
bad=[];count=0
for line in (root/'SHA256SUMS.txt').read_text().splitlines():
 digest,name=line.split('  ',1);p=root/name
 if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=digest:bad.append(name)
 count+=1
print({'checked':count,'mismatches':bad})
sys.exit(bool(bad))
''')
summary=f'''# PFRT M0.2 第二轮技术评审导出索引

这是既有证据的脱敏导出包，不是新技术报告或新增测试。导出UTC时间：{STAMP}；项目目录名pfrt_v0.20，需求V0.10基线，验证阶段M0.2-A/B及M0.2-C补测；应用历史版本0.0.0～0.0.3。Git分支`{branch}`，HEAD `{HEAD}`。包含未提交的实际工作区源码和计时证据；不能将HEAD当作全部导出文件版本。详见GIT_STATUS、UNCOMMITTED_TRACKED.diff和双hash清单。

## 环境与阅读顺序
实际目标机：Apple M5/10核/16GB统一内存，macOS26.6.2 arm64，CLT；Python3.9.6、Node26.4.0、Git2.50.1，后续项目级Rust/Cargo1.100.0及Tauri CLI2.12.6。具体事实与安装前后差异以ENVIRONMENT_REPORT_ROUND2及ENVIRONMENT/DEPENDENCY证据为准。本次仅导出，没有重测硬件或重新执行性能测试。
1. 先读本索引、audit/POC_STATUS_REVIEW.csv及REPRODUCTION.md。
2. 阅读project/M02C_REPORT.md、M02C_CAUSE_ANALYSIS.md和QUALITY_GATE_M02C.md；再读POC_ROUND2_REPORT、ARCHITECTURE_REVIEW_ROUND2及第一轮报告。旧报告可能描述当时缺口；不能当作后续补测的当前状态。
3. 查看两级results目录中的完整JSON、日志与失败尝试，按追踪CSV关联REQ/TASK/TC/AC。project/根目录及poc/的第一轮证据仅作历史上下文；不是第二轮跨平台执行证明。

## 完成与未完成
工程治理/依赖锁、目标Mac原生Tauri REST/WS、认证拒绝、原生重连、WebKit资源归属、提交故障矩阵、百万/千万、并行采集/研究、多版本/备份恢复、配置式安装升级和30分钟后台实测均有局部通过证据。
完整跨平台及M0.2-C门禁仍BLOCKED（历史退出2）；没有重新判定为全通过。Windows/Linux本轮未执行；POC-02没有合法凭证/明确授权；1亿行、72小时、真实机器睡眠/断电未执行；未完成不可信代码OS隔离、全量公式/回测引擎/图表产品验证。正式Developer ID签名/公证由用户决定跳过，历史Gatekeeper拒绝保留。
前台补测：MANUAL_FOREGROUND旧记录验证手动激活和同客户端后台重启恢复，未计点击起点；TIMED_FOREGROUND_20261127T120621Z因300秒未点击BLOCKED；TIMED_FOREGROUND_20261127T121755Z为按钮点击到新WS消息52ms，20.156秒前台观察通过，focus_recovery=NOT_OBSERVED。该次启动active=true只证明一次观测，不清除此前自动激活阻塞，也不证明focus到恢复15秒指标。上述新计时证据晚于总报告，未改写总报告/验收状态。
历史早停0/128.9/609.7/1450/39.7/1285.3秒尝试全部保留；30分钟仅最后一次1800.566秒独立运行，不拼接。手动关窗曾由用户确认，不作为崩溃事实。旧签名/备份夹具/认证竞态失败保留，即使后续修复通过。

## POC-01～09统计口径
完整状态、证据及边界逐项见audit/POC_STATUS_REVIEW.csv；这是导出时评审归类，不是原始验收状态更新。按“本轮实际范围”九项互斥统计：PASS=0、PARTIAL_PASS=5（03/06/07/08/09）、FAIL=0、BLOCKED=2（01全平台/02授权）、NOT_RUN=2（04/05）。FAIL=0仅限这九项汇总分类，不代表没有失败用例；完整历史失败见results与EVIDENCE_STATUS_INDEX。
POC-04/05第二轮NOT_RUN，累计仅第一轮局部证据PARTIAL_PASS；POC-06本轮PIT局部测试不能代表回测引擎。原始JSON status字段另逐条列于EVIDENCE_STATUS_INDEX和COUNTS，重复门禁/重跑/嵌套字段不去重，不能作为独立测试通过率。

## 报告缺失及真实名称
要求的报告中缺失：{', '.join(missing)}。
ADR_PROPOSALS.md确实存在，按其真实名称保留，不冒充ADR_PROPOSALS_ROUND2.md；REQUIREMENT_AUDIT_DELTA.md未生成，保留既有审计和追踪覆盖层供核对。其他必需报告及BENCHMARK_ROUND2.json、TRACEABILITY_OVERLAY_ROUND2.csv均包含；M02C增量报告/指标/权限/追踪文件也包含。未创建虚假替代报告。pyproject.toml若原项目没有则不补造，Python实际清单/锁位于round2/requirements-*.lock及poc/requirements.txt。

## 文件映射、排除及脱敏
project/保持原相对目录。FILE_MANIFEST.csv映射每个源文件及原始/导出字节数、SHA256与变换；完全重复日志只留一份完整副本，所有原路径均映射至其canonical副本；原始.gz关键日志解压扫描后重新gzip，无删截关键内容。audit/EXCLUSIONS.csv记录目录级和文件级排除，EXCLUDED_DATA_INVENTORY逐文件记录数据hash/大小/现存记录数/模式。未修改或删除源项目任何文件。
排除环境、node_modules、Rust target、dist/build、.git、缓存、安装app/DMG、全部合成数据/数据库/压力副本、运行凭证及临时锁。必要runtime JSON工作进度和窗口生命周期JSONL作为证据保留。安装包hash及检查结果在原始JSON保留，但二进制不包含。依赖锁与所有原型源代码、capabilities/生成权限模式、图标和构建脚本保留。
仅导出副本替换本机项目绝对路径为<PROJECT_ROOT>、用户目录为<USER_HOME>、系统临时路径为<SYSTEM_TMP_PATH>，凭证值/API Token/头部与邮件地址按规则移除；原路径映射使用项目相对路径。audit/REDACTIONS.csv逐文件记录规则和次数，不保存敏感原文。部分硬编码路径因此需要在独立复现副本中调整。自动规则不能证明任意个人信息均不存在；仅纳入项目需求/合成验证资料，未读取个人目录或真实金融数据。扫描范围及复核结果见audit/EXPORT_SECURITY_CHECK.json。

## Git与复现限制
GIT_HISTORY.txt包含实际全部本地提交号/日期/主题/文件变更摘要，无Git对象或作者邮件；不提交本次导出。工作区未提交的计时代码和证据已纳入，不隐藏差异。旧版本完整Git树不在包内；重现历史安装升级需要原始对应提交/媒体，不可能仅靠当前源码无损复现全部旧版本。安装和性能脚本的真实入口见REPRODUCTION.md；本次未运行这些命令，未生成新测试结果。原始数据已清理的哈希/随机seed不补造。

## 完整性
SQLite排除清单的记录数来自只读immutable主文件元数据（忽略WAL），不冒充历史完整提交视图；Parquet记录数来自文件元数据。\nSHA256SUMS.txt覆盖包内除它本身以外的所有文件；FILE_MANIFEST.csv涵盖项目源映射与生成的导出审计材料，不对自身或SHA文件递归计算。执行`python3 VERIFY_EXPORT.py`核对；外层导出验收JSON记录zip testzip、真实解压及再次hash核对。本包不上传外部网站，不冻结架构、不开始业务开发。
'''
(S/'EXPORT_SUMMARY.md').write_text(summary)
for q in (S/'project').rglob('*.json'):
 try:json.loads((R/q.relative_to(S/'project')).read_text())
 except (ValueError,UnicodeError):continue
 json.loads(q.read_text())
# Security rescan every exported text, including decompressed full logs; block known secrets/provider tokens/private paths.
findings=[];scanned=0
for p in S.rglob('*'):
 if not p.is_file() or p.suffix in {'.png','.icns','.ico'}:continue
 b=p.read_bytes()
 if p.suffix=='.gz':b=gzip.decompress(b)
 t=b.decode('utf-8',errors='replace');scanned+=1
 # Audit export script contains regex definitions, not real matched values.
 for v in secrets:
  if v in t:findings.append({'file':str(p.relative_to(S)),'rule':'known synthetic session'})
 if str(R) in t or '<USER_HOME>' in t:findings.append({'file':str(p.relative_to(S)),'rule':'local sensitive path'})
 for label,pattern,repl in rules[:2]:
  if pattern.search(t):findings.append({'file':str(p.relative_to(S)),'rule':label})
 # Non-placeholder Bearer literal only, never expose values in findings.
 for m in rules[2][1].finditer(t):findings.append({'file':str(p.relative_to(S)),'rule':'unredacted bearer literal'})
security={'scope':'all exported text and decompressed gzip logs; known synthetic runtime tokens; path/provider/private-key/header credential patterns','scanned_files':scanned,'findings':findings,'runtime_credential_files':'excluded before copy','redaction_operations':len(redactions),'source_files_modified':False,'network_used':False,'tests_rerun':False,'note':'No comprehensive DLP/person-name guarantee; corpus is requirements and synthetic PoC records.'}
dump(audit/'EXPORT_SECURITY_CHECK.json',security)
if findings:raise RuntimeError('export security findings: '+json.dumps(findings))
# Verify original source bytes remain unchanged, including source reports/evidence copied above.
changed=[rel for rel,h in snap.items() if not (R/rel).is_file() or sha((R/rel).read_bytes())!=h]
if git('diff','--binary','HEAD')!=git_before:changed.append('tracked working-tree diff changed during export')
dump(audit/'SOURCE_PRESERVATION.json',{'checked_original_files':len(snap),'changed_or_missing':changed,'tracked_diff_unchanged':not bool(changed),'baseline_requirement':'Original bytes read-only; no tests executed, no git mutation','export_time_utc':STAMP})
if changed:raise RuntimeError('source changed during export')
# Generated audit entries have no original source; manifests deliberately avoid recursive self hashes.
for p in sorted(S.rglob('*')):
 if p.is_file() and not str(p.relative_to(S)).startswith('project/'):
  b=p.read_bytes();rows.append({'source_path':'GENERATED_FOR_EXPORT','export_path':str(p.relative_to(S)),'category':'export audit/index, not original test evidence','original_bytes':'','original_sha256':'','export_bytes':len(b),'export_sha256':sha(b),'transformation':'new export documentation/derived metadata only'})
csvout(S/'FILE_MANIFEST.csv',['source_path','export_path','category','original_bytes','original_sha256','export_bytes','export_sha256','transformation'],rows)
files=sorted(p for p in S.rglob('*') if p.is_file())
(S/'SHA256SUMS.txt').write_text(''.join(sha(p.read_bytes())+'  '+p.relative_to(S).as_posix()+'\n' for p in files))
# Standalone integrity verification and full real extraction, without touching original files.
subprocess.run([sys.executable,str(S/'VERIFY_EXPORT.py')],check=True)
Z=OUT/'PFRT_ROUND2_REVIEW.zip'
with zipfile.ZipFile(Z,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
 for p in sorted(S.rglob('*')):
  if p.is_file():z.write(p,(Path(S.name)/p.relative_to(S)).as_posix())
with zipfile.ZipFile(Z) as z:
 bad=z.testzip()
 if bad:raise RuntimeError('zip CRC failure '+bad)
 extract=OUT/'extraction_check';z.extractall(extract);entries=len(z.infolist())
subprocess.run([sys.executable,str(extract/S.name/'VERIFY_EXPORT.py')],check=True)
# Delete only export-created verification copy, never a source file.
shutil.rmtree(extract)
validation={'archive':str(Z),'archive_bytes':Z.stat().st_size,'archive_sha256':sha(Z.read_bytes()),'archive_file_count':entries,'original_source_mappings':len(snap),'data_files_excluded_with_hash':len(datasets),'data_bytes_excluded':sum(d['bytes'] for d in datasets),'excluded_directory_entries':sum(x['kind']=='directory' for x in excluded),'uncompressed_payload_bytes':sum(p.stat().st_size for p in S.rglob('*') if p.is_file()),'zip_crc_check':'PASS','real_extraction_and_sha256_check':'PASS','security_findings':0,'source_preservation':'PASS','head':HEAD,'branch':branch,'requested_reports_missing':missing,'single_archive_under_10MB':Z.stat().st_size<10_000_000,'network_used':False,'git_commits_created':False}
dump(OUT/'EXPORT_VALIDATION.json',validation)
print(json.dumps(validation,ensure_ascii=False,indent=2),flush=True)
