"""Private provider configuration and credential-directory wiring; no network calls."""
import json
import tempfile
import unittest
from pathlib import Path

from pfrt.datasets.provider_access import load_local_providers
from pfrt.datasets.provider_management import CredentialReferences, ProviderManagement


def config():
    return {
        "providers": [{
            "type": "TUSHARE_DAILY",
            "authorization": {
                "provider_id": "test-ts", "license_id": "test-license",
                "datasets": ["daily"], "verified": True, "synthetic": False,
                "evidence_sha256": "a" * 64, "approved_by": "test-operator",
                "raw_retention_allowed": False,
            },
            "capabilities": [["daily", "1d"]], "credential_ref": "TUSHARE",
            "instruments": {"XSHG:600000": "600000.SH"}, "requests_per_minute": 30,
        }],
        "usage_evidence": [{
            "provider": "test-ts", "dataset": "daily", "use": "read_local",
            "evidence_sha256": "b" * 64, "approved_by": "test-operator", "status": "APPROVED",
        }],
    }


class ProviderCredentialsConfigTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.config_path = self.root / "providers.json"
        self.write_config()
        self.credential_dir = self.root / "credentials"
        self.credential_dir.mkdir(mode=0o700)

    def tearDown(self):
        self.temp.cleanup()

    def write_config(self):
        self.config_path.write_text(json.dumps(config()), encoding="utf-8")
        self.config_path.chmod(0o600)

    def test_provider_config_resolves_token_from_private_alias_file(self):
        token_path = self.credential_dir / "TUSHARE"
        token_path.write_text("synthetic-token-for-test", encoding="utf-8")
        token_path.chmod(0o600)
        credentials = CredentialReferences(directory=self.credential_dir)
        catalog = load_local_providers(self.config_path, credentials=credentials)
        provider = catalog[0]._entries["test-ts"].provider
        provider.check()  # Configuration-only check; no network call.
        self.assertIs(provider.credentials, credentials)
        self.assertNotIn("synthetic-token-for-test", repr(provider))
        self.assertEqual(credentials.status("TUSHARE"), "AVAILABLE")

    def test_provider_config_fails_closed_when_secret_missing_or_unsafe(self):
        credentials = CredentialReferences(directory=self.credential_dir)
        provider = load_local_providers(self.config_path, credentials=credentials)[0]._entries["test-ts"].provider
        with self.assertRaises(PermissionError):
            provider.check()
        token_path = self.credential_dir / "TUSHARE"
        token_path.write_text("synthetic-token-for-test", encoding="utf-8")
        token_path.chmod(0o644)
        self.assertEqual(credentials.status("TUSHARE"), "MISSING")
        with self.assertRaises(PermissionError):
            provider.check()

    def test_provider_config_rejects_public_permissions_and_symlinks(self):
        self.config_path.chmod(0o644)
        with self.assertRaises(PermissionError):
            load_local_providers(self.config_path)
        self.config_path.chmod(0o600)
        link = self.root / "provider-link.json"
        link.symlink_to(self.config_path)
        with self.assertRaises(OSError):
            load_local_providers(link)


    def test_provider_management_rejects_credential_alias_override(self):
        credentials = CredentialReferences(directory=self.credential_dir)
        catalog = load_local_providers(self.config_path, credentials=credentials)
        manager = ProviderManagement(self.root / "providers.sqlite", catalog, credentials=credentials)
        manager.register("test-ts")
        with self.assertRaisesRegex(ValueError, "CREDENTIAL_REFERENCE_BOUND_TO_ADAPTER"):
            manager.update("test-ts", {
                "max_batch_size": 10000,
                "update_policy": "manual",
                "credential_ref": "OTHER",
            }, expected_revision=1)

    def test_provider_credentials_reject_executable_secret_files(self):
        token_path = self.credential_dir / "TUSHARE"
        token_path.write_text("synthetic-token-for-test", encoding="utf-8")
        token_path.chmod(0o700)
        credentials = CredentialReferences(directory=self.credential_dir)
        self.assertEqual(credentials.status("TUSHARE"), "MISSING")


if __name__ == "__main__":
    unittest.main()
