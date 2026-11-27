"""M0.3 semantics v0.1; causal list interpreter, never executes user code."""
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
