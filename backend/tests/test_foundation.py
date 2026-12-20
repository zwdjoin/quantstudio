import asyncio,json,unittest
from pydantic import ValidationError
from pfrt.app import create_app
from pfrt.contracts import JobRequest
from pfrt.platform import capabilities
async def call(path='/health',headers=None,chunks=None):
    app=create_app();sent=[];chunks=list(chunks or [b'']);events=[dict(type='http.request',body=b,more_body=i<len(chunks)-1) for i,b in enumerate(chunks)]
    async def receive():return events.pop(0) if events else {'type':'http.disconnect'}
    async def send(x):sent.append(x)
    await app({'type':'http','asgi':{'version':'3.0'},'http_version':'1.1','method':'GET','scheme':'http','path':path,'raw_path':path.encode(),'query_string':b'','root_path':'','headers':headers or [(b'host',b'127.0.0.1')],'server':('127.0.0.1',8785),'client':('127.0.0.1',12345)},receive,send)
    return next(m['status'] for m in sent if m['type']=='http.response.start'),b''.join(m.get('body',b'') for m in sent)
class Foundation(unittest.TestCase):
    def test_health(self):
        code,body=asyncio.run(call());self.assertEqual(code,200);self.assertFalse(json.loads(body)['trading_enabled'])
    def test_business_disabled(self):self.assertEqual(asyncio.run(call('/api/v1/backtests'))[0],404)
    def test_origin_denied(self):self.assertEqual(asyncio.run(call(headers=[(b'host',b'localhost'),(b'origin',b'https://external.invalid')]))[0],403)
    def test_host_denied(self):self.assertEqual(asyncio.run(call(headers=[(b'host',b'external.invalid')]))[0],400)
    def test_chunked_size_limit(self):self.assertEqual(asyncio.run(call(chunks=[b'x'*40000,b'x'*40000]))[0],413)
    def test_length_limit(self):self.assertEqual(asyncio.run(call(headers=[(b'host',b'localhost'),(b'content-length',b'999999')]))[0],413)
    def test_schema(self):
        self.assertEqual(JobRequest(kind='indicator_snapshot',snapshot_id='syn-v1',rows=100).rows,100)
        for bad in [True,0,1000001,'100']:
            with self.assertRaises(ValidationError):JobRequest(kind='indicator_snapshot',snapshot_id='v1',rows=bad)
    def test_platform(self):
        for name in ['Darwin','Windows','Linux']:self.assertFalse(capabilities(name).sandbox_verified)
        with self.assertRaises(ValueError):capabilities('unknown')
