"""Local foreground Web/API launcher. No data is provisioned on service startup."""
import argparse
import json
import os
from pathlib import Path
import secrets
import socket
import sys
import urllib.error
import urllib.request

REPO = Path(__file__).resolve().parents[1]


def check_port(port):
    if not 1024 <= port <= 65535:
        raise SystemExit('端口必须在 1024..65535')
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(('127.0.0.1', port))
        except OSError as exc:
            raise SystemExit(f'端口 {port} 已占用或不可用：{exc}') from exc


def request(url, origin=None):
    headers = {'Origin': origin} if origin else {}
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=5) as response:
        return response.read(65536)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    web = sub.add_parser('web')
    web.add_argument('--port', type=int, default=5184)
    web.add_argument('--api-port', type=int, default=8785)
    api = sub.add_parser('api', help='启动完整业务 API；其他参数透传给 pfrt.market.serve')
    api.add_argument('--root', type=Path, required=True)
    api.add_argument('--port', type=int, default=8785)
    api.add_argument('--web-port', type=int, default=5184)
    status = sub.add_parser('status')
    status.add_argument('--root', type=Path)
    status.add_argument('--port', type=int, default=8785)
    status.add_argument('--web-port', type=int, default=5184)
    init = sub.add_parser('init-demo', help='显式创建全新的合成测试目录')
    init.add_argument('--root', type=Path, required=True)
    args, extra = parser.parse_known_args()
    if extra and args.command != 'api':
        parser.error('未知参数：' + ' '.join(extra))
    if args.command in ('api', 'init-demo') and sys.version_info < (3, 11):
        parser.error('业务服务需要 Python 3.11 或更新版本')
    if args.command == 'status':
        origin = f'http://127.0.0.1:{args.web_port}'
        result = {'web': 'offline', 'api': 'offline', 'center': 'unknown',
                  'version': None, 'data_mode': 'unknown', 'local_tdx': 'unknown',
                  'data_directory': str(args.root.resolve() / 'data') if args.root else '未指定'}
        try:
            body = request(origin + '/')
            result['web'] = 'online' if b'<div id="root"' in body else 'unexpected service'
        except (OSError, urllib.error.URLError) as exc:
            result['web_error'] = str(exc)
        try:
            health = json.loads(request(f'http://127.0.0.1:{args.port}/runtime/health', origin))
            if health.get('service') != 'quantstudio-market':
                raise ValueError('服务类型不匹配')
            result.update(health, api='online')
        except (OSError, urllib.error.URLError, ValueError) as exc:
            result['api_error'] = str(exc)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    if args.command == 'init-demo':
        root = args.root.resolve()
        root.mkdir(parents=True, exist_ok=False)
        sys.path.insert(0, str(REPO / 'backend/src'))
        sys.path.insert(0, str(REPO / 'fixtures/financial_golden'))
        from center_fixture import fixture
        from pfrt.datasets.center import Center
        version = Center(root / 'data').publish_request(fixture(), 'explicit-synthetic-ui')
        print(f'合成测试目录：{root}；版本：{version}')
        return
    env = os.environ.copy()
    env['PYTHONPATH'] = str(REPO / 'backend/src') + (os.pathsep + env['PYTHONPATH'] if env.get('PYTHONPATH') else '')
    if args.command == 'web':
        check_port(args.port)
        env['VITE_PFRT_API_PORT'] = str(args.api_port)
        os.chdir(REPO / 'apps/web')
        os.execvpe('npm', ['npm', 'run', 'dev', '--', '--port', str(args.port), '--strictPort'], env)
    check_port(args.port)
    root = args.root.resolve()
    if not (root / 'data/catalog.sqlite').is_file():
        raise SystemExit('Center 目录不存在；不会自动创建或激活版本。请指定已有目录或显式执行 init-demo。')
    # The existing API only accepts synthetic Center snapshots. Verify before
    # constructing the app, whose storage layer otherwise creates directories.
    sys.path.insert(0, str(REPO / 'backend/src'))
    from pfrt.datasets.center import Center
    try:
        center = Center(root / 'data')
        version = center.latest_version()
        manifest = center.verify(version, strict=True)
        if (manifest.get('schema_version'), manifest.get('source'), manifest.get('license'),
            manifest.get('quality_status')) != (2, 'synthetic-m11', 'project-test-only', 'VALIDATED_SYNTHETIC'):
            raise ValueError('当前业务 API 仅支持已验证的合成 Center 版本')
        if '--version' in extra:
            raise ValueError('请使用现有 serve 入口显式选择历史版本')
    except (ValueError, OSError) as exc:
        raise SystemExit(f'Center 检查失败：{exc}') from exc
    env['PFRT_NATIVE_TOKEN'] = secrets.token_urlsafe(32)
    env['PFRT_WEB_ENROLLMENT'] = secrets.token_urlsafe(32)
    print(f'Center：{root / "data"}；版本：{version}；模式：API 合成验证', flush=True)
    print(f'Web 浏览器运行状态中输入一次性配对码： {env["PFRT_WEB_ENROLLMENT"]}', flush=True)
    os.execvpe(sys.executable, [sys.executable, '-m', 'pfrt.market.serve', '--root', str(root),
                               '--port', str(args.port), '--web-port', str(args.web_port), *extra], env)


if __name__ == '__main__':
    main()
