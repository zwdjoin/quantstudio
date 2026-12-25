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
    def test_bounded_copy_and_no_follow_open(self):
        import importlib.util
        import io
        script=Path(__file__).resolve().parents[3]/'scripts/validate_tdx_local_raw.py'
        spec=importlib.util.spec_from_file_location('local_raw_validation',script)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        self.assertRaises(ValueError,module.copy_bounded,io.BytesIO(b'longer'),io.BytesIO(),3)
        self.assertRaises(ValueError,module.copy_bounded,io.BytesIO(b'x'),io.BytesIO(),3)
        target=io.BytesIO();module.copy_bounded(io.BytesIO(b'abc'),target,3)
        self.assertEqual(target.getvalue(),b'abc')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            (root/'real').mkdir();(root/'real'/'file').write_bytes(b'abc')
            (root/'alias').symlink_to(root/'real',target_is_directory=True)
            os.mkfifo(root/'fifo')
            for path in (root/'alias'/'file',root/'fifo'):
                with self.subTest(path=path.name), self.assertRaises((OSError,ValueError)):
                    with module.source_stream(root,path):pass

    def test_rejects_outside_symlink_and_wrong_fingerprint(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve()
            source=root/'source';source.mkdir()
            data=DAY.pack(20240102,100,120,90,110,110.0,100,0)
            selected=source/'sh600000.day';selected.write_bytes(data)
            outside=root/'sz000001.day';outside.write_bytes(data)
            link=source/'sz000001.day';link.symlink_to(outside)
            prior=root/'prior.json'
            prior.write_text(json.dumps(dict(input_file_count=1,input_size_bytes=len(data),
                input_sha256='0'*64,standard_dataset_published=False)))
            script=Path(__file__).resolve().parents[3]/'scripts/validate_tdx_local_raw.py'
            for candidate in (outside,link,selected):
                with self.subTest(candidate=candidate.name):
                    result=subprocess.run([sys.executable,str(script),'--source',str(source),
                        '--source-file',str(candidate),'--prior-receipt',str(prior),
                        '--output-root',str(root/'out'),'--acknowledge-local-raw-backup'],
                        capture_output=True,text=True)
                    self.assertNotEqual(result.returncode,0)
                    self.assertNotIn(str(root),result.stderr)
                    self.assertFalse((root/'out').exists())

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
            args=[sys.executable,str(script),'--source',str(source),'--source-file',str(source/'sh600000.day'),'--prior-receipt',str(prior),
                  '--output-root',str(root/'out')]
            refused=subprocess.run(args,capture_output=True,text=True)
            self.assertNotEqual(refused.returncode,0)
            self.assertFalse((root/'out').exists())
            result=subprocess.run(args+['--acknowledge-local-raw-backup'],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            relative=Path(json.loads(result.stdout)['receipt'])
            self.assertFalse(relative.is_absolute())
            self.assertNotIn(str(root),result.stdout)
            output=root/'out'/relative
            self.assertEqual(stat.S_IMODE(output.stat().st_mode),0o600)
            report=json.loads(output.read_text())
            self.assertEqual(report['full_partition_query_count'],1)
            self.assertTrue(report['all_partition_queries_match'])
            self.assertTrue(report['source_unchanged'])
            self.assertFalse(report['standard_published'])
            self.assertEqual((source/'sh600000.day').read_bytes(),data)
