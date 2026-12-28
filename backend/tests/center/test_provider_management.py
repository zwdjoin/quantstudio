"""Synthetic, isolated tests for provider management metadata and access."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
import json
import sqlite3
import tempfile
import unittest

from pfrt.datasets.provider_management import (
    ProviderManagement, CredentialReferences, DEFAULTS, validate_endpoint,
    load_remote_descriptors,
)
from pfrt.datasets.provider import Authorization
from pfrt.datasets.provider_access import UsageEvidence, UsagePolicy, ProviderAccess
from pfrt.datasets.local_tabular import CsvProvider
from pfrt.datasets.registry import ProviderRegistry, DataRequest
from pfrt.datasets.local_source_policy import registry_for


class ProviderManagementTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.csv = self.root / 'bars.csv'
        self.csv.write_text('instrument_id,trade_date,close\nSYN,2024-01-02,10\n')
        self.registry = ProviderRegistry(synthetic=True)
        auth = Authorization('csv', 'project-test-only', ('daily',), verified=True,
                             synthetic=True, raw_retention_allowed=True)
        self.registry.register(CsvProvider(self.csv, auth, 'daily', '1d'),
                               capabilities={('daily', '1d')}, purposes={'read'})
        evidence = UsageEvidence('csv', 'daily', 'read_local', 'a'*64, 'test', 'APPROVED')
        self.catalog = (self.registry, UsagePolicy([evidence]), {'csv': ('CSV', {('daily','1d')})})
        self.path = self.root / 'audit.sqlite'
        self.env = {}
        self.manager = ProviderManagement(self.path, self.catalog,
            remote_descriptors={'remote': {'endpoint': 'https://example.org/api'}},
            credentials=CredentialReferences(self.env))

    def test_registration_versions_audit_and_cas(self):
        self.assertFalse(self.manager.detail('csv')['registered'])
        self.assertFalse(self.path.exists())
        self.assertEqual(self.manager.register('csv')['revision'], 1)
        with self.assertRaises(FileExistsError): self.manager.register('csv')
        settings = dict(DEFAULTS, max_batch_size=2)
        def update(_):
            try: return self.manager.update('csv', settings, 1)['revision']
            except FileExistsError: return 'conflict'
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(list(pool.map(update, range(2))), [2, 'conflict'])
        self.assertEqual([v['revision'] for v in self.manager.versions('csv')], [2, 1])
        self.assertEqual([v['operation'] for v in self.manager.history('csv')], ['UPDATE_CONFIG','REGISTER'])
        restored = ProviderManagement(self.path, self.catalog)
        self.assertEqual(restored.detail('csv')['configuration']['max_batch_size'], 2)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertNotIn(str(self.csv), json.dumps(restored.detail('csv')))

    def test_runtime_limit_disable_and_health(self):
        self.manager.register('csv', dict(DEFAULTS, max_batch_size=1))
        self.registry.management_guard = self.manager.require_batch
        access = ProviderAccess(*self.catalog[:2], enabled=self.manager.allowed)
        request = DataRequest('daily', ('SYN',), '2024-01-01','2024-01-03', batch_size=1)
        self.assertEqual(len(list(access.batches('csv', request))[0].records), 1)
        with self.assertRaises(ValueError):
            list(access.batches('csv', replace(request, batch_size=2)))
        self.assertEqual(self.manager.health('csv')['status'], 'AVAILABLE')
        self.manager.set_enabled('csv', False)
        self.assertFalse(self.manager.allowed('csv'))
        self.assertIn('PROVIDER_DISABLED', self.manager.health('csv')['reasons'])
        with self.assertRaises(PermissionError): list(access.batches('csv', request))
        self.manager.set_enabled('csv', True)
        self.assertEqual(self.manager.detail('csv')['last_check']['status'], 'BLOCKED')

    def test_binding_change_requires_explicit_new_revision(self):
        self.manager.register('csv')
        other = self.root / 'other.csv'
        other.write_text(self.csv.read_text())
        self.registry._entries['csv'].provider._init_path(other)
        changed = ProviderManagement(self.path, self.catalog)
        self.assertFalse(changed.allowed('csv'))
        self.assertIn('BINDING_CHANGED', changed.health('csv')['reasons'])
        changed.update('csv', DEFAULTS, 1)
        self.assertTrue(changed.allowed('csv'))

    def test_credentials_and_remote_are_fail_closed(self):
        refs = CredentialReferences(self.env)
        with self.assertRaises(PermissionError): refs.resolve('vendor')
        self.env['QUANTSTUDIO_CREDENTIAL_vendor'] = 'first-secret'
        self.assertEqual(refs.resolve('vendor'), 'first-secret')
        self.env['QUANTSTUDIO_CREDENTIAL_vendor'] = 'rotated-secret'
        self.assertEqual(refs.resolve('vendor'), 'rotated-secret')
        self.manager.register('remote', dict(DEFAULTS, credential_ref='vendor'))
        self.assertNotIn('rotated-secret', json.dumps(self.manager.detail('remote')))
        self.assertFalse(self.manager.allowed('remote'))
        with self.assertRaises(PermissionError): self.manager.set_enabled('remote', True)
        self.assertIn('ADAPTER_NOT_IMPLEMENTED', self.manager.health('remote')['reasons'])
        for bad in ['http://example.org','https://user:secret@example.org','https://example.org/?key=secret',
                    'https://example.org/#secret', 'https://example.org:1234']:
            with self.assertRaises(ValueError): validate_endpoint(bad)
        with self.assertRaises(ValueError): self.manager.register('csv', dict(DEFAULTS, credential_ref='vendor'))
        with self.assertRaises(ValueError): self.manager.register('csv', dict(DEFAULTS, max_batch_size=True))
        with self.assertRaises(ValueError): refs.resolve('../secret')

    def test_tdx_reuses_grant_and_never_reads_records(self):
        source = self.root / 'tdx'
        source.mkdir()
        auth = Authorization('tdx-local','project-test-only',('tdx-raw-day',),
                             verified=True,synthetic=True,raw_retention_allowed=True)
        manager = ProviderManagement(self.path, tdx_source=source, tdx_registry=registry_for(auth))
        self.assertEqual(manager.capabilities('tdx-local')['acquisition'], 'LOCAL_DIRECTORY')
        self.assertEqual(manager.health('tdx-local')['status'], 'AVAILABLE')
        denied = ProviderManagement(self.path, tdx_source=source)
        self.assertIn('RAW_AUTHORIZATION_REQUIRED', denied.health('tdx-local')['reasons'])
        manager.register('tdx-local')
        manager.set_enabled('tdx-local', False)
        self.assertFalse(manager.allowed('tdx-local'))
        self.assertEqual(list(source.iterdir()), [])

    def test_private_descriptor_file(self):
        path = self.root / 'descriptors.json'
        path.write_text(json.dumps({'providers':[{'id':'remote','endpoint':'https://example.org'}]}))
        path.chmod(0o644)
        with self.assertRaises(PermissionError): load_remote_descriptors(path)
        path.chmod(0o600)
        self.assertIn('remote', load_remote_descriptors(path))
        link = self.root / 'link'
        link.symlink_to(path)
        with self.assertRaises(OSError): load_remote_descriptors(link)

    def test_private_credential_rotation_and_symlinks(self):
        directory = self.root/'credentials'
        directory.mkdir(mode=0o700)
        secret = directory/'vendor'
        secret.write_text('first')
        secret.chmod(0o600)
        refs = CredentialReferences(directory=directory)
        self.assertEqual(refs.resolve('vendor'), 'first')
        secret.write_text('rotated')
        self.assertEqual(refs.resolve('vendor'), 'rotated')
        secret.chmod(0o644)
        self.assertEqual(refs.status('vendor'), 'MISSING')
        secret.chmod(0o600)
        (directory/'linked').symlink_to(secret)
        self.assertEqual(refs.status('linked'), 'MISSING')
        directory.chmod(0o755)
        self.assertEqual(refs.status('vendor'), 'MISSING')

    def test_refuses_existing_unrelated_database(self):
        with sqlite3.connect(self.path) as db:
            db.execute('CREATE TABLE financial_data(value TEXT)')
        self.path.chmod(0o600)
        with self.assertRaises(PermissionError): self.manager.register('csv')
        with sqlite3.connect(self.path) as db:
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='pm_versions'").fetchone())
