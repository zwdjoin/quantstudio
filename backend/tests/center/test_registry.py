"""#17 synthetic contract tests; partial REQ/TASK/TC/AC-DATA-0009."""
import unittest
from dataclasses import replace
from unittest.mock import Mock

from pfrt.datasets.provider import Authorization
from pfrt.datasets.registry import DataRequest, ProviderRegistry

AUTH = Authorization("fixture", "project-test-only", ("daily",), verified=True, synthetic=True)
REQUEST = DataRequest("daily", (), "2020-01-01", "2020-01-03")
CAP = (("daily", "1d"),)


class RegistryTests(unittest.TestCase):
    def setup_registry(self, auth=AUTH, purposes=("read",), provider=None):
        registry = ProviderRegistry(synthetic=True)
        self.provider = provider or Mock()
        self.provider.authorization = auth
        registry.register(self.provider, capabilities=CAP, purposes=purposes,
                          credential_ref="test-alias")
        return registry

    def test_permissions(self):
        for auth in (replace(AUTH, verified=False), replace(AUTH, datasets=("other",)),
                     replace(AUTH, expires_at="2020-01-01T00:00:00Z"),
                     replace(AUTH, expires_at="bad")):
            registry = self.setup_registry(auth, ("read", "publish"))
            self.assertFalse(registry.health("fixture"))
            with self.assertRaises(PermissionError):
                list(registry.fetch_batches("fixture", REQUEST))
            self.provider.fetch_page.assert_not_called()
            with self.assertRaises(PermissionError):
                registry.require("fixture", "daily", "1d", "publish")

    def test_scope(self):
        registry = self.setup_registry(purposes=("read", "raw"))
        self.assertTrue(registry.health("fixture"))
        self.assertEqual(registry.capabilities("fixture"), frozenset(CAP))
        for scope in ("publish", "raw", "display", "sync", "derive", "ai"):
            with self.assertRaises(PermissionError):
                registry.require("fixture", "daily", "1d", scope)
        with self.assertRaises(PermissionError):
            registry.require("fixture", "daily", "1m", "read")
        with self.assertRaises(PermissionError):
            ProviderRegistry(synthetic=False).register(self.provider, capabilities=CAP)
        self.provider.authorization = replace(AUTH, synthetic=False)
        self.assertFalse(registry.health("fixture"))

    def test_retry_resume(self):
        registry = self.setup_registry(purposes=("read", "publish"))
        self.assertEqual(registry.require("fixture", "daily", "1d", "publish"), AUTH)
        self.provider.fetch_page.side_effect = [
            ([{"n": 1}], "opaque"), TimeoutError("secret"), ([{"n": 2}], None)]
        pages = list(registry.fetch_batches("fixture", REQUEST))
        self.assertEqual([p.records[0]["n"] for p in pages], [1, 2])
        self.assertEqual([c.args[0].cursor for c in self.provider.fetch_page.call_args_list],
                         [None, "opaque", "opaque"])
        self.assertNotIn("opaque", repr(pages))
        self.assertEqual(pages[1].provenance.cursor, pages[0].next_cursor)

    def test_reject_bad_pages(self):
        registry = self.setup_registry()
        for result, error in ((([{}, {}], None), ValueError),
                              (([], "again"), ValueError),
                              (([{"source": "other"}], None), PermissionError)):
            self.provider.fetch_page.return_value = result
            with self.assertRaises(error):
                list(registry.fetch_batches("fixture", replace(REQUEST, cursor="again", batch_size=1)))

    def test_legacy_and_redaction(self):
        registry = self.setup_registry(provider=Mock(spec=["fetch", "authorization"]))
        self.provider.fetch.return_value = [{"n": 1}]
        self.assertEqual(next(registry.fetch_batches("fixture", REQUEST)).records, ({"n": 1},))
        self.provider.fetch.side_effect = RuntimeError("secret")
        with self.assertRaisesRegex(RuntimeError, "^PROVIDER_FETCH_FAILED$"):
            list(registry.fetch_batches("fixture", REQUEST))
