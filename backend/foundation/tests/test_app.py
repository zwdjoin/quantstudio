import unittest
from fastapi.testclient import TestClient
from pfrt.app import create_app


class FoundationTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(create_app(), base_url="http://127.0.0.1",
                                 client=("127.0.0.1", 50000))

    def test_health_and_policy(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "schema_version": 1, "status": "foundation_only",
            "trading_enabled": False, "scripts_enabled": False,
        })

    def test_capabilities_are_explicitly_unverified(self):
        response = self.client.get("/capabilities")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertIn(body["system"], {"Darwin", "Windows", "Linux"})
        self.assertFalse(body["service_installation_verified"])
        self.assertFalse(body["sandbox_verified"])
        self.assertFalse(body["trading_enabled"])
        self.assertFalse(body["scripts_enabled"])

    def test_denies_origin_and_large_request(self):
        response = self.client.get("/health", headers={"origin": "https://example.invalid"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["code"], "ORIGIN_DENIED")
        response = self.client.post("/health", content=b"x" * 65537)
        self.assertEqual(response.status_code, 413)
        self.assertEqual(response.json()["code"], "REQUEST_TOO_LARGE")

    def test_exact_body_limit_and_trusted_host(self):
        self.assertEqual(self.client.post("/health", content=b"x" * 65536).status_code, 405)
        other = TestClient(create_app(), base_url="http://example.invalid")
        self.assertEqual(other.get("/health").status_code, 400)


if __name__ == "__main__":
    unittest.main()
