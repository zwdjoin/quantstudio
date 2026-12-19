"""PFRT indicator semantics m04.2. Stateful, bounded, causal."""
import ast, math
from collections import deque
VERSION='m04.2'
MAX_PERIOD=100000
MAX_ROWS=1000000
NAMES={'MA','EMA','REF','SUM','HHV','LLV','MACD','RSI','BOLL'}
# These functions can read values from after the current bar in common formula
# languages. Keep them separate from the supported function set so callers get
# an explicit leakage diagnostic instead of a generic unsupported-syntax error.
FUTURE_FUNCTIONS={'BACKSET','FILTERX','PEAK','PEAKBARS','REFX','TROUGH','TROUGHBARS','ZIG'}
def period(name,n):
 if name not in NAMES:raise ValueError('UNSUPPORTED_FUNCTION')
 if type(n) is not int or not (0 if name=='REF' else 1)<=n<=MAX_PERIOD:raise ValueError('INVALID_PERIOD')
def scalar(v):
 if v is not None:
  if type(v) not in (int,float):raise ValueError('NONFINITE_OR_INVALID_INPUT')
  try:ok=math.isfinite(v)
  except OverflowError:raise ValueError('NONFINITE_OR_INVALID_INPUT')
  if not ok:raise ValueError('NONFINITE_OR_INVALID_INPUT')
 return v
def finite(v):
 if v is not None and not math.isfinite(v):raise ValueError('NUMERIC_OVERFLOW')
 return v
def series(x):
 if type(x) not in (list,tuple) or len(x)>MAX_ROWS:raise ValueError('INVALID_SERIES_OR_RESOURCE_LIMIT')
 for v in x:scalar(v)
 return x
class Rolling:
 def __init__(self,n):self.n=n;self.q=deque();self.total=0.;self.missing=0;self.hi=deque();self.lo=deque();self.i=0
 def push(self,v):
  i=self.i;self.i+=1
  if len(self.q)==self.n:
   old=self.q.popleft()
   if old is None:self.missing-=1
   else:self.total=finite(self.total-old)
  self.q.append(v)
  if v is None:self.missing+=1
  else:
   self.total=finite(self.total+v)
   while self.hi and self.hi[-1][1]<=v:self.hi.pop()
   while self.lo and self.lo[-1][1]>=v:self.lo.pop()
   self.hi.append((i,v));self.lo.append((i,v))
  while self.hi and self.hi[0][0]<=i-self.n:self.hi.popleft()
  while self.lo and self.lo[0][0]<=i-self.n:self.lo.popleft()
  return len(self.q)==self.n and self.missing==0
class Stream:
 def __init__(self,name,n=14,revision='initial'):
  period(name,n);self.name=name;self.n=n;self.revision=revision;self.valid=True;self.count=0;self.r=Rolling(max(1,n));self.lag=deque(maxlen=n+1);self.prev=None;self.eg=None;self.el=None
  if name=='MACD':self.fast=Stream('EMA',12);self.slow=Stream('EMA',26);self.signal=Stream('EMA',9)
  if name=='RSI':self.gain=Rolling(n);self.loss=Rolling(n)
 def invalidate(self,revision):self.valid=False;self.revision=revision
 def update(self,v):
  if not self.valid:raise ValueError('STALE_STATE_REBUILD_REQUIRED')
  scalar(v)
  if self.count>=MAX_ROWS:raise ValueError('RESOURCE_LIMIT')
  self.count+=1;name=self.name
  try:
   if name=='EMA':
    self.prev=finite(None if v is None else v if self.prev is None else v*(2/(self.n+1))+self.prev*((self.n-1)/(self.n+1)))
    return self.prev
   if name=='REF':self.lag.append(v);return self.lag[0] if len(self.lag)==self.n+1 else None
   if name=='MACD':
    a=self.fast.update(v);b=self.slow.update(v);d=finite(a-b) if a is not None and b is not None else None;s=self.signal.update(d)
    return {'DIF':d,'DEA':s,'HIST':finite(2*(d-s)) if d is not None else None}
   if name=='RSI':
    d=finite(v-self.prev) if v is not None and self.prev is not None else None;self.prev=v
    ready=self.gain.push(None if d is None else max(d,0));self.loss.push(None if d is None else max(-d,0))
    a=self.gain.total;b=self.loss.total;den=finite(a+b) if ready else 0
    return finite(100*(a/den)) if ready and den else None
   ready=self.r.push(v)
   if name=='BOLL':
    if not ready:return dict(MID=None,UPPER=None,LOWER=None)
    mean=finite(self.r.total/self.n)
    # mean once per window; stable population standard deviation, no E[x²]-E[x]² cancellation.
    sd=finite(math.sqrt(math.fsum((x-mean)**2 for x in self.r.q)/self.n))
    return dict(MID=mean,UPPER=finite(mean+2*sd),LOWER=finite(mean-2*sd))
   if not ready:return None
   return {'MA':lambda:finite(self.r.total/self.n),'SUM':lambda:self.r.total,'HHV':lambda:self.r.hi[0][1],'LLV':lambda:self.r.lo[0][1]}[name]()
  except (OverflowError,ArithmeticError):self.valid=False;raise ValueError('NUMERIC_OVERFLOW')
  except ValueError:self.valid=False;raise

def calc(name,x,n=14):
 period(name,n);series(x);s=Stream(name,n);values=[s.update(v) for v in x]
 if name in ('MACD','BOLL'):
  keys=('DIF','DEA','HIST') if name=='MACD' else ('MID','UPPER','LOWER')
  return {k:[v[k] for v in values] for k in keys}
 return values

def evaluate(text,fields):
 if type(text) is not str or len(text)>4096 or not fields:raise ValueError('INVALID_FORMULA')
 for x in fields.values():series(x)
 size=len(next(iter(fields.values())))
 if any(len(x)!=size for x in fields.values()):raise ValueError('LENGTH_MISMATCH')
 try:tree=ast.parse(text,mode='eval')
 except (SyntaxError,RecursionError):raise ValueError('INVALID_SYNTAX')
 nodes=list(ast.walk(tree))
 if len(nodes)>256 or size*len(nodes)>20000000:raise ValueError('RESOURCE_LIMIT')
 future=sorted({node.func.id.upper() for node in nodes
                if isinstance(node,ast.Call) and isinstance(node.func,ast.Name)
                and node.func.id.upper() in FUTURE_FUNCTIONS})
 if future:raise ValueError('FUTURE_FUNCTION_DETECTED:'+','.join(future))
 def run(t):
  if isinstance(t,ast.Name) and t.id in fields:return list(fields[t.id])
  if isinstance(t,ast.Call) and isinstance(t.func,ast.Name) and not t.keywords and len(t.args)==2:
   n=t.args[1]
   if not isinstance(n,ast.Constant) or type(n.value) is not int:raise ValueError('LITERAL_INTEGER_REQUIRED')
   if t.func.id not in NAMES-{'MACD','BOLL'}:raise ValueError('UNSUPPORTED_FORMULA_OUTPUT')
   return calc(t.func.id,run(t.args[0]),n.value)
  if isinstance(t,ast.BinOp) and type(t.op) in (ast.Add,ast.Sub,ast.Mult,ast.Div):
   a,b=run(t.left),run(t.right);out=[]
   for x,y in zip(a,b):
    if x is None or y is None or isinstance(t.op,ast.Div) and y==0:out.append(None);continue
    try:v=x+y if isinstance(t.op,ast.Add) else x-y if isinstance(t.op,ast.Sub) else x*y if isinstance(t.op,ast.Mult) else x/y
    except ArithmeticError:raise ValueError('NUMERIC_OVERFLOW')
    out.append(finite(v))
   return out
  raise ValueError('UNSUPPORTED_SYNTAX')
 return run(tree.body)
