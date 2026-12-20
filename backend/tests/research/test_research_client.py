import json
import unittest
from unittest.mock import patch
from urllib.request import ProxyHandler
from pfrt.research import ResearchAPIError, ResearchClient, ResearchProtocolError

TOKEN='python-client-token-'+'t'*32
VERSION='a'*32

class ResearchClientTests(unittest.TestCase):
 def client(self,transport):return ResearchClient(TOKEN,_transport=transport)
 def test_versions_and_explicit_pit_query_are_read_only(self):
  calls=[]
  def transport(request,timeout):
   calls.append(request)
   if request.full_url.endswith('/api/v1/versions?limit=3'):
    return 200,json.dumps({'versions':[{'version':VERSION,'source':'synthetic-m11','license':'project-test-only','quality_status':'VALIDATED_SYNTHETIC','synthetic':True}]}).encode()
   return 200,json.dumps({'version':VERSION,'returned_count':1,'rows':[{'instrument_id':'INS_SYN_00000','close':'14'}]}).encode()
  client=self.client(transport)
  versions=client.versions(3)
  result=client.query(VERSION,'market_bar','2025-01-01T00:00:00Z',['INS_SYN_00000'],'2024-01-08','2024-01-08',10)
  self.assertEqual(versions[0]['license'],'project-test-only')
  self.assertEqual(result['rows'][0]['close'],'14')
  request=calls[1];body=json.loads(request.data.decode())
  self.assertEqual(request.method,'POST');self.assertEqual(request.get_header('Authorization'),'Bearer '+TOKEN)
  self.assertEqual(request.get_header('Origin'),'tauri://localhost');self.assertEqual(body['version'],VERSION)
  self.assertEqual(body['as_of'],'2025-01-01T00:00:00Z');self.assertEqual(body['start'],'2024-01-08')
 def test_screen_requires_synthetic_scoped_response(self):
  definition={'version':VERSION,'as_of':'2025-01-01T00:00:00Z','effective_on':'2024-01-08','conditions':[{'field':'close','operator':'gt','value':'15'}]}
  client=self.client(lambda request,timeout:(200,json.dumps({'version':VERSION,'synthetic':True,'license':'project-test-only','quality_status':'VALIDATED_SYNTHETIC','rows':[]}).encode()))
  self.assertTrue(client.screen(definition)['synthetic'])
  bad=self.client(lambda request,timeout:(200,json.dumps({'version':VERSION,'synthetic':False,'license':'real-unverified','quality_status':'VALIDATED_SYNTHETIC','rows':[]}).encode()))
  with self.assertRaisesRegex(ResearchProtocolError,'synthetic-only'):bad.screen(definition)
 def test_loopback_scope_and_request_validation(self):
  with self.assertRaisesRegex(ValueError,'TOKEN_LENGTH'):ResearchClient('short')
  for url in ['http://example.com:8785','https://127.0.0.1:8785','http://127.0.0.1:8785/api']:
   with self.assertRaisesRegex(ValueError,'LOOPBACK_URL_REQUIRED'):ResearchClient(TOKEN,base_url=url)
  with patch('urllib.request.getproxies',return_value={'http':'http://127.0.0.1:9999','https':'http://127.0.0.1:9999'}):
   client=self.client(lambda request,timeout:(200,b'{}'))
   self.assertFalse(any(isinstance(handler,ProxyHandler) for handler in client._opener.handlers))
  with self.assertRaisesRegex(ValueError,'VERSION_ID'):client.query('1','market_bar','2025-01-01T00:00:00Z')
  with self.assertRaisesRegex(ValueError,'DATASET'):client.query(VERSION,'legacy','2025-01-01T00:00:00Z')
  with self.assertRaisesRegex(ValueError,'DUPLICATE_INSTRUMENT'):client.query(VERSION,'market_bar','2025-01-01T00:00:00Z',['X','X'])
  with self.assertRaisesRegex(ValueError,'INSTRUMENT_SCOPE'):client.query(VERSION,'market_bar','2025-01-01T00:00:00Z',(str(i) for i in range(1000000)))
  with self.assertRaisesRegex(ValueError,'TOKEN_LENGTH'):ResearchClient('short')
 def test_api_errors_and_oversized_responses_are_explicit(self):
  denied=self.client(lambda request,timeout:(403,b'{"code":"ORIGIN_DENIED"}'))
  with self.assertRaises(ResearchAPIError) as error:denied.versions()
  self.assertEqual(error.exception.status,403);self.assertEqual(error.exception.code,'ORIGIN_DENIED')
  oversized=self.client(lambda request,timeout:(200,b'{}'+b' '*(8*1024*1024)))
  with self.assertRaisesRegex(ResearchProtocolError,'8 MiB'):oversized.versions()

if __name__=='__main__':unittest.main()
