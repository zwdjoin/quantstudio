"""Private provider configuration and credential-directory wiring; no network calls."""
import json

import pytest

from pfrt.datasets.provider_access import load_local_providers
from pfrt.datasets.provider_management import CredentialReferences


def _config():
    return {
        "providers": [{
            "type": "TUSHARE_DAILY",
            "authorization": {
                "provider_id": "test-ts",
                "license_id": "test-license",
                "datasets": ["daily"],
                "verified": True,
                "synthetic": False,
                "evidence_sha256": "a" * 64,
                "approved_by": "test-operator",
                "raw_retention_allowed": False,
            },
            "capabilities": [["daily", "1d"]],
            "credential_ref": "TUSHARE",
            "instruments": {"XSHG:600000": "600000.SH"},
            "requests_per_minute": 30,
        }],
        "usage_evidence": [{
            "provider": "test-ts",
            "dataset": "daily",
            "use": "read_local",
            "evidence_sha256": "b" * 64,
            "approved_by": "test-operator",
            "status": "APPROVED",
        }],
    }


def _write_config(path, config):
    path.write_text(json.dumps(config), encoding="utf-8")
    path.chmod(0o600)


def test_provider_config_resolves_token_from_private_alias_file(tmp_path):
    config_path = tmp_path / "providers.json"
    _write_config(config_path, _config())

    credential_dir = tmp_path / "credentials"
    credential_dir.mkdir(mode=0o700)
    token_path = credential_dir / "TUSHARE"
    token_path.write_text("synthetic-token-for-test", encoding="utf-8")
    token_path.chmod(0o600)

    credentials = CredentialReferences(directory=credential_dir)
    catalog = load_local_providers(config_path, credentials=credentials)
    provider = catalog[0]._entries["test-ts"].provider

    # check() validates authorization and resolves the secret, but makes no request.
    provider.check()
    assert provider.credentials is credentials
    assert "synthetic-token-for-test" not in repr(provider)
    assert credentials.status("TUSHARE") == "AVAILABLE"


def test_provider_config_fails_closed_when_secret_missing_or_unsafe(tmp_path):
    config_path = tmp_path / "providers.json"
    _write_config(config_path, _config())
    credential_dir = tmp_path / "credentials"
    credential_dir.mkdir(mode=0o700)
    credentials = CredentialReferences(directory=credential_dir)
    provider = load_local_providers(config_path, credentials=credentials)[0]._entries["test-ts"].provider

    with pytest.raises(PermissionError):
        provider.check()

    token_path = credential_dir / "TUSHARE"
    token_path.write_text("synthetic-token-for-test", encoding="utf-8")
    token_path.chmod(0o644)
    assert credentials.status("TUSHARE") == "MISSING"
    with pytest.raises(PermissionError):
        provider.check()


def test_provider_config_rejects_public_permissions_and_symlinks(tmp_path):
    config_path = tmp_path / "providers.json"
    _write_config(config_path, _config())
    config_path.chmod(0o644)
    with pytest.raises(PermissionError, match="PRIVATE_PROVIDER_CONFIG_REQUIRED"):
        load_local_providers(config_path)

    config_path.chmod(0o600)
    link = tmp_path / "provider-link.json"
    link.symlink_to(config_path)
    with pytest.raises(OSError):
        load_local_providers(link)
