"""Deterministic adapter contract tests. All upstream responses are synthetic."""
import json
import tempfile
import unittest
import sys
from unittest.mock import patch
from urllib.error import HTTPError
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from pfrt.datasets.provider import Authorization
from pfrt.datasets.registry import DataRequest
from pfrt.datasets.multi_source_providers import (
    AKShareDailyProvider, BaoStockDailyProvider, EastmoneyDailyProvider,
    SinaDailyProvider, XueqiuDailyProvider, AdapterUnavailable, _http_get,
)
from pfrt.datasets.provider_management import CredentialReferences, ProviderManagement
from pfrt.datasets.provider_access import UsageEvidence, UsagePolicy
from pfrt.datasets.registry import ProviderRegistry
from pfrt.datasets.reference_capture import validate_capture
from pfrt.datasets.provider_access import load_local_providers


def grant(provider):
    return Authorization(provider, "test-license", ("daily",), verified=True,
        synthetic=False, evidence_sha256="a" * 64, approved_by="test-operator",
        raw_retention_allowed=False)


def request():
    return DataRequest("daily", ("XSHG:600000",), "2024-01-01", "2024-01-31", batch_size=10)


class Frame:
    def to_dict(self, orient):
        assert orient == "records"
        return [{"date":"2024-01-02","open":"10","high":"12","low":"9",
                 "close":"11","volume":"100","amount":"1100"}]


class FakeBao:
    def __init__(self, login_code="0", query_code="0"):
        self.logged_out = False
        self.login_code = login_code
        self.query_code = query_code
    def login(self):
        return SimpleNamespace(error_code=self.login_code)
    def query_history_k_data_plus(self, *args, **kwargs):
        return FakeBaoResult(error_code=self.query_code)
    def logout(self):
        self.logged_out = True
        return SimpleNamespace(error_code="0")


class FakeBaoResult:
    def __init__(self, error_code="0"):
        self.error_code = error_code
        self.rows = [["2024-01-02","10","12","9","11","100","1100"]]
        self.index = 0
    def next(self):
        if self.index >= len(self.rows):
            return False
        self.index += 1
        return True
    def get_row_data(self):
        return self.rows[self.index - 1]


class MultiSourceAdapterTests(unittest.TestCase):
    def test_eastmoney_mapping_units_and_raw_price_basis(self):
        body = json.dumps({"data":{"klines":["2024-01-02,10,11,12,9,100,1100,0,0,0,0"]}}).encode()
        calls = []
        def transport(url, headers):
            calls.append(url)
            return body
        provider = EastmoneyDailyProvider(grant("em"), {"XSHG:600000":"600000"}, transport=transport)
        rows, cursor = provider.fetch_page(request())
        self.assertIsNone(cursor)
        self.assertEqual(rows[0]["close"], "11")
        self.assertEqual(rows[0]["source_volume_unit"], "UNKNOWN")
        self.assertEqual(rows[0]["price_basis"], "UNADJUSTED")
        self.assertIn("secid=1.600000", calls[0])
        self.assertIn("fqt=0", calls[0])

    def test_eastmoney_http_200_response_is_parsed(self):
        body = json.dumps({"data":{"klines":["2024-01-02,10,11,12,9,100,1100,0,0,0,0"]}}).encode()
        provider = EastmoneyDailyProvider(grant("em-200"), {"XSHG:600000":"600000"},
            transport=lambda url, headers: body)
        rows, cursor = provider.fetch_page(request())
        self.assertIsNone(cursor)
        self.assertEqual(rows[0]["trade_date"], "2024-01-02")

    def test_eastmoney_unexpected_response_shape_is_rejected(self):
        provider = EastmoneyDailyProvider(grant("em-shape"), {"XSHG:600000":"600000"},
            transport=lambda url, headers: json.dumps({"data":{}}).encode())
        with self.assertRaisesRegex(ValueError, "EASTMONEY_RESPONSE_INVALID"):
            provider.fetch_page(request())

    def test_eastmoney_http_503_status_is_preserved_without_retry(self):
        error = HTTPError("https://example.invalid", 503, "unavailable", {}, None)
        opener = type("Opener", (), {"open": lambda self, *args, **kwargs: (_ for _ in ()).throw(error)})()
        with patch("pfrt.datasets.multi_source_providers.build_opener", return_value=opener):
            with self.assertRaisesRegex(AdapterUnavailable, "PROVIDER_HTTP_ERROR") as caught:
                _http_get("https://example.invalid")
        self.assertEqual(caught.exception.http_status_code, 503)

    def test_sina_preserves_missing_turnover(self):
        body = json.dumps([{"day":"2024-01-02","open":"10","high":"12","low":"9",
                            "close":"11","volume":"100"}]).encode()
        provider = SinaDailyProvider(grant("sina"), {"XSHG:600000":"600000"},
            transport=lambda url, headers: body)
        rows, _ = provider.fetch_page(request())
        self.assertIsNone(rows[0]["turnover"])
        self.assertEqual(rows[0]["source_volume_unit"], "UNKNOWN")
        self.assertEqual(rows[0]["upstream_source"], "sina")
        self.assertEqual(rows[0]["source_independence"], "BASELINE")

    def test_sina_parses_jsonp_and_preserves_full_date(self):
        body = b'var _sh600000=( [{"day":"2024-01-02","open":"10","high":"12","low":"9","close":"11","volume":"100"}] );'
        provider = SinaDailyProvider(grant("sina"), {"XSHG:600000":"600000"},
            transport=lambda url, headers: body)
        rows, _ = provider.fetch_page(request())
        self.assertEqual(rows[0]["trade_date"], "2024-01-02")
        self.assertEqual(rows[0]["source_turnover_unit"], "UNAVAILABLE")

    def test_eastmoney_rejects_page_at_upstream_limit(self):
        lines = ["2024-01-%02d,10,11,12,9,100,1100,0,0,0,0" % day for day in range(1, 11)]
        body = json.dumps({"data":{"klines":lines}}).encode()
        provider = EastmoneyDailyProvider(grant("em"), {"XSHG:600000":"600000"},
            transport=lambda url, headers: body)
        with self.assertRaisesRegex(ValueError, "PROVIDER_PAGE_MAY_BE_TRUNCATED"):
            provider.fetch_page(request())

    def test_xueqiu_requires_private_cookie_and_parses_kline(self):
        body = json.dumps({"data":{"column":["timestamp","volume","open","high","low","close","amount"],
            "item":[[1704153600000,100,10,12,9,11,1100]]}}).encode()
        seen = []
        def transport(url, headers):
            seen.append(headers["Cookie"])
            return body
        credentials = CredentialReferences({"QUANTSTUDIO_CREDENTIAL_XQ":"synthetic-xq-token"})
        provider = XueqiuDailyProvider(grant("xq"), {"XSHG:600000":"600000"},
            "XQ", credentials=credentials, transport=transport)
        provider.check()
        rows, _ = provider.fetch_page(request())
        self.assertEqual(rows[0]["close"], "11")
        self.assertEqual(seen, ["xq_a_token=synthetic-xq-token"])
        full_cookie = "xq_a_token=synthetic-xq-token; xq_r_token=synthetic-refresh-token"
        cookie_provider = XueqiuDailyProvider(grant("xq-cookie"), {"XSHG:600000":"600000"},
            "XQ", credentials=CredentialReferences({"QUANTSTUDIO_CREDENTIAL_XQ":full_cookie}),
            transport=transport)
        cookie_provider.fetch_page(request())
        self.assertEqual(seen[-1], full_cookie)
        self.assertNotIn("synthetic-xq-token", repr(provider))

    def test_akshare_wrapper_uses_unadjusted_daily_contract(self):
        calls = []
        class FakeAK:
            def stock_zh_a_hist_sina(self, **kwargs):
                calls.append(kwargs)
                return Frame()
        provider = AKShareDailyProvider(grant("ak"), {"XSHG:600000":"600000"}, client=FakeAK())
        rows, _ = provider.fetch_page(request())
        self.assertEqual(rows[0]["turnover"], "1100")
        self.assertEqual(calls[0]["adjust"], "")
        self.assertEqual(calls[0]["period"], "daily")
        self.assertEqual(calls[0]["symbol"], "sh600000")
        self.assertEqual(rows[0]["upstream_source"], "sina")
        self.assertEqual(rows[0]["source_independence"], "NOT_INDEPENDENT_AKSHARE_WRAPPER")
        self.assertEqual(rows[0]["source_volume_unit"], "UNKNOWN")

    def test_baostock_login_logout_and_raw_daily_contract(self):
        client = FakeBao()
        provider = BaoStockDailyProvider(grant("bs"), {"XSHG:600000":"600000"}, client=client)
        rows, _ = provider.fetch_page(request())
        self.assertTrue(client.logged_out)
        self.assertEqual(rows[0]["volume"], "100")
        self.assertEqual(rows[0]["source_volume_unit"], "UNKNOWN")

    def test_baostock_login_failure_records_code_and_attempts_public_logout(self):
        from pfrt.datasets.multi_source_providers import AdapterUnavailable
        client = FakeBao(login_code="10002002")
        provider = BaoStockDailyProvider(grant("bs-login"), {"XSHG:600000":"600000"}, client=client)
        with self.assertRaisesRegex(AdapterUnavailable, "BAOSTOCK_LOGIN_FAILED") as caught:
            provider.fetch_page(request())
        self.assertEqual(caught.exception.provider_error_code, "10002002")
        self.assertTrue(client.logged_out)

    def test_baostock_query_failure_attempts_public_logout(self):
        from pfrt.datasets.multi_source_providers import AdapterUnavailable
        client = FakeBao(query_code="10002003")
        provider = BaoStockDailyProvider(grant("bs-query"), {"XSHG:600000":"600000"}, client=client)
        with self.assertRaisesRegex(AdapterUnavailable, "BAOSTOCK_QUERY_FAILED") as caught:
            provider.fetch_page(request())
        self.assertEqual(caught.exception.provider_error_code, "10002003")
        self.assertTrue(client.logged_out)

    def test_baostock_iteration_failure_attempts_public_logout(self):
        class BrokenResult(FakeBaoResult):
            def next(self):
                raise OSError("synthetic broken pipe")
        class BrokenQuery(FakeBao):
            def query_history_k_data_plus(self, *args, **kwargs):
                return BrokenResult()
        client = BrokenQuery()
        provider = BaoStockDailyProvider(grant("bs-iteration"), {"XSHG:600000":"600000"}, client=client)
        with self.assertRaisesRegex(OSError, "synthetic broken pipe"):
            provider.fetch_page(request())
        self.assertTrue(client.logged_out)

    def test_baostock_isolated_worker_uses_public_sdk_and_returns_only_rows(self):
        class PipeEnd:
            def __init__(self, messages): self.messages, self.closed = messages, False
            def send(self, value): self.messages.append(value)
            def poll(self, timeout=0): return bool(self.messages)
            def recv(self): return self.messages.pop(0)
            def close(self): self.closed = True
        class FakeProcess:
            def __init__(self, target, args, daemon): self.target, self.args, self.alive = target, args, False
            def start(self): self.target(*self.args)
            def join(self, timeout=None): pass
            def is_alive(self): return self.alive
            def terminate(self): self.alive = False
        class FakeContext:
            def Pipe(self, duplex=False):
                self.messages = []
                return PipeEnd(self.messages), PipeEnd(self.messages)
            def Process(self, target, args, daemon): return FakeProcess(target, args, daemon)
        fake = FakeBao()
        with patch.dict(sys.modules, {"baostock": fake}), \
             patch("pfrt.datasets.multi_source_providers.get_context", return_value=FakeContext()), \
             patch("socket.setdefaulttimeout"):
            rows = BaoStockDailyProvider._isolated_session("sh.600000", date(2026, 1, 1), date(2026, 1, 10))
        self.assertEqual(rows, [["2024-01-02", "10", "12", "9", "11", "100", "1100"]])
        self.assertTrue(fake.logged_out)

    def test_rejects_invalid_ohlc_and_multi_instrument_request(self):
        body = json.dumps({"data":{"klines":["2024-01-02,10,11,8,9,100,1100"]}}).encode()
        provider = EastmoneyDailyProvider(grant("em"), {"XSHG:600000":"600000"},
            transport=lambda url, headers: body)
        with self.assertRaises(ValueError):
            provider.fetch_page(request())
        with self.assertRaises(ValueError):
            provider.fetch_page(DataRequest("daily", ("XSHG:600000","XSHE:000001"),
                "2024-01-01","2024-01-31",batch_size=10))


    def test_private_config_registers_all_six_adapters_but_grants_no_access(self):
        types = ("TUSHARE_DAILY","AKSHARE_DAILY","BAOSTOCK_DAILY",
                 "SINA_DAILY","EASTMONEY_DAILY","XUEQIU_DAILY")
        providers = []
        for index, kind in enumerate(types):
            entry = {
                "type": kind,
                "authorization": {"provider_id": "provider-" + str(index),
                    "license_id": "UNVERIFIED", "datasets": ["daily"],
                    "verified": False, "synthetic": False, "raw_retention_allowed": False},
                "capabilities": [["daily","1d"]],
                "instruments": {"XSHG:600000":"600000"},
                "requests_per_minute": 10,
            }
            if kind in ("TUSHARE_DAILY","XUEQIU_DAILY"):
                entry["credential_ref"] = "TOKEN" + str(index)
                if kind == "TUSHARE_DAILY":
                    entry["instruments"] = {"XSHG:600000":"600000.SH"}
            providers.append(entry)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "providers.json"
            path.write_text(json.dumps({"providers":providers,"usage_evidence":[]}),encoding="utf-8")
            path.chmod(0o600)
            catalog = load_local_providers(path, credentials=CredentialReferences({}))
            manager = ProviderManagement(Path(directory)/"providers.sqlite", catalog,
                credentials=CredentialReferences({}))
            manager.register("provider-5")
            self.assertEqual(manager.detail("provider-5")["configuration"]["credential_ref"], "TOKEN5")
            self.assertEqual(manager.detail("provider-5")["credential_status"], "MISSING")
            self.assertFalse(manager.allowed("provider-5"))
            self.assertEqual(manager.capabilities("provider-0")["native_units"]["volume"], "hands")
            self.assertEqual(manager.capabilities("provider-1")["native_units"]["volume"], "UNKNOWN")
            self.assertEqual(manager.capabilities("provider-1")["native_units"]["volume_unit_status"], "UNKNOWN")
        self.assertEqual(set(catalog[2]), {"provider-" + str(i) for i in range(6)})
        self.assertTrue(all(not catalog[0].health(source) for source in catalog[2]))
        for source in catalog[2]:
            with self.assertRaises(PermissionError):
                catalog[0].require(source,"daily","1d","read")


    def test_authorized_sina_can_be_validated_for_private_reference_capture(self):
        auth = Authorization("sina-test", "approved-test-license", ("daily",),
            verified=True, synthetic=False, evidence_sha256="a"*64,
            approved_by="test-operator", raw_retention_allowed=True)
        provider = SinaDailyProvider(auth, {"XSHG:600000":"600000"},
            transport=lambda url, headers: b"[]")
        registry = ProviderRegistry(synthetic=False)
        registry.register(provider, capabilities={("daily","1d")}, purposes={"read"})
        policy = UsagePolicy(UsageEvidence("sina-test","daily",use,"b"*64,
            "test-operator","APPROVED") for use in ("read_local","retain_local"))
        catalog = (registry, policy, {"sina-test":("SINA_DAILY",{("daily","1d")})})
        with tempfile.TemporaryDirectory() as directory:
            manager = ProviderManagement(Path(directory)/"provider.sqlite", catalog)
            manager.register("sina-test")
            manager.set_enabled("sina-test", True)
            req = {"provider":"sina-test","instrument":"XSHG:600000",
                "start":"2024-01-01","end":"2024-01-31","batch_size":20,
                "operation_id":"sina-capture"}
            parsed = validate_capture(req,catalog,manager)
            self.assertEqual(parsed.dataset,"daily")


if __name__ == "__main__":
    unittest.main()
