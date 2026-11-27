from pathlib import Path
import json
R=Path(__file__).resolve().parents[1]
def put(p,s):
 t=R/p;t.parent.mkdir(parents=True,exist_ok=True);t.write_text(s)
put('PLAN.md','''# M0.3 首批范围与验收
授权：本轮用户任务；仅技术验证，不冻结总体架构。
A：供应商接口、许可阻断、合成带版本/PIT夹具；真实五类金融数据无凭证保持 BLOCKED。
B：Lightweight Charts 5 + TanStack Table 8 候选，万行30字段，1Hz更新、排序筛选、K线指标、标签分屏恢复；浏览器与原生证据分别登记。
C：受限AST解释器及九类指标，黄金值、缺失、参数、除零、前缀因果一致性。
D：本批只准备契约，不把算例当回测。
依赖：既有Python/React/TS/Tauri链路；仅项目目录与公开文档及软件包，无账户数据、凭证或供应商抓取。
验收：真实运行日志；缺少原生/跨平台/PIT授权证据时整体门禁 BLOCKED，禁止产品交付。
''')
put('core/indicators.py', '''"""M0.3 semantics v0.1; causal list interpreter, never executes user code."""
import ast, math

def window(x,n,fn):
    if type(n) is not int or n<=0 or n>100000: raise ValueError('invalid period')
    return [None if i+1<n or any(v is None for v in x[i+1-n:i+1]) else fn(x[i+1-n:i+1]) for i in range(len(x))]
def ema(x,n):
    if type(n) is not int or n<=0: raise ValueError('invalid period')
    out=[]; prev=None
    for v in x:
        prev=None if v is None else v if prev is None else (2*v+(n-1)*prev)/(n+1)
        out.append(prev)
    return out

def calc(name,x,n=14):
    if name=='EMA': return ema(x,n)
    if name=='REF':
        if type(n) is not int or n<0 or n>100000: raise ValueError('invalid lag')
        return [None if i<n else x[i-n] for i in range(len(x))]
    funcs={'MA':lambda a:sum(a)/len(a),'SUM':sum,'HHV':max,'LLV':min}
    if name in funcs:return window(x,n,funcs[name])
    if name=='MACD':
        d=[None if a is None or b is None else a-b for a,b in zip(ema(x,12),ema(x,26))];s=ema(d,9)
        return {'DIF':d,'DEA':s,'HIST':[None if a is None else 2*(a-b) for a,b in zip(d,s)]}
    if name=='RSI':
        diff=[None]+[None if a is None or b is None else a-b for a,b in zip(x[1:],x)]
        gain=window(diff,n,lambda a:sum(max(v,0) for v in a)/n);loss=window(diff,n,lambda a:sum(max(-v,0) for v in a)/n)
        return [None if a is None or a+b==0 else 100*a/(a+b) for a,b in zip(gain,loss)]
    if name=='BOLL':
        mid=calc('MA',x,n);sd=window(x,n,lambda a:(sum((v-sum(a)/n)**2 for v in a)/n)**.5)
        return {'MID':mid,'UPPER':[None if a is None else a+2*b for a,b in zip(mid,sd)],'LOWER':[None if a is None else a-2*b for a,b in zip(mid,sd)]}
    raise ValueError('unsupported function')

def evaluate(text,fields):
    if len(text)>4096:raise ValueError('formula too long')
    tree=ast.parse(text,mode='eval');nodes=list(ast.walk(tree))
    if len(nodes)>256:raise ValueError('formula too complex')
    size=len(next(iter(fields.values())))
    if any(len(x)!=size for x in fields.values()):raise ValueError('length mismatch')
    if any(v is not None and (type(v) not in (int,float) or not math.isfinite(v)) for x in fields.values() for v in x):raise ValueError('invalid input')
    def run(t):
        if isinstance(t,ast.Name) and t.id in fields:return fields[t.id]
        if isinstance(t,ast.Call) and isinstance(t.func,ast.Name) and not t.keywords and len(t.args)==2:
            n=t.args[1]
            if not isinstance(n,ast.Constant) or type(n.value) is not int:raise ValueError('literal integer required')
            if t.func.id not in {'MA','EMA','REF','SUM','HHV','LLV'}:raise ValueError('unsupported formula function')
            return calc(t.func.id,run(t.args[0]),n.value)
        if isinstance(t,ast.BinOp) and type(t.op) in (ast.Add,ast.Sub,ast.Mult,ast.Div):
            a,b=run(t.left),run(t.right)
            def op(x,y):
                if x is None or y is None or isinstance(t.op,ast.Div) and y==0:return None
                if isinstance(t.op,ast.Add):return x+y
                if isinstance(t.op,ast.Sub):return x-y
                if isinstance(t.op,ast.Mult):return x*y
                return x/y
            return [op(x,y) for x,y in zip(a,b)]
        raise ValueError('unsupported syntax')
    return run(tree.body)
''')
put('core/providers.py','''from typing import Protocol
from dataclasses import dataclass
@dataclass(frozen=True)
class Request:
    dataset: str
    as_of: str
    manifest: str
    license_id: str
class Provider(Protocol):
    def fetch(self, request: Request) -> list[dict]: ...
class BlockedProvider:
    def fetch(self, request):
        raise PermissionError('BLOCKED: verified license and explicit API authorization required')
def pit(rows,as_of):
    eligible=[r for r in rows if r['available_at'] is not None and r['available_at']<=as_of]
    return max(eligible,key=lambda r:(r['available_at'],r['revision'])) if eligible else None
''')
put('core/hashing.py','''import hashlib
def sha256_file(path):
    digest=hashlib.sha256()
    with open(path,'rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):digest.update(block)
    return digest.hexdigest()
''')
put('core/test_core.py','''import unittest, tempfile, hashlib
from pathlib import Path
from indicators import calc,evaluate
from providers import BlockedProvider,pit
from hashing import sha256_file
class Golden(unittest.TestCase):
 def test_windows(self):
  for name,want in [('MA',[None,1.5,2.5,3.5]),('SUM',[None,3,5,7]),('HHV',[None,2,3,4]),('LLV',[None,1,2,3]),('REF',[None,None,1,2])]:self.assertEqual(calc(name,[1,2,3,4],2),want)
 def test_ema(self):self.assertEqual(calc('EMA',[1,2,3],3),[1,1.5,2.25])
 def test_boll(self):self.assertEqual(calc('BOLL',[1,3],2),{'MID':[None,2.0],'UPPER':[None,4.0],'LOWER':[None,0.0]})
 def test_rsi(self):self.assertEqual(calc('RSI',[1,2,1,2],2),[None,None,50,50])
 def test_macd(self):
  m=calc('MACD',[1,2]);self.assertAlmostEqual(m['DIF'][1],2/13-2/27);self.assertAlmostEqual(m['HIST'][1],1.6*(2/13-2/27))
 def test_missing(self):
  self.assertEqual(calc('MA',[1,None,3,4],2),[None,None,None,3.5]);self.assertEqual(calc('EMA',[1,None,3],2),[1,None,3])
 def test_flat_rsi(self):self.assertEqual(calc('RSI',[1,1,1],2),[None,None,None])
 def test_invalid(self):
  for n in [0,-1,1.5,True]:
   with self.assertRaises(ValueError):calc('MA',[1],n)
 def test_parser(self):self.assertEqual(evaluate('MA(C, 2)+REF(C, 1)',{'C':[1,2,3]}),[None,2.5,4.5])
 def test_zero(self):self.assertEqual(evaluate('C/Z',{'C':[1,2],'Z':[0,None]}),[None,None])
 def test_reject(self):
  for s in ["__import__('os').system('id')",'C[0]','REF(C,-1)','MA(C,True)','open(C,2)','[x for x in C]']:
   with self.assertRaises(ValueError):evaluate(s,{'C':[1,2]})
 def test_prefix(self):
  x=[1,2,None,4,5,3,8]*5
  for name in ['MA','EMA','REF','SUM','HHV','LLV','MACD','RSI','BOLL']:
   full=calc(name,x,3)
   for i in range(1,len(x)+1):
    prefix=calc(name,x[:i],3)
    if isinstance(full,dict):self.assertEqual(prefix,{k:v[:i] for k,v in full.items()})
    else:self.assertEqual(prefix,full[:i])
 def test_permission(self):
  with self.assertRaises(PermissionError):BlockedProvider().fetch(None)
 def test_pit(self):
  rows=[{'available_at':'2020-01-01','revision':1},{'available_at':'2020-03-01','revision':2},{'available_at':None,'revision':3}]
  self.assertIsNone(pit(rows,'2019'));self.assertEqual(pit(rows,'2020-02-01')['revision'],1)
 def test_chunk_hash(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'large';p.write_bytes(b'x'*3000000);self.assertEqual(sha256_file(p),hashlib.sha256(b'x'*3000000).hexdigest())
if __name__=='__main__':unittest.main(verbosity=2)
''')
