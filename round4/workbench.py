"""Serve the built research UI and API on loopback only."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import secrets
from threading import Thread

import uvicorn


def main():
    dist = Path(__file__).parent / 'ui' / 'dist'
    if not (dist / 'index.html').is_file():
        raise SystemExit('Run npm run build in round4/ui first')
    os.environ.setdefault('PFRT_M04_DATA', str(Path.cwd() / '.quantstudio-local'))
    token = secrets.token_hex(32)
    os.environ['PFRT_M04_TOKEN'] = token
    handler = partial(SimpleHTTPRequestHandler, directory=str(dist))
    with ThreadingHTTPServer(('127.0.0.1', 5184), handler) as web:
        from round4.api import app

        @app.on_event('startup')
        async def start_ui():
            print('仅本机使用，请勿分享会话链接', flush=True)
            print(f'http://127.0.0.1:5184/#session={token}', flush=True)
            Thread(target=web.serve_forever, daemon=True).start()

        uvicorn.run(app, host='127.0.0.1', port=8784)


if __name__ == '__main__':
    main()
