"""No-credential behavior for restricted providers; never performs network I/O."""
import unittest

from pfrt.datasets.provider import Authorization
from pfrt.datasets.multi_source_providers import XueqiuDailyProvider
from pfrt.datasets.provider_management import CredentialReferences
from pfrt.datasets.registry import DataRequest
from pfrt.datasets.tushare_daily import TushareDailyProvider


class PublicProviderOfflineAuthTests(unittest.TestCase):
    def setUp(self):
        self.authorization = Authorization(
            "offline-test", "UNVERIFIED", ("daily",), verified=False,
            synthetic=False, raw_retention_allowed=False)
        self.credentials = CredentialReferences(environ={})
        self.network_calls = []

    def forbidden_transport(self, *args, **kwargs):
        self.network_calls.append((args, kwargs))
        raise AssertionError("network transport must not be called")

    def test_tushare_stays_offline_without_verified_access_or_token(self):
        self.assertEqual(self.credentials.status("TUSHARE"), "MISSING")
        provider = TushareDailyProvider(self.authorization, "TUSHARE",
            {"XSHG:600000": "600000.SH"}, credentials=self.credentials,
            transport=self.forbidden_transport)
        request = DataRequest("daily", ("XSHG:600000",), "2026-12-01", "2026-12-02", 10)
        with self.assertRaisesRegex(PermissionError, "PROVIDER_BLOCKED_NO_AUTHORIZATION"):
            provider.check()
        with self.assertRaisesRegex(PermissionError, "PROVIDER_BLOCKED_NO_AUTHORIZATION"):
            provider.fetch_page_cancelled(request, cancelled=lambda: False)
        self.assertFalse(self.authorization.verified)
        self.assertEqual(self.authorization.license_id, "UNVERIFIED")
        self.assertFalse(self.authorization.raw_retention_allowed)
        self.assertEqual(self.network_calls, [])

    def test_xueqiu_stays_offline_without_verified_access_or_cookie(self):
        self.assertEqual(self.credentials.status("XUEQIU"), "MISSING")
        provider = XueqiuDailyProvider(self.authorization,
            {"XSHG:600000": "600000"}, "XUEQIU", credentials=self.credentials,
            transport=self.forbidden_transport)
        request = DataRequest("daily", ("XSHG:600000",), "2026-12-01", "2026-12-02", 10)
        with self.assertRaisesRegex(PermissionError, "PROVIDER_BLOCKED_NO_AUTHORIZATION"):
            provider.check()
        with self.assertRaisesRegex(PermissionError, "PROVIDER_BLOCKED_NO_AUTHORIZATION"):
            provider.fetch_page(request)
        self.assertFalse(self.authorization.verified)
        self.assertEqual(self.authorization.license_id, "UNVERIFIED")
        self.assertFalse(self.authorization.raw_retention_allowed)
        self.assertEqual(self.network_calls, [])


if __name__ == "__main__":
    unittest.main()
