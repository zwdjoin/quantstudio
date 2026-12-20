"""Run the existing workbench with a separate read-only raw archive."""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory
from threading import Thread

import uvicorn

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'backend/src'))
sys.path.insert(0, str(REPO / 'fixtures/financial_golden'))
from center_fixture import fixture
from pfrt.datasets.center import Center
from pfrt.datasets.day_store import summary
from pfrt.market.api import create_market_app


class Static(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def list_directory(self, path):
        self.send_error(403)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--local-day-root', type=Path, required=True)
    root = parser.parse_args().local_day_root
    summary(root)
    dist = REPO/'apps/web/dist'
    if not (dist/'index.html').is_file():
        parser.error('Build apps/web first')
    with TemporaryDirectory() as tmp, ThreadingHTTPServer(
        ('127.0.0.1', 5184), partial(Static, directory=str(dist))
    ) as web:
        workspace = Path(tmp)
        version = Center(workspace/'data').publish_request(fixture(), 'synthetic-shell')
        code = secrets.token_hex(32)
        app = create_market_app(workspace/'data', version, workspace/'prefs.sqlite',
                                secrets.token_hex(32), code, local_day_root=root)
        Thread(target=web.serve_forever, daemon=True).start()
        try:
            print('http://127.0.0.1:5184/  一次性配对码', code, flush=True)
            print('仅“数据中心 → 通达信原始日线”使用真实库。其余合成工作区退出即清空。')
            uvicorn.run(app, host='127.0.0.1', port=8785, access_log=False)
        finally:
            web.shutdown()


if __name__ == '__main__':
    main()
