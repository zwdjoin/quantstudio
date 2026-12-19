"""Read-only transport checks for the IO-0003/0009/0010/0011 synthetic subset."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import secrets
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from pfrt.app import create_app


RAW = (Path(__file__).resolve().parents[2] / "tests/synthetic.json").read_bytes()
FIRST = "2024-01-02T15:00:00+08:00"
LAST = "2024-01-03T15:00:00+08:00"
BASE = "http://127.0.0.1"
PEER = ("127.0.0.1", 50000)


class PreviewAPI(unittest.TestCase):
    def setUp(self):
        self.token = secrets.token_hex(16)
        env = patch.dict(os.environ, QS_PREVIEW_TOKEN=self.token)
        env.start()
        self.addCleanup(env.stop)
        self.app = create_app()
        self.client = TestClient(self.app, base_url=BASE, client=PEER)
        self.addCleanup(self.client.close)
        self.headers = {
            "Authorization": "Bearer " + self.token,
            "Content-Type": "application/json",
            "X-As-Of": LAST,
        }

    def post(self, raw=RAW, **headers):
        return self.client.post("/preview", content=raw, headers={**self.headers, **headers})

    def check_error(self, response, status):
        self.assertEqual(response.status_code, status)
        self.assertEqual(set(response.json()), {"code", "schema_version"})
        self.assertNotIn(self.token, response.text)
        self.assertNotIn("PRIVATE", response.text)

    def test_raw_bytes_and_cutoff(self):
        for when, price, revision in [(FIRST, "10.20", 1), (LAST, "10.30", 2)]:
            raw = b" " + RAW + b"\n"
            result = self.post(raw, **{"X-As-Of": when}).json()
            self.assertEqual(result["input_sha256"], hashlib.sha256(raw).hexdigest())
            self.assertEqual(result["rows"][0]["close"], price)
            self.assertEqual(result["rows"][0]["revision"], revision)
            self.assertEqual(result["quarantined"], [])

    def test_auth_required_and_fail_closed(self):
        for value in ["", self.token, "Bearer PRIVATE", "Basic " + self.token]:
            self.check_error(self.post(Authorization=value), 401)
        for token in ["", "x" * 31, " " * 32]:
            with patch.dict(os.environ, QS_PREVIEW_TOKEN=token):
                self.check_error(self.post(), 503)
        del os.environ["QS_PREVIEW_TOKEN"]
        self.check_error(self.post(), 503)
        self.assertEqual(self.client.get("/health").status_code, 200)

    def test_denies_origins_hosts_and_remote_peers(self):
        self.check_error(self.post(Origin="null"), 403)
        self.check_error(self.post(Host="127.0.0.1:80@evil.invalid"), 400)
        with TestClient(self.app, base_url=BASE, client=("192.0.2.1", 54321)) as remote:
            response = remote.post("/preview", content=RAW, headers=self.headers)
            self.check_error(response, 403)

    def test_required_and_unambiguous_headers(self):
        for name, status in [("X-As-Of", 422), ("Content-Type", 415), ("Authorization", 401)]:
            headers = self.headers.copy()
            second = headers.pop(name)
            self.check_error(self.client.post("/preview", content=RAW, headers=headers), status)
            duplicate = list(self.headers.items()) + [(name, second)]
            self.check_error(self.client.post("/preview", content=RAW, headers=duplicate), status)
        for at in ["PRIVATE", "2024-01-03T12:00:00", "0001-01-01T00:00:00+09:00"]:
            self.check_error(self.post(**{"X-As-Of": at}), 422)
        self.check_error(self.post(**{"Content-Type": "text/plain"}), 415)

    def test_invalid_and_duplicate_input(self):
        bad = [
            b"", b"\xffPRIVATE", b"[", b"[" * 3000 + b"]" * 3000,
            b'{"path":"/PRIVATE","as_of":"PRIVATE"}',
            RAW.replace(b'"source":', b'"source":"PRIVATE","source":', 1),
            RAW.replace(b'"close":', b'"close":"PRIVATE","close":', 1),
            RAW.replace(b"synthetic-m11", b"PRIVATE"),
            RAW.replace(b"project-test-only", b"PRIVATE"),
            RAW.replace(b'"revision": 2', b'"revision": 1'),
            RAW.replace(b'"2024-01-02"', b'"PRIVATE"'),
        ]
        with patch("pathlib.Path.open", side_effect=AssertionError("server opened a file")):
            for raw in bad:
                self.check_error(self.post(raw), 422)
            result = self.client.post("/preview?path=PRIVATE", content=RAW, headers=self.headers)
            self.check_error(result, 422)

    def test_request_limit_with_and_without_length(self):
        for size, status in [(65535, 200), (65536, 200), (65537, 413)]:
            raw = RAW.ljust(size)
            self.assertEqual(self.post(raw).status_code, status)
            chunks = [raw[:32000], raw[32000:]]
            self.assertEqual(asyncio.run(self.chunked(chunks)), status)

    async def chunked(self, chunks):
        headers = {"Host": "127.0.0.1", **self.headers}
        scope = {
            "type": "http", "method": "POST", "path": "/preview",
            "client": PEER, "query_string": b"",
            "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
        }
        sent = []

        async def send(message):
            sent.append(message)

        async def receive():
            return {"type": "http.request", "body": chunks.pop(0), "more_body": bool(chunks)}

        await self.app(scope, receive, send)
        return sent[0]["status"]

    def test_encoded_response_limit(self):
        for size in [65535, 65536, 65537]:
            # The JSON string's two quotes count toward the byte limit.
            with patch("pfrt.app.preview", return_value="x" * (size - 2)):
                response = self.post()
            if size <= 65536:
                self.assertEqual(response.status_code, 200)
                self.assertEqual(len(response.content), size)
            else:
                self.check_error(response, 413)
                self.assertEqual(response.json()["code"], "RESPONSE_TOO_LARGE")
