"""Advance a generated-only Raw Day Store source for the Worker HTTP browser test."""
import sys
from pathlib import Path

from pfrt.datasets.day_store import DAY

root=Path(sys.argv[1])
source=root/'source'
for symbol,base in (('sh600000',100),('sz000001',200),('bj920001',300)):
    with (source/(symbol+'.day')).open('ab') as output:
        output.write(DAY.pack(20240121,base+21,base+23,base+19,base+22,
                              float(base+22),2021,0))
