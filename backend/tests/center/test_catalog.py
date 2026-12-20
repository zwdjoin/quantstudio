"""#16 REQ/TASK/TC/AC-DATA-0119 and BACKUP-0024, synthetic subset."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from pfrt.datasets.center import Center

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'fixtures/financial_golden'))
from center_fixture import fixture


class CatalogTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.center = Center.from_external_root(self.base / 'data')

    def test_restart_and_legacy(self):
        data = fixture()
        version = self.center.publish_request(data, 'start')
        reopened = Center.from_external_root(self.center.root)
        summary = reopened.catalog_summary()
        self.assertEqual(summary['version_count'], 1)
        entry = summary['versions'][0]
        self.assertEqual(entry['version'], version)
        for asset in entry['assets']:
            self.assertEqual(asset['rows'], len(data[asset['dataset']]))
            self.assertGreater(asset['bytes'], 0)
        manifest = reopened.manifest(version)
        for file in manifest['files'].values():
            if file:
                file.pop('rows')
        with reopened.db() as db:
            db.execute('UPDATE snapshots SET manifest=? WHERE id=?', (json.dumps(manifest), version))
        self.assertEqual(reopened.latest_version(), version)
        self.assertIsNone(reopened.catalog_summary()['versions'][0]['assets'][0]['rows'])

    def test_preview_only(self):
        target = self.base / 'copy'
        preview = self.center.migration_preview(target)
        self.assertGreater(preview['bytes'], 0)
        self.assertFalse(target.exists())
        with self.assertRaises(ValueError):
            self.center.migration_preview(self.center.root / 'nested')
        (self.center.root / 'link').symlink_to(self.base)
        with self.assertRaises(ValueError):
            self.center.migration_preview(target)

    def test_repository_and_escape(self):
        repo = self.base / 'repo'
        repo.mkdir()
        (repo / '.git').touch()
        alias = self.base / 'alias'
        alias.symlink_to(repo)
        for root in (repo / 'data', alias / 'data', self.base / '..' / 'other'):
            with self.assertRaises(ValueError):
                Center.from_external_root(root)
        self.assertFalse((repo / 'data').exists())
        with self.assertRaises(ValueError):
            self.center.path('../other')

    def test_low_space(self):
        with patch('pfrt.datasets.catalog.shutil.disk_usage') as usage:
            usage.return_value.free = 0
            with self.assertRaisesRegex(OSError, 'INSUFFICIENT_DISK_SPACE'):
                self.center.publish_request(fixture(), 'first')
        self.assertEqual(self.center.catalog_summary()['version_count'], 0)
        self.assertFalse(list((self.center.root / 'versions').iterdir()))
        self.center.publish_request(fixture(), 'first')
