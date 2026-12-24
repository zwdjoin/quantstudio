"""Exercise the opt-in validation orchestrator on synthetic files only."""
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

from pfrt.datasets.tdx import DAY


class LocalValidationTests(unittest.TestCase):
    def test_explicit_consent_and_private_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve()
            source=root/'source';source.mkdir()
            data=DAY.pack(20240102,100,120,90,110,110.0,100,0)
            (source/'sh600000.day').write_bytes(data)
            prior=root/'prior.json'
            prior.write_text(json.dumps(dict(input_file_count=1,input_size_bytes=len(data),
                input_sha256=hashlib.sha256(data).hexdigest(),standard_dataset_published=False)))
            script=Path(__file__).resolve().parents[3]/'scripts/validate_tdx_local_raw.py'
            args=[sys.executable,str(script),'--source',str(source),'--prior-receipt',str(prior),
                  '--output-root',str(root/'out')]
            refused=subprocess.run(args,capture_output=True,text=True)
            self.assertNotEqual(refused.returncode,0)
            self.assertFalse((root/'out').exists())
            result=subprocess.run(args+['--acknowledge-local-raw-backup'],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            output=Path(json.loads(result.stdout)['receipt'])
            self.assertEqual(stat.S_IMODE(output.stat().st_mode),0o600)
            report=json.loads(output.read_text())
            self.assertEqual(report['full_partition_query_count'],1)
            self.assertTrue(report['all_partition_queries_match'])
            self.assertTrue(report['source_unchanged'])
            self.assertFalse(report['standard_published'])
            self.assertEqual((source/'sh600000.day').read_bytes(),data)
