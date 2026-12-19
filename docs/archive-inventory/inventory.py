from pathlib import Path
import subprocess,json,hashlib,csv,os,collections,re,functools
R=Path('/Users/zwd/work/project/qc/qc技术验证/pfrt_v0.30');OUT=Path('/private/tmp/quantstudio-inventory');roots=[R.parent/'pfrt_v0.10',R.parent/'pfrt_v0.20',R]
@functools.lru_cache(maxsize=None)
def git(*a,cwd=R):return subprocess.check_output(['git',*a],cwd=cwd)
def tree(ref):
 out={}
 for row in git('ls-tree','-rlz',ref).split(b'\0'):
  if row:
   meta,p=row.split(b'\t',1);mode,typ,sha,size=meta.split();out[p.decode()]=(sha.decode(),int(size))
 return out
refs=git('for-each-ref','--format=%(refname)','refs/remotes/origin').decode().splitlines();remote={};remote_paths={}
for ref in refs:
 for p,(sha,size) in tree(ref).items():remote.setdefault(sha,[]).append(ref);remote_paths.setdefault(p,set()).add(sha)
commits=git('rev-list','--reverse','HEAD','--not','--remotes').decode().splitlines();rows=[];safe={};risks=[];excluded=collections.Counter();statuses={}
patterns=[('PRIVATE_KEY',rb'-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----'),('TOKEN_PATTERN',rb'(?:ghp_[A-Za-z0-9]{30,}|sk-proj-[A-Za-z0-9_-]{30,}|AKIA[0-9A-Z]{16})'),('AUTH_VALUE',rb'(?i)(?:bearer[ :]+|authorization["\s:=]+)[A-Za-z0-9_-]{25,}'),('CREDENTIAL_ASSIGNMENT',rb'(?i)(?:api_key|access_token|password|secret|session_token)["\s]*[:=]["\s]*[A-Za-z0-9_+/=-]{24,}')]
def category(p):
 q=p.lower()
 if any(x in q for x in ['/ui/','/src/main.tsx','/src/app','/src/style','.png','.jpg','.svg']) or q.startswith('apps/web/'):return 'B_UI'
 if q.startswith(('round','poc/','scripts/','fixtures/','backend/tests/','docs/quality/','financial_golden')):return 'A_VALIDATION'
 return 'C_DESIGN_ENGINEERING'
def record(repo,path,data,sha,status,origin):
 known=sha in remote;kind=category(path);reasons=[]
 for name,pattern in patterns:
  if re.search(pattern,data):reasons.append(name)
 if len(data)>5*1024*1024:reasons.append('LARGE_OVER_5M')
 if Path(path).suffix.lower() in ['.sqlite','.db','.parquet','.dmg','.tiff','.tar','.gz','.zip','.key','.pem','.p12']:reasons.append('BINARY_DATA_OR_ARCHIVE_REQUIRES_REVIEW')
 row=dict(repository=str(repo),path=path,origin=origin,blob=sha,bytes=len(data),category=kind,remote='ALREADY_REMOTE' if known else 'LOCAL_ONLY',status=status,risk=';'.join(reasons))
 rows.append(row)
 if reasons:risks.append({k:row[k] for k in ['repository','path','origin','risk']})
 if not known and not reasons:safe.setdefault(sha,dict(row,data=data))
for commit in commits:
 for path,(sha,size) in tree(commit).items():
  if sha in remote:continue
  record(R,path,git('cat-file','blob',sha),sha,'COMMITTED_LOCAL',commit)
prune={'.git','node_modules','.venv','__pycache__','target','.cargo','.rustup','.npm','.cache','.m101','.m1','.m12','.agents','.codex','.aws'}
for root in roots:
 if not root.exists():continue
 try:statuses[str(root)]=git('status','--porcelain=v1',cwd=root).decode()
 except subprocess.CalledProcessError:statuses[str(root)]='NO_GIT'
 tracked=set(git('ls-files','-z',cwd=root).decode().split('\0')) if statuses[str(root)]!='NO_GIT' else set()
 for folder,dirs,files in os.walk(root):
  for d in list(dirs):
   if d in prune or d.startswith('.venv'):dirs.remove(d);excluded[str(root.relative_to(R.parent))+'/'+str((Path(folder)/d).relative_to(root))]+=1
  for name in files:
   p=Path(folder)/name;rel=str(p.relative_to(root))
   if p.is_symlink():continue
   if root==R and rel in tracked:continue
   if name=='.DS_Store':continue
   # Do not inspect contents of private data or runtime containers.
   if p.suffix.lower() in ['.sqlite','.db','.parquet','.key','.pem','.p12'] or 'runtime/' in rel or name.startswith('.env'):
    rows.append(dict(repository=str(root),path=rel,origin='filesystem',blob='',bytes=p.stat().st_size,category='EXCLUDED',remote='NOT_CONTENT_INSPECTED',status='RETAIN_LOCAL',risk='PRIVATE_OR_RUNTIME_DATA'));continue
   if p.stat().st_size>5*1024*1024:
    rows.append(dict(repository=str(root),path=rel,origin='filesystem',blob='',bytes=p.stat().st_size,category='EXCLUDED',remote='NOT_CONTENT_INSPECTED',status='RETAIN_LOCAL',risk='LARGE_NOT_CONTENT_INSPECTED'));continue
   data=p.read_bytes();sha=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest();record(root,rel,data,sha,'TRACKED' if rel in tracked else 'UNTRACKED_OR_IGNORED','filesystem')
with (OUT/'INVENTORY.csv').open('w') as f:
 w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
(OUT/'RISK_REGISTER.json').write_text(json.dumps(risks,indent=2));(OUT/'STATE.json').write_text(json.dumps(dict(commits=commits,remote_refs=refs,statuses=statuses,pruned=dict(excluded),rows=len(rows),safe_unique=len(safe),risks=len(risks),counts=dict(collections.Counter((r['category']+'/'+r['remote']) for r in rows))),indent=2))
# Staging only approved non-sensitive content in a private scratch directory; no Git mutation yet.
for sha,item in safe.items():
 dest=OUT/'candidates'/item['category']/item['origin'][:12]/item['path'];dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(item['data']);item.pop('data');item['candidate']=str(dest)
(OUT/'CANDIDATES.json').write_text(json.dumps(list(safe.values()),indent=2));print((OUT/'STATE.json').read_text())
