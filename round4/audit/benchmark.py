import time,json,os,resource,platform
from pathlib import Path
from round4.core.indicators import calc,Stream,MAX_ROWS
rows=100000;x=[float(i%100) for i in range(rows)];cases=[]
for name in ['MA','SUM','HHV','LLV','EMA','RSI','MACD','BOLL']:
 start=time.perf_counter();a=calc(name,x,20);elapsed=time.perf_counter()-start
 cases.append(dict(indicator=name,rows=rows,seconds=elapsed,rows_per_second=rows/elapsed))
try:calc('MA',[1.]*(MAX_ROWS+1),20)
except ValueError:bounded=True
else:raise AssertionError('resource limit not enforced')
Path(os.environ['PFRT_M04_RUN'],'indicator_benchmark.json').write_text(json.dumps(dict(cases=cases,maxrss_process=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,environment=platform.platform(),row_limit=MAX_ROWS,resource_limit_rejected=bounded),indent=2))
