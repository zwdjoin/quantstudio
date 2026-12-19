"""IO-0009 local preview from a separate CLI process, using synthetic data."""
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import time
import unittest

from pfrt.client import ClientError, submit


SAMPLE = Path(__file__).with_name("synthetic.json")
FIRST = "2024-01-02T15:00:00+08:00"
LAST = "2024-01-03T15:00:00+08:00"
HOST = "127.0.0.1"


def free_port():
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        return sock.getsockname()[1]


class ClientIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = free_port()
        cls.token = secrets.token_urlsafe(32)
        cls.env = dict(os.environ, QS_PREVIEW_TOKEN=cls.token,
                       HTTP_PROXY="http://127.0.0.1:1", http_proxy="http://127.0.0.1:1",
                       NO_PROXY="", no_proxy="")
        service = subprocess.Popen([sys.executable, "-m", "pfrt", "--port", str(cls.port)],
                                   env=cls.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        cls.addClassCleanup(cls.stop, service)
        deadline = time.monotonic() + 10
        while service.poll() is None and time.monotonic() < deadline:
            connection = HTTPConnection(HOST, cls.port, timeout=1)
            try:
                connection.request("GET", "/health")
                if connection.getresponse().status == 200:
                    return
            except (OSError, HTTPException):
                time.sleep(0.05)
            finally:
                connection.close()
        raise AssertionError("Loopback service did not start")

    @classmethod
    def stop(cls, service):
        service.terminate()
        try:
            log, _ = service.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            service.kill()
            service.communicate()
            raise
        if cls.token.encode() in log or b"PRIVATE" in log:
            raise AssertionError("Server logs contain private input")

    def cli(self, path=SAMPLE, at=LAST, **env):
        result = subprocess.run(
            [sys.executable, "-m", "pfrt.client", str(path), "--as-of", at,
             "--port", str(self.port)],
            env={**self.env, **env}, capture_output=True, text=True, timeout=10,
        )
        self.assertNotIn(self.token, result.stdout + result.stderr)
        self.assertNotIn("PRIVATE", result.stdout + result.stderr)
        return result

    def test_revisions_and_unchanged_input(self):
        before = SAMPLE.read_bytes()
        for at, revision, price, other in [(FIRST, "1", "10.20", "10.30"),
                                           (LAST, "2", "10.30", "10.20")]:
            result = self.cli(at=at)
            self.assertEqual(result.returncode, 0, result.stderr)
            for item in ["INS_SYN", "synthetic-m11", "修订 " + revision, price, "隔离 0"]:
                self.assertIn(item, result.stdout)
            self.assertNotIn(other, result.stdout)
        self.assertEqual(SAMPLE.read_bytes(), before)

    def test_quarantine_and_invalid_inputs(self):
        with TemporaryDirectory() as folder:
            file = Path(folder) / "PRIVATE.json"
            data = json.loads(SAMPLE.read_bytes())
            data["market_bar"][1]["quality"] = "QUARANTINED"
            file.write_text(json.dumps(data))
            result = self.cli(file)
            self.assertEqual(result.returncode, 0)
            self.assertIn("修订 2", result.stdout)
            self.assertIn("QUARANTINED", result.stdout)
            self.assertNotIn("10.20", result.stdout)
            self.assertNotIn("10.30", result.stdout)
            for raw, error in [(b'{"path":"PRIVATE"}', "422"), (b"x" * 65537, "65536")]:
                file.write_bytes(raw)
                result = self.cli(file)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(error, result.stderr)
                self.assertEqual(file.read_bytes(), raw)

    def test_configuration_errors(self):
        for options, error in [
            ({"QS_PREVIEW_TOKEN": ""}, "QS_PREVIEW_TOKEN"),
            ({"QS_PREVIEW_TOKEN": "x" * 31}, "QS_PREVIEW_TOKEN"),
            ({"QS_PREVIEW_TOKEN": secrets.token_hex(32)}, "401"),
            ({"at": "PRIVATE"}, "时间"),
        ]:
            result = self.cli(**options)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)


class TransportTest(unittest.TestCase):
    def test_exact_payload_and_no_redirect(self):
        calls = []

        class Redirect(BaseHTTPRequestHandler):
            def do_POST(self):
                calls.append((self.path, self.headers, self.rfile.read(int(self.headers["Content-Length"]))))
                self.send_response(307)
                self.send_header("Location", "/other")
                self.end_headers()

            def log_message(self, *args):
                pass

        with HTTPServer((HOST, 0), Redirect) as server:
            thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
            thread.start()
            try:
                token = secrets.token_hex(16)
                raw = SAMPLE.read_bytes()
                with self.assertRaisesRegex(ClientError, "307"):
                    submit(server.server_port, token, raw, LAST)
            finally:
                server.shutdown()
                thread.join()
        self.assertEqual(len(calls), 1)
        path, headers, body = calls[0]
        self.assertEqual((path, body), ("/preview", raw))
        self.assertEqual(headers["X-As-Of"], LAST)
        self.assertEqual(headers["Authorization"], "Bearer " + token)
        self.assertEqual(headers["Content-Type"], "application/json")
