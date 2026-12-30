"""Exercise local launch, authentication, port conflict and restart on fresh synthetic data."""
import http.cookiejar
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import urllib.request

REPO = Path(__file__).resolve().parents[1]
LAUNCH = [sys.executable, str(REPO / 'scripts/local_ui.py')]
WEB = 'http://127.0.0.1:15184'
API = 'http://127.0.0.1:18785'


def wait_url(url, process, origin=None):
    for _ in range(100):
        if process.poll() is not None:
            raise RuntimeError(f'服务提前退出：{process.returncode}')
        try:
            req = urllib.request.Request(url, headers={'Origin': origin} if origin else {})
            with urllib.request.urlopen(req, timeout=2) as response:
                return response.read()
        except OSError:
            time.sleep(.2)
    raise RuntimeError('启动超时：' + url)


def stop(process):
    if process and process.poll() is None:
        os.killpg(process.pid, signal.SIGTERM)
        process.wait(timeout=15)


def verify_browser(code):
    executable = os.environ.get('CHROMIUM_EXECUTABLE')
    if not executable:
        return
    js = """
import { chromium } from './apps/web/node_modules/playwright-core/index.mjs';
const browser = await chromium.launch({executablePath: process.env.CHROMIUM_EXECUTABLE, headless: true});
try {
  const page = await browser.newPage();
  await page.goto(process.env.WEB_URL);
  await page.getByRole('button', {name:'运行状态'}).click();
  await page.getByText('Center：verified').waitFor();
  await page.getByLabel('浏览器一次性配对码').fill(process.env.PAIRING_CODE);
  await page.getByRole('button', {name:'建立会话'}).click();
  await page.getByText('已建立浏览器会话').waitFor();
  await page.getByLabel('业务数据模式').selectOption('api');
  await page.getByTestId('nav-data').click();
  await page.getByText(/版本目录|数据版本/).first().waitFor({timeout:10000});
  console.log('PASS: 浏览器状态面板、一次性配对、API 会话建立');
} finally { await browser.close(); }
"""
    env = {**os.environ, 'WEB_URL': WEB, 'PAIRING_CODE': code}
    subprocess.run(['node', '--input-type=module', '-'], input=js, text=True, cwd=REPO,
                   env=env, check=True, stdout=subprocess.DEVNULL)


def main():
    local = REPO / '.quantstudio-local'
    local.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix='ui-verify-', dir=local) as temp:
        root = Path(temp) / 'synthetic'
        subprocess.run(LAUNCH + ['init-demo', '--root', str(root)], check=True)
        web_args = ['web', '--port', '15184', '--api-port', '18785']
        api_args = ['api', '--root', str(root), '--port', '18785', '--web-port', '15184']
        web = api = None

        def start(args):
            return subprocess.Popen(LAUNCH + args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, start_new_session=True)

        try:
            web = start(web_args)
            wait_url(WEB, web)
            api = start(api_args)
            api.stdout.readline()
            code = api.stdout.readline().strip().split()[-1]
            health = json.loads(wait_url(API + '/runtime/health', api, WEB))
            assert health['center'] == 'verified'
            assert subprocess.run(LAUNCH + web_args, capture_output=True).returncode != 0
            assert subprocess.run(LAUNCH + api_args, capture_output=True).returncode != 0
            if os.environ.get('CHROMIUM_EXECUTABLE'):
                verify_browser(code)
            else:
                opener = urllib.request.build_opener(http.cookiejar.HTTPCookieProcessor(http.cookiejar.CookieJar()))
                req = urllib.request.Request(API + '/session', data=json.dumps({'enrollment_code': code}).encode(),
                                             headers={'Origin': WEB, 'Content-Type': 'application/json'})
                assert json.load(opener.open(req))['authenticated']
                req = urllib.request.Request(API + '/api/v1/versions', headers={'Origin': WEB})
                assert json.load(opener.open(req))['versions']
            stop(api)
            status = subprocess.run(LAUNCH + ['status', '--port', '18785', '--web-port', '15184'],
                                    capture_output=True, text=True, check=True)
            assert json.loads(status.stdout)['api'] == 'offline'
            api = start(api_args)
            recovered = json.loads(wait_url(API + '/runtime/health', api, WEB))
            assert recovered['version'] == health['version']
            stop(web)
            web = start(web_args)
            wait_url(WEB, web)
            print('PASS: Web/API 启停、端口冲突、配对、断线与同版本恢复、Web 重启')
        finally:
            stop(api)
            stop(web)


if __name__ == '__main__':
    main()
