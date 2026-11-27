from common import start_backend,stop
import subprocess,sys
p=start_backend()
try:q=subprocess.run([sys.executable,'-B','upgrade_test.py'],cwd=__import__('pathlib').Path(__file__).resolve().parent);raise SystemExit(q.returncode)
finally:stop(p)
