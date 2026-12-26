import tempfile
import unittest
from pathlib import Path

from pfrt.datasets.day_store import DAY, ingest
from pfrt.datasets.tdx_store_audit import audit_store


class FullRawStoreAuditTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        self.root=Path(temporary.name);self.source=self.root/'source';self.source.mkdir()
        (self.source/'sh600000.day').write_bytes(b''.join([
            DAY.pack(20240102,100,120,90,110,110.25,100,7),
            DAY.pack(20240103,110,130,100,120,120.5,200,8),
        ]))
        (self.source/'sz000001.day').write_bytes(b'bad')
        self.store=self.root/'store'
        self.version=ingest(self.source,self.store)['version']

    def test_streaming_full_row_audit_checks_bytes_fields_and_quality(self):
        result=audit_store(self.source,self.store,self.version,fetch_rows=1)
        self.assertEqual(result['status'],'PASS')
        self.assertEqual((result['imported_files'],result['records_compared'],result['row_differences']),(1,2,0))
        self.assertEqual(result['source_malformed_unimported'],1)
        self.assertEqual(result['quality_source'],result['quality_manifest'])
        self.assertFalse(result['standard_allowed']);self.assertFalse(result['strict_pit_allowed'])

    def test_changed_source_fingerprint_fails_without_rewriting_store(self):
        path=self.source/'sh600000.day'
        path.write_bytes(path.read_bytes()+DAY.pack(20240104,120,140,110,130,130.75,300,9))
        result=audit_store(self.source,self.store,self.version)
        self.assertEqual(result['status'],'FAIL')
        self.assertTrue(any(item['reason']=='SOURCE_HASH_MISMATCH' for item in result['differences']))
        self.assertEqual(result['raw_manifest_records'],2)
