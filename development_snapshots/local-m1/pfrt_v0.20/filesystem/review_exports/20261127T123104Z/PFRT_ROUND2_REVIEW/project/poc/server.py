"""Loopback-only independent PoC HTTP process. Synthetic token, never production."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json,sys
class Handler(BaseHTTPRequestHandler):
 def do_GET(self):
  if self.headers.get('Origin') not in (None,'http://127.0.0.1:5173'): code,data=403,{'error':'origin'}
  elif self.headers.get('Host','').split(':')[0]!='127.0.0.1': code,data=403,{'error':'host'}
  elif self.headers.get('Authorization')!='Bearer <REDACTED_TOKEN>': code,data=401,{'error':'auth'}
  elif self.path!='/api/v1/health': code,data=404,{'error':'route'}
  else: code,data=200,{'schema_version':1,'status':'ok','data':'synthetic'}
  self.send_response(code); self.send_header('Content-Type','application/json'); self.end_headers(); self.wfile.write(json.dumps(data).encode())
 def log_message(self,*args): pass
if __name__=='__main__':
 server=ThreadingHTTPServer(('127.0.0.1',int(sys.argv[1]) if len(sys.argv)>1 else 8765),Handler)
 print(server.server_port,flush=True); server.serve_forever()
